// AT-051/062/063. Use only with the temporary local simulator started by check_dart_status_ui.py.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { until, observe, referee, captureCard } = require("./seat_sample_form.cjs");
const { chromium } = require("playwright-core");

const COMMAND = "set_dart_status_sample";
const TOPIC = "DartSelectTargetStatusSync";
const TARGETS = { 1: "前哨站", 2: "基地固定目标", 3: "基地随机固定目标", 4: "基地随机移动目标", 5: "基地末端移动目标" };
const GATES = { 0: "关闭", 1: "开启中", 2: "已开启" };
const FIELDS = ["target_id", "open"];
const RED = { target_id: 5, open: 2 };
const BLUE = { target_id: 4294967295, open: 4294967295 };
const ZERO = { target_id: 0, open: 0 };
const ui = (page, key) => page.locator("#dart-" + key);

function lines(sample) {
    if (sample === null) return ["未配置，暂停下发"];
    if (!Object.keys(sample).length) return ["已保存空包，两项均省略"];
    const label = (code, names) => code === undefined ? "省略" : code + " " + (names[code] ?? "未知值");
    return ["已保存", "目标 " + label(sample.target_id, TARGETS), "闸门 " + label(sample.open, GATES)];
}

async function fill(page, sample) {
    for (const key of FIELDS) await ui(page, key).fill(String(sample[key] ?? ""));
}

async function inputs(page, sample) {
    await until(async () => {
        const values = await Promise.all(FIELDS.map(key => ui(page, key).inputValue()));
        return values.every((value, i) => value === String(sample?.[FIELDS[i]] ?? ""));
    }, "Missing draft " + JSON.stringify(sample));
}

async function owner(page, robot, round) {
    await ui(page, "owner").filter({ hasText: robot < 100 ? "红" : "蓝" })
        .filter({ hasText: new RegExp("\\b" + robot + "\\b") })
        .filter({ hasText: new RegExp("第\\s*" + round + "\\s*局") }).waitFor();
    if ([6, 106].includes(robot)) await ui(page, "target_id:enabled").waitFor();
}

async function readOnly(page) {
    const active = ui(page, "sample").locator("input:enabled:visible, select:enabled:visible, button:enabled:visible");
    await until(async () => await active.count() === 0, "Other seat or disconnected editor can still make changes");
}

