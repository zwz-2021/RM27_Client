// AT-047/061/062/063. Only run against check_tech_core_motion_state_ui.py's temporary simulator.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");
const { until, observe, referee, captureCard } = require("./seat_sample_form.cjs");

const COMMAND = "set_tech_core_motion_state_sample";
const TOPIC = "TechCoreMotionStateSync";
// §2.2.22. Deliberately independent of both serializers and the form's field definitions.
const RED = { maximum_difficulty_level: 4, basic_state: 3, putin_state: 1, move_state: 0, rotate_state: 1,
    enemy_core_status: 2, remain_time_all: 38, remain_time_step: 0 };
const BLUE = { basic_state: 4294967295, enemy_core_status: 9, remain_time_step: 2147483648 };
const FIELDS = Object.keys(RED);
const CODES = {
    basic_state: { 1: "初始位置", 2: "运动中", 3: "已到达对应位姿" },
    putin_state: { 0: "未放入", 1: "已放入" },
    move_state: { 0: "未平移", 1: "已平移" },
    rotate_state: { 0: "未旋转", 1: "已旋转" },
    enemy_core_status: { 0: "当前未在装配", 1: "正在装配非四级", 2: "正在装配四级" }
};
const ZERO = Object.fromEntries(FIELDS.map(key => [key, 0]));
const INVALID = ["-1", "1.5", "1e2", "0x12", "4294967296"];
const ui = (page, name) => page.locator("#tech-core-" + name);
const field = (page, key) => ui(page, "sample").locator(".seat-sample-field").filter({ has: ui(page, key) });
const heavy = robot => [1, 101].includes(robot);

async function fill(page, sample) {
    for (const key of FIELDS) await ui(page, key).fill(String(sample[key] ?? ""));
}

async function inputs(page, sample) {
    const expected = FIELDS.map(key => String(sample?.[key] ?? ""));
    await until(async () => {
        const values = await ui(page, "sample").locator("input").evaluateAll(nodes => nodes.map(el => el.value));
        return values.length === expected.length && values.every((value, i) => value === expected[i]);
    }, "Missing draft " + JSON.stringify(sample));
}

async function owner(page, robot, round) {
    await ui(page, "owner").filter({ hasText: robot < 100 ? "红" : "蓝" })
        .filter({ hasText: new RegExp("\\b" + robot + "\\b") })
        .filter({ hasText: new RegExp("第\\s*" + round + "\\s*局") }).waitFor();
    if (heavy(robot)) await ui(page, "basic_state:enabled").waitFor();
}

async function readOnly(page) {
    const enabled = ui(page, "sample").locator("input:enabled:visible, button:enabled:visible, select:enabled:visible");
    await until(async () => await enabled.count() === 0, "Editor is still writable");
}

async function run() {
    const [url, directory, mode] = process.argv.slice(2);
    assert.ok(["online", "offline"].includes(mode));
    assert.equal(new URL(url).hostname, "127.0.0.1");
    const online = mode === "online";
    const browser = await chromium.launch({ channel: "msedge" });
    const pages = [], checks = [], errors = [], screenshots = [];
    let wire, step = "open";
    async function open() {
        const page = await browser.newPage({ baseURL: url, locale: "zh-CN", viewport: { width: 1366, height: 900 },
            extraHTTPHeaders: { Connection: "close" } });
        page.setDefaultTimeout(8000);
        page.on("pageerror", error => errors.push(error.message));
        pages.push(page);
        return page;
    }
    try {
        const a = await open();
        wire = await observe(a, COMMAND, view => ({
            generation: view.techCoreMotionStateGeneration, sample: view.techCoreMotionStateSample
        }));
        const card = ui(a, "sample"), save = ui(a, "save"), clear = ui(a, "clear"), saved = ui(a, "saved");
        const capture = name => captureCard(card, directory, name, screenshots);
        async function state() {
            const reply = await a.request.get("/api/state", { headers: { Connection: "close" } });
            assert.ok(reply.ok());
            return reply.json();
        }
        async function snapshot(robot, round, sample) {
            const view = await state();
            assert.deepEqual([view.currentRobotId, view.gameStatus.current_round, view.techCoreMotionStateSample],
                [robot, round, sample]);
            const gen = view.techCoreMotionStateGeneration;
            assert.ok(gen);
            await until(() => wire.updates.some(u => u.generation === gen), "Missing matching broadcast");
            assert.deepEqual(wire.updates.find(u => u.generation === gen).sample, sample);
            if (heavy(robot)) {
                await inputs(a, sample);
                const text = await saved.locator("span").allTextContents();
                if (sample === null) assert.match(text.join(""), /未配置/);
                else if (!Object.keys(sample).length) assert.match(text.join(""), /空包.*八项均省略/);
                else {
                    assert.equal(text.length, 9);
                    assert.equal(text[0], "已保存");
                    for (const [i, key] of FIELDS.entries()) {
                        const value = sample[key];
                        let expected = "省略";
                        if (value !== undefined) {
                            const meaning = key.startsWith("remain_time_") ? "秒" :
                                key === "maximum_difficulty_level" && value >= 1 && value <= 4 ? "级" : CODES[key]?.[value] ?? "未知值";
                            expected = value + " " + meaning;
                        }
                        assert.ok(text[i + 1].endsWith(" " + expected), key + " " + JSON.stringify(text));
                    }
                }
            }
            checks.push({ step, robot, round, sample });
            return view;
        }
        async function select(robot, round, sample) {
            await a.locator(".robot-selector select").selectOption(String(robot));
            await owner(a, robot, round);
            if (!heavy(robot)) await readOnly(a);
            return snapshot(robot, round, sample);
        }
        function messages(topic = TOPIC) {
            if (!online) return [];
            return fs.readFileSync(path.join(directory, "subscriber.jsonl"), "utf8").split("\n")
                .slice(0, -1).map(line => JSON.parse(line)).filter(row => row.topic === topic);
        }
        async function silent() {
            if (!online) return;
            const ticks = messages("RobotStaticStatus").length, count = messages().length;
            await until(() => messages("RobotStaticStatus").length >= ticks + 2, "Missing live identity ticks");
            assert.equal(messages().length, count, "Unconfigured core still publishing");
        }
        async function broadcasts() {
            const n = wire.updates.length;
            await until(() => wire.updates.length >= n + 3, "Missing periodic updates");
        }
        async function submit(sample, { hold, hex, filled } = {}) {
            const before = await state();
            const start = wire.writes.length, offset = messages().length;
            wire.hold = hold;
            if (sample !== null && !filled) await fill(a, sample);
            await inputs(a, sample ?? before.techCoreMotionStateSample);
            if (sample !== null) assert.equal(await save.innerText(), Object.keys(sample).length ? "保存样本" : "保存空包");
            await (sample === null ? clear : save).click();
            await until(() => wire.writes.length > start, "Missing core edit");
            const packet = wire.writes[start];
            assert.deepEqual(packet.body, { command: COMMAND, sample, expected_robot_id: before.currentRobotId,
                expected_round: before.gameStatus.current_round, expected_generation: before.techCoreMotionStateGeneration });
            if (hold === "request") return packet;
            await until(() => packet.reply, "No acknowledgement");
            await owner(a, before.currentRobotId, before.gameStatus.current_round);
            const after = await snapshot(before.currentRobotId, before.gameStatus.current_round, sample);
            assert.notEqual(after.techCoreMotionStateGeneration, before.techCoreMotionStateGeneration);
            assert.deepEqual(packet.reply, { ok: true, techCoreMotionStateGeneration: after.techCoreMotionStateGeneration });
            for (const key of ["techCoreMotionState", "lastEventCommand", "dartStatusGeneration",
                "sentryStatusGeneration", "performanceGeneration"]) assert.deepEqual(after[key], before[key], key);
            assert.equal(await clear.isEnabled(), sample !== null);
            assert.equal(await save.isEnabled(), sample === null);
            assert.equal(wire.writes.length, start + 1);
            if (online && hex !== undefined) await until(() => messages().slice(offset).some(row => row.hex === hex),
                "Missing independent bytes " + (hex || "empty packet"));
            return packet;
        }

        await a.goto(url);
        await a.locator(".connection.active").waitFor();
        await owner(a, 1, 1);
        await card.getByText("科技核心运动状态样本", { exact: true }).waitFor();
        await ui(a, "link").filter({ hasText: online ? "MQTT 已连接" : /MQTT 未连接.*保存/ }).waitFor();
        assert.equal((await snapshot(1, 1, null)).mqttConnected, online);
        assert.equal(await clear.isEnabled(), false);
        const note = key => field(a, key).locator(".seat-sample-note").innerText();
        assert.match(await note("maximum_difficulty_level"), /上限.*实际选择/);
        assert.match(await note("enemy_core_status"), /仅己方四级装配可用时有效/);
        assert.match(await note("remain_time_all"), /秒.*仅己方正在进行四级装配时有效/);
        assert.match(await note("remain_time_step"), /秒.*正在进行四级装配或.*战亡临时激活缓冲期时有效/);
        const links = a.locator('a[href="#tech-core-sample"]');
        assert.equal(await links.count(), 2);
        const accent = await ui(a, "owner").evaluate(node => getComputedStyle(node).color);
        assert.deepEqual(await links.evaluateAll(nodes => nodes.map(node => getComputedStyle(node).color)),
            [accent, accent], "Both links should be legible on the dark panels");
        await links.first().click();
        await until(() => new URL(a.url()).hash === "#tech-core-sample", "No link to the heavy sample");
        step = "legacy tool cannot publish or edit the new sample";
        const legacy = a.locator(".protocol-sync-panel").filter({ hasText: "基础状态=运动中" });
        await legacy.getByRole("button", { name: "基础状态=运动中" }).click();
        await until(async () => (await state()).techCoreMotionState.basic_state === 2, "Missing legacy edit");
        await snapshot(1, 1, null);
        await silent();
        assert.equal(messages().length, 0);

        step = "explicit choice buttons, raw times and zero";
        for (const level of [0, 1, 2, 3, 5, 4]) {
            await ui(a, "maximum_difficulty_level").fill(String(level));
            const meaning = level > 0 && level < 5 ? "级" : "未知值";
            await field(a, "maximum_difficulty_level").getByText(level + " " + meaning, { exact: true }).waitFor();
        }
        for (const [key, choices] of Object.entries(CODES)) {
            for (const code of [...Object.keys(choices), RED[key]]) {
                await field(a, key).getByRole("button", { name: code + " " + choices[code], exact: true }).click();
                assert.equal(await ui(a, key).inputValue(), String(code));
            }
        }
        await ui(a, "remain_time_all").fill("38");
        await ui(a, "remain_time_step").fill("0");
        await submit(RED, { filled: true, hex: "08041003180120002801300238264000" });
        await capture("red");
        step = "invalid drafts and revert";
        const version = (await state()).techCoreMotionStateGeneration;
        for (const key of FIELDS) {
            for (const value of INVALID) {
                await ui(a, key).fill(value);
                assert.equal(await save.isEnabled(), false, key + " accepted " + value);
                assert.equal(await ui(a, key).getAttribute("aria-invalid"), "true");
            }
            if (key === "remain_time_step") await capture("invalid");
            await ui(a, "revert").click();
            await inputs(a, RED);
        }
        assert.equal((await state()).techCoreMotionStateGeneration, version);
        assert.equal(wire.writes.length, 1);

        step = "blue raw values, narrow layout, unsupported seats";
        await select(101, 1, null);
        await submit(BLUE, { hex: "10ffffffff0f3009408080808008" });
        assert.match(await saved.innerText(), /未知/);
        for (const width of [768, 390, 320]) {
            await a.setViewportSize({ width, height: 820 });
            await capture("blue-" + width);
            await ui(a, "basic_state").fill("0");
            await ui(a, "revert").click();
            await inputs(a, BLUE);
        }
        const maximum = Object.fromEntries(FIELDS.map(key => [key, 4294967295]));
        await submit(maximum, { hex: "08ffffffff0f10ffffffff0f18ffffffff0f20ffffffff0f" +
            "28ffffffff0f30ffffffff0f38ffffffff0f40ffffffff0f" });
        await capture("maximum-320");
        await submit(BLUE, { hex: "10ffffffff0f3009408080808008" });
        await a.setViewportSize({ width: 1366, height: 900 });
        for (const robot of [3, 4, 5, 6, 7, 103, 104, 105, 106, 107]) await select(robot, 1, null);
        await capture("excluded");
        await select(1, 1, RED);
        const b = await open();
        await b.addInitScript(() => localStorage.setItem("currentRobotId", "101"));
        await b.goto(url);
        await owner(b, 1, 1);
        await inputs(b, RED);

        step = "whole replacement, omit, clear, empty";
        await fill(b, BLUE);
        await submit(ZERO, { hex: "08001000180020002800300038004000" });
        await inputs(b, ZERO);
        await ui(b, "feedback").filter({ hasText: /草稿|变化|变更/ }).waitFor();
        await submit({ remain_time_all: 0 }, { hex: "3800" });
        await field(a, "remain_time_all").getByRole("button", { name: /省略/ }).click();
        await ui(a, "remain_time_step").fill("0");
        await submit({ remain_time_step: 0 }, { filled: true, hex: "4000" });
        await submit(null);
        await silent();
        await submit({}, { hex: "" });
        await capture("empty");

        step = "stale request cannot overwrite peer changes";
        await inputs(b, {});
        const pending = await submit(BLUE, { hold: "request" });
        assert.equal(await save.isEnabled(), false);
        await fill(b, { putin_state: 0 });
        await ui(b, "save").click();
        await inputs(a, { putin_state: 0 });
        await snapshot(1, 1, { putin_state: 0 });
        pending.release();
        await until(() => pending.reply, "Missing stale edit reply");
        assert.equal(pending.reply.ok, false);
        await snapshot(1, 1, { putin_state: 0 });

        step = "disconnect with dirty draft, peer changes seat";
        await fill(b, RED);
        await b.context().setOffline(true);
        try {
            await b.locator(".connection.active").waitFor({ state: "hidden" });
            await readOnly(b);
            await select(101, 1, BLUE);
            await submit({ rotate_state: 1 }, { hex: "2801" });
        } finally {
            await b.context().setOffline(false);
        }
        await b.locator(".connection.active").waitFor({ timeout: 15000 });
        await owner(b, 101, 1);
        await inputs(b, { rotate_state: 1 });

        step = "late reply while editing next round";
        const previous = await submit(RED, { hold: "reply" });
        await referee(b, "set_round_config", { total_rounds: 3, current_round: 2 });
        await owner(a, 101, 2);
        await snapshot(101, 2, null);
        const later = await submit(ZERO, { hold: "request" });
        previous.release();
        await broadcasts();
        assert.equal(await save.isEnabled(), false);
        assert.doesNotMatch(await ui(a, "feedback").innerText(), /已保存|成功/);
        later.release();
        await until(() => later.reply, "Missing new reply");
        assert.equal(later.reply.ok, true);
        await snapshot(101, 2, ZERO);
        await select(1, 2, null);
        await submit(RED);
        await fill(a, BLUE);
        await referee(b, "reset_all");
        await inputs(a, null);
        await snapshot(1, 2, null);
        await select(101, 2, null);
        assert.deepEqual(wire.commands.filter(cmd => ![COMMAND, "set_current_robot", "set_tech_core_motion_state"].includes(cmd)), []);
        assert.deepEqual(errors, []);
        fs.writeFileSync(path.join(directory, "checks.json"), JSON.stringify({ checks, screenshots, writes: wire.writes }, null, 2));
        fs.writeFileSync(path.join(directory, "browser.json"), JSON.stringify({
            mqttConnected: online, checks: checks.length, screenshots: screenshots.length, invalid: INVALID.length * FIELDS.length,
            writes: wire.writes.length, rejected: wire.writes.filter(item => !item.reply.ok).length, pageErrors: errors.length
        }));
    } catch (error) {
        console.error("During " + step, errors);
        for (const [i, page] of pages.entries()) {
            console.error(await ui(page, "sample").allInnerTexts().catch(() => []));
            await page.screenshot({ path: path.join(directory, "failure-" + i + ".png") }).catch(() => {});
        }
        throw error;
    } finally {
        try {
            await wire?.close?.();
            for (const page of pages) {
                if (!page.isClosed()) {
                    await page.goto("about:blank");
                    await page.context().close();
                }
            }
        } finally {
            await browser.close();
        }
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