async function run() {
    const [url, directory, mode] = process.argv.slice(2);
    assert.ok(["online", "offline"].includes(mode));
    const online = mode === "online";
    assert.equal(new URL(url).hostname, "127.0.0.1");
    const browser = await chromium.launch({ channel: "msedge" });
    const pages = [], errors = [], checks = [], screenshots = [];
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
            generation: view.dartStatusGeneration, sample: view.dartStatusSample
        }));
        const card = ui(a, "sample"), save = ui(a, "save"), saved = ui(a, "saved"), clear = ui(a, "clear");
        async function state() {
            const reply = await a.request.get("/api/state", { headers: { Connection: "close" } });
            assert.ok(reply.ok());
            return reply.json();
        }
        async function snapshot(robot, round, sample) {
            const view = await state();
            assert.deepEqual([view.currentRobotId, view.gameStatus.current_round, view.dartStatusSample],
                [robot, round, sample]);
            assert.ok(view.dartStatusGeneration);
            await until(() => wire.updates.some(u => u.generation === view.dartStatusGeneration), "Missing Socket.IO broadcast");
            assert.deepEqual(wire.updates.find(u => u.generation === view.dartStatusGeneration).sample, sample);
            if ([6, 106].includes(robot)) {
                const expected = lines(sample);
                for (const text of expected) await saved.getByText(text, { exact: true }).waitFor();
                assert.deepEqual(await saved.locator("span").allTextContents(), expected);
            }
            checks.push({ step, robot, round, sample });
            return view;
        }
        async function select(robot, round, sample) {
            await a.locator(".robot-selector select").selectOption(String(robot));
            await owner(a, robot, round);
            if ([6, 106].includes(robot)) {
                await inputs(a, sample);
            } else {
                await readOnly(a);
            }
            return snapshot(robot, round, sample);
        }
        function messages(topic = TOPIC) {
            if (!online) return [];
            return fs.readFileSync(path.join(directory, "subscriber.jsonl"), "utf8").split("\n")
                .slice(0, -1).map(line => JSON.parse(line)).filter(r => r.topic === topic);
        }
        async function delivered(hex, offset = 0, topic = TOPIC) {
            if (online) await until(() => messages(topic).slice(offset).some(r => r.hex === hex),
                "Missing " + topic + " " + (hex || "empty packet"));
        }
        async function broadcasts() {
            const n = wire.updates.length;
            await until(() => wire.updates.length >= n + 3, "Missing periodic updates");
        }
        async function submit(sample, { hold, hex, filled } = {}) {
            const before = await state();
            const index = wire.writes.length, offset = messages().length;
            wire.hold = hold;
            if (sample !== null && !filled) await fill(a, sample);
            await inputs(a, sample ?? before.dartStatusSample);
            if (sample !== null) assert.equal(await save.innerText(), Object.keys(sample).length ? "保存样本" : "保存空包");
            await (sample === null ? clear : save).click();
            await until(() => wire.writes.length > index, "Missing dart edit");
            const packet = wire.writes[index];
            assert.deepEqual(packet.body, {
                command: COMMAND, sample, expected_robot_id: before.currentRobotId,
                expected_round: before.gameStatus.current_round, expected_generation: before.dartStatusGeneration
            });
            if (hold === "request") return packet;
            await until(() => packet.reply, "Missing edit acknowledgement");
            const after = await snapshot(before.currentRobotId, before.gameStatus.current_round, sample);
            assert.notEqual(after.dartStatusGeneration, before.dartStatusGeneration);
            assert.deepEqual(packet.reply, { ok: true, dartStatusGeneration: after.dartStatusGeneration });
            for (const key of ["dartStatus", "dartStatusByTeam", "selectedDartTeam", "lastEventCommand",
                "sentryStatusSample", "sentryStatusGeneration", "performanceSample", "performanceGeneration"]) {
                assert.deepEqual(after[key], before[key], "Dart edit changed " + key);
            }
            await ui(a, "target_id:enabled").waitFor();
            await inputs(a, sample);
            assert.equal(await clear.isEnabled(), sample !== null);
            assert.equal(await save.isEnabled(), sample === null);
            assert.equal(wire.writes.length, index + 1);
            if (hex !== undefined) await delivered(hex, offset);
            return packet;
        }
        const capture = name => captureCard(card, directory, name, screenshots);

        await a.goto(url);
        await a.locator(".connection.active").waitFor();
        await card.waitFor();
        await until(() => wire.updates.length, "Socket.IO did not upgrade");
        await readOnly(a);
        assert.equal((await snapshot(1, 1, null)).mqttConnected, online);
        await a.locator(".protocol-deck-summary").click();
        await card.waitFor({ state: "hidden" });
        await a.emulateMedia({ reducedMotion: "reduce" });
        await a.locator('a[href="#dart-sample"]').first().click();
        await card.waitFor();
        await until(() => card.evaluate(el => {
            const box = el.getBoundingClientRect();
            return el.contains(document.elementFromPoint(box.left + 24, box.top + 14)) &&
                box.top >= document.querySelector(".app-header").getBoundingClientRect().bottom;
        }), "Heading hidden after following dart link");

        step = "five targets and three gate states";
        await select(6, 1, null);
        await card.getByText("飞镖目标与闸门同步样本", { exact: true }).waitFor();
        await ui(a, "link").filter({ hasText: online ? "MQTT 已连接" : /MQTT 未连接.*保存/ }).waitFor();
        assert.equal(await clear.innerText(), "清除并停发");
        assert.equal(await clear.isEnabled(), false);
        const choose = name => card.getByRole("button", { name, exact: true }).click();
        // §2.2.30. Independent literal bytes, including explicitly closed gates.
        for (const [id, open, hex] of [[1, 0, "08011000"], [2, 1, "08021001"], [3, 2, "08031002"],
            [4, 1, "08041001"], [5, 2, "08051002"]]) {
            await choose(id + " " + TARGETS[id]);
            await choose(open + " " + GATES[open]);
            await submit({ target_id: id, open }, { filled: true, hex });
        }
        await capture("known");

        step = "invalid decimal input";
        const version = (await state()).dartStatusGeneration;
        const invalid = ["-1", "1.5", "0x12", "1e2", "NaN", "4294967296"];
        for (const key of FIELDS) {
            for (const raw of invalid) {
                await ui(a, key).fill(raw);
                assert.equal(await save.isEnabled(), false, key + " accepted " + raw);
                assert.equal(await ui(a, key).getAttribute("aria-invalid"), "true");
                await ui(a, "feedback").filter({ hasText: /4294967295/ }).waitFor();
            }
            if (key === "open") await capture("invalid");
            await ui(a, "revert").click();
            await inputs(a, RED);
        }
        assert.equal((await state()).dartStatusGeneration, version);
        assert.equal(wire.writes.length, 5);

        step = "raw unknown values and narrow viewport";
        await select(106, 1, null);
        await submit(BLUE, { hex: "08ffffffff0f10ffffffff0f" });
        for (const width of [390, 320]) {
            await a.setViewportSize({ width, height: 820 });
            await capture("unknown-" + width);
            await fill(a, ZERO);
            await ui(a, "revert").click();
            await inputs(a, BLUE);
        }
        await a.setViewportSize({ width: 1366, height: 900 });

        step = "other seats and red restore";
        for (const robot of [7, 107, 101, 3, 103]) await select(robot, 1, null);
        await capture("excluded");
        await select(6, 1, RED);
        const b = await open();
        await b.addInitScript(() => localStorage.setItem("currentRobotId", "106"));
        await b.goto(url);
        await owner(b, 6, 1);
        await inputs(b, RED);

        step = "independent drafts and posture";
        await fill(a, ZERO);
        await fill(b, { open: 1 });
        await a.locator("#sentry-posture_id").fill("3");
        await a.locator("#sentry-save").click();
        await a.locator("#sentry-saved").filter({ hasText: "移动" }).waitFor();
        await delivered("0803", 0, "SentryStatusSync");
        await broadcasts();
        await inputs(a, ZERO);
        await inputs(b, { open: 1 });
        const before = await snapshot(6, 1, RED);
        assert.deepEqual(before.sentryStatusSample, { posture_id: 3 });

        step = "explicit zero and whole replacement";
        await submit(ZERO, { filled: true, hex: "08001000" });
        await inputs(b, ZERO);
        await ui(b, "feedback").filter({ hasText: /草稿|变化|变更|已更新/ }).waitFor();
        await choose("省略目标");
        await submit({ open: 0 }, { filled: true, hex: "1000" });
        await choose("2 基地固定目标");
        await choose("省略闸门");
        await submit({ target_id: 2 }, { filled: true, hex: "0802" });
        await submit(null);
        if (online) {
            const count = messages().length, ticks = messages("SentryStatusSync").length;
            await until(() => messages("SentryStatusSync").length >= ticks + 2, "Posture stopped after dart clear");
            assert.equal(messages().length, count, "Dart still publishing after clear");
        }
        await a.locator("#sentry-clear").click();
        await a.locator("#sentry-saved").filter({ hasText: "未配置" }).waitFor();
        await submit({}, { hex: "" });
        await capture("empty");

        step = "stale save from first editor";
        await inputs(b, {});
        const pending = await submit({ target_id: 999 }, { hold: "request" });
        assert.equal(await save.isEnabled(), false);
        async function peerEdit(sample) {
            await fill(b, sample);
            await ui(b, "save").click();
            await inputs(a, sample);
            await snapshot(6, 1, sample);
        }
        await peerEdit({ open: 1 });
        pending.release();
        await until(() => pending.reply, "Missing rejection");
        assert.equal(pending.reply.ok, false);
        await snapshot(6, 1, { open: 1 });

        step = "mouse press cannot clear peer replacement";
        const count = wire.writes.length;
        await clear.hover();
        await a.mouse.down();
        try {
            await peerEdit({ open: 2 });
            await clear.hover();
            assert.ok(await clear.evaluate(el => el.matches(":hover")));
        } finally {
            await a.mouse.up();
        }
        await broadcasts();
        assert.equal(wire.writes.length, count);
        await snapshot(6, 1, { open: 2 });

        step = "disconnect during draft, peer switches seat";
        await fill(b, { open: 88 });
        await b.context().setOffline(true);
        try {
            await b.locator(".connection.active").waitFor({ state: "hidden" });
            await readOnly(b);
            await select(106, 1, BLUE);
            await submit({ open: 2 }, { hex: "1002" });
        } finally {
            await b.context().setOffline(false);
        }
        await b.locator(".connection.active").waitFor({ timeout: 15000 });
        await owner(b, 106, 1);
        await inputs(b, { open: 2 });
        await snapshot(106, 1, { open: 2 });

        step = "late acknowledgement after round change";
        const previous = await submit(RED, { hold: "reply" });
        await referee(b, "set_round_config", { total_rounds: 3, current_round: 2 });
        await owner(a, 106, 2);
        await inputs(a, null);
        await snapshot(106, 2, null);
        const later = await submit(ZERO, { hold: "request" });
        previous.release();
        await broadcasts();
        assert.equal(await save.isEnabled(), false);
        assert.doesNotMatch(await ui(a, "feedback").innerText(), /已保存|成功/);
        later.release();
        await until(() => later.reply, "Missing new reply");
        assert.equal(later.reply.ok, true);
        await inputs(a, ZERO);
        await snapshot(106, 2, ZERO);

        step = "timeout before switching seats";
        const late = await submit({ open: 99 }, { hold: "request" });
        await ui(a, "feedback").filter({ hasText: /未收到|超时/ }).waitFor({ timeout: 10000 });
        await snapshot(106, 2, ZERO);
        await select(6, 2, null);
        await submit(RED);
        late.release();
        await until(() => late.reply, "Missing rejection of timed-out request");
        assert.equal(late.reply.ok, false);
        await inputs(a, RED);
        await snapshot(6, 2, RED);
        await select(106, 2, ZERO);

        step = "reset while editing";
        await fill(a, BLUE);
        await referee(b, "reset_all");
        await inputs(a, null);
        await snapshot(106, 2, null);
        await select(6, 2, null);
        const allowed = [COMMAND, "set_current_robot", "set_sentry_status_sample"];
        assert.deepEqual(wire.commands.filter(name => !allowed.includes(name)), []);
        assert.ok(wire.writes.every(item => typeof item.reply?.ok === "boolean"));
        assert.deepEqual(errors, []);
        fs.writeFileSync(path.join(directory, "checks.json"), JSON.stringify({ checks, screenshots, writes: wire.writes }, null, 2));
        fs.writeFileSync(path.join(directory, "browser.json"), JSON.stringify({
            mqttConnected: online, checks: checks.length, screenshots: screenshots.length, invalid: invalid.length * FIELDS.length,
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
