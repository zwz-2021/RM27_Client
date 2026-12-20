// AT-029/062/063. Run only with an isolated loopback simulator.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { chromium } = require("playwright-core");

const COMMAND = "set_performance_sample";
const FIELDS = ["shooter", "chassis", "sentry_control"];
const MAX = 4294967295;
const FULL = { shooter: 1, chassis: 2, sentry_control: 0 };
const CASES = [
    [3, FULL, ["冷却优先", "功率优先", "0 自动"]],
    [4, { shooter: 0 }, ["未知", "0"]],
    [5, { chassis: MAX }, ["未知", String(MAX)]],
    [103, { shooter: MAX, chassis: 0, sentry_control: MAX }, ["未知", String(MAX)]],
    [104, { shooter: 2, chassis: 1, sentry_control: 1 }, ["爆发优先", "血量优先", "1 半自动"]],
    [105, {}, ["空包"]]
];

async function until(test, message, timeout = 8000) {
    const end = Date.now() + timeout;
    while (!await test()) {
        assert.ok(Date.now() < end, message);
        await delay(25);
    }
}

// Delay individual real Socket.IO frames. Neither replies nor update events are fabricated.
async function observe(page) {
    const wire = { commands: [], writes: [], updates: [], hold: null, upgraded: false };
    await page.routeWebSocket(/\/socket\.io\//, client => {
        const server = client.connectToServer();
        wire.close = async () => {
            await server.close({ code: 1000 });
            await page.locator(".connection.active").waitFor({ state: "hidden" });
        };
        const ids = new Map();
        client.onMessage(frame => {
            if (frame === "5") wire.upgraded = true;
            const match = typeof frame === "string" && /^42(\d*)(\[.*\])$/.exec(frame);
            if (match) {
                const [event, body] = JSON.parse(match[2]);
                if (event === "referee_command") {
                    wire.commands.push(body.command);
                    if (body.command === COMMAND) {
                        const item = { body, hold: wire.hold };
                        wire.hold = null;
                        ids.set(match[1], item);
                        wire.writes.push(item);
                        if (item.hold === "request") {
                            item.release = () => server.send(frame);
                            return;
                        }
                    }
                }
            }
            server.send(frame);
        });
        server.onMessage(frame => {
            const ack = typeof frame === "string" && /^43(\d+)(\[.*\])$/.exec(frame);
            if (ack && ids.has(ack[1])) {
                const item = ids.get(ack[1]);
                item.reply = JSON.parse(ack[2])[0];
                if (item.hold === "reply") {
                    item.release = () => client.send(frame);
                    return;
                }
            }
            if (typeof frame === "string" && frame.startsWith('42["update",')) {
                const [, state] = JSON.parse(frame.slice(2));
                wire.updates.push(state.performanceGeneration);
            }
            client.send(frame);
        });
    });
    return wire;
}

// A separate referee connection performs administrative changes, never the editor's socket.
async function referee(page, command, fields = {}) {
    const reply = await page.evaluate(async body => {
        const socket = window.io({ forceNew: true, reconnection: false, transports: ["websocket"] });
        try {
            return await new Promise((resolve, reject) => {
                socket.on("connect_error", reject);
                socket.timeout(5000).emit("referee_command", body, (err, answer) => err ? reject(err) : resolve(answer));
            });
        } finally {
            socket.disconnect();
        }
    }, { command, ...fields });
    assert.equal(reply?.ok, true, JSON.stringify({ command, reply }));
}

const ui = (page, key) => page.locator("#performance-" + key);
const cells = sample => FIELDS.map(key => String(sample?.[key] ?? ""));

async function fill(page, sample) {
    for (const key of FIELDS) await ui(page, key).fill(String(sample[key] ?? ""));
}

async function inputs(page, sample) {
    const expected = cells(sample);
    await until(async () => {
        const actual = await Promise.all(FIELDS.map(key => ui(page, key).inputValue()));
        return actual.every((value, index) => value === expected[index]);
    }, "Missing draft " + JSON.stringify(expected));
}

async function owner(page, robot, round) {
    const header = ui(page, "owner");
    await header.filter({ hasText: robot < 100 ? "红" : "蓝" })
        .filter({ hasText: new RegExp("\\b" + robot + "\\b") })
        .filter({ hasText: new RegExp("第\\s*" + round + "\\s*局") }).waitFor();
    await ui(page, "shooter:enabled").waitFor();
}

async function readOnly(page) {
    const active = ui(page, "sample").locator("input:enabled:visible, #performance-save:enabled:visible, " +
                                              "#performance-clear:enabled:visible");
    await until(async () => await active.count() === 0, "An invalid seat or offline client retained write access");
}

async function run() {
    const [url, directory, mode] = process.argv.slice(2);
    assert.ok(["online", "offline"].includes(mode));
    const online = mode === "online";
    assert.equal(new URL(url).hostname, "127.0.0.1");
    const browser = await chromium.launch({ channel: "msedge" });
    const pages = [], errors = [], checks = [], screenshots = [];
    let step = "open";
    const open = async () => {
        const page = await browser.newPage({ baseURL: url, locale: "zh-CN", viewport: { width: 1366, height: 900 },
            extraHTTPHeaders: { Connection: "close" } });
        page.setDefaultTimeout(8000);
        page.on("pageerror", error => errors.push(error.message));
        pages.push(page);
        return page;
    };
    let wire;
    try {
        const a = await open();
        wire = await observe(a);
        const card = ui(a, "sample");
        const save = ui(a, "save");
        const feedback = ui(a, "feedback");
        const state = async () => {
            const reply = await a.request.get("/api/state", { headers: { Connection: "close" } });
            assert.ok(reply.ok());
            return reply.json();
        };
        async function snapshot(robot, round, sample) {
            const view = await state();
            assert.deepEqual([view.currentRobotId, view.gameStatus.current_round, view.performanceSample],
                [robot, round, sample]);
            assert.ok(view.performanceGeneration);
            await until(() => wire.updates.includes(view.performanceGeneration), "Missing matching Socket.IO broadcast");
            checks.push({ step, robot, round, sample });
            return view;
        }
        async function select(robot, round, sample) {
            await a.locator(".robot-selector select").selectOption(String(robot));
            await owner(a, robot, round);
            await inputs(a, sample);
            return snapshot(robot, round, sample);
        }
        async function submit(sample, hold = null) {
            const before = await state();
            const index = wire.writes.length;
            wire.hold = hold;
            if (sample !== null) await fill(a, sample);
            await ui(a, sample === null ? "clear" : "save").click();
            await until(() => wire.writes.length > index, "Missing performance write");
            const packet = wire.writes[index];
            assert.deepEqual(packet.body, {
                command: COMMAND, sample, expected_robot_id: before.currentRobotId,
                expected_round: before.gameStatus.current_round, expected_generation: before.performanceGeneration
            });
            if (hold === "request") return packet;
            await until(() => packet.reply, "Missing save reply");
            assert.equal(packet.reply.ok, true);
            const current = await snapshot(before.currentRobotId, before.gameStatus.current_round, sample);
            assert.notEqual(current.performanceGeneration, before.performanceGeneration);
            assert.equal(packet.reply.performanceGeneration, current.performanceGeneration);
            assert.deepEqual(current.robotStaticStatus, before.robotStaticStatus);
            assert.deepEqual(current.robotPerformanceSelectionSync, before.robotPerformanceSelectionSync);
            if (!hold) {
                await ui(a, "shooter:enabled").waitFor();
                await inputs(a, sample);
            }
            assert.equal(wire.writes.length, index + 1);
            return packet;
        }
        async function capture(name) {
            await card.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }));
            await card.screenshot({ path: path.join(directory, name + ".png") });
            const size = await card.evaluate(el => {
                const box = el.getBoundingClientRect();
                const controls = [...el.querySelectorAll("input, button")].filter(node => node.offsetWidth);
                const clipped = controls.filter(node => {
                    const r = node.getBoundingClientRect();
                    return r.left < box.left - 1 || r.right > box.right + 1 || node.scrollWidth > node.clientWidth + 2;
                }).map(node => node.id || node.textContent);
                return { left: box.left, right: box.right, width: innerWidth, overflow: el.scrollWidth - el.clientWidth, clipped };
            });
            assert.ok(size.left >= -1 && size.right <= size.width + 1 && size.overflow <= 2, JSON.stringify(size));
            assert.deepEqual(size.clipped, []);
            screenshots.push({ name, ...size });
        }

        await a.goto(url);
        await a.locator(".connection.active").waitFor();
        await card.waitFor();
        await until(() => wire.upgraded && wire.updates.length, "Socket.IO did not upgrade");
        await readOnly(a);
        await a.locator(".protocol-deck-summary").click();
        await card.waitFor({ state: "hidden" });
        // Disable smooth scrolling during this check: a moving panel can be
        // briefly visible before its heading slides under the sticky header.
        await a.emulateMedia({ reducedMotion: "reduce" });
        await a.getByRole("link", { name: "步兵性能同步样本" }).click();
        await card.waitFor();
        await until(() => card.evaluate(el => {
            const box = el.getBoundingClientRect();
            return el.contains(document.elementFromPoint(box.left + 24, box.top + 14)) &&
                box.top >= document.querySelector(".app-header").getBoundingClientRect().bottom;
        }), "The performance heading is hidden after following the static status link");
        await a.emulateMedia({ reducedMotion: "no-preference" });
        await ui(a, "link").filter({ hasText: online ? /^\s*MQTT 已连接\s*$/ : /^\s*MQTT 未连接\s*$/ }).waitFor();
        assert.equal((await snapshot(1, 1, null)).mqttConnected, online);
        assert.equal(await a.getByRole("button", { name: "发送性能同步", exact: true }).count(), 0);
        for (const [robot, sample, labels] of CASES) {
            step = "save for " + robot;
            await select(robot, 1, null);
            await ui(a, "saved").filter({ hasText: "未配置" }).waitFor();
            await submit(sample);
            for (const label of labels) await ui(a, "saved").filter({ hasText: label }).waitFor();
            if (robot === 3) {
                await ui(a, "link").filter({ hasText: online ? "MQTT 已连接" : "MQTT 未连接，可保存，暂不下发" }).waitFor();
                await capture("known");
                step = "preset choices are only a draft";
                for (const name of ["2 爆发优先", "1 血量优先", "1 半自动"]) {
                    await card.getByRole("button", { name, exact: true }).click();
                }
                await inputs(a, { shooter: 2, chassis: 1, sentry_control: 1 });
                const omit = card.getByRole("button", { name: /^省略/ });
                assert.equal(await omit.count(), 3);
                for (const button of await omit.all()) await button.click();
                await inputs(a, {});
                await ui(a, "revert").click();
                await inputs(a, FULL);
                await snapshot(3, 1, FULL);
            }
            if (robot === 103) {
                for (const width of [390, 320]) {
                    await a.setViewportSize({ width, height: 820 });
                    await capture("unknown-" + width);
                    await ui(a, "chassis").fill("2");
                    await ui(a, "revert").click();
                    await inputs(a, sample);
                }
                await a.setViewportSize({ width: 1366, height: 900 });
            }
            if (robot === 105) await capture("empty");
        }
        step = "excluded after infantry";
        await a.locator(".robot-selector select").selectOption("101");
        await readOnly(a);
        await snapshot(101, 1, null);
        await capture("excluded");
        for (const [robot, sample] of [...CASES].reverse()) {
            step = "restore " + robot;
            await select(robot, 1, sample);
        }
        assert.equal(wire.writes.length, CASES.length);

        step = "draft, ordinary updates and isolation";
        const b = await open();
        // An operator opening a second page must not seize the current seat.
        await b.addInitScript(() => localStorage.setItem("currentRobotId", "105"));
        await b.goto(url);
        await owner(b, 3, 1);
        await inputs(b, FULL);
        const unchanged = (await state()).performanceGeneration;
        await fill(a, { shooter: 0, chassis: MAX });
        const received = wire.updates.length;
        await referee(b, "send_robot_static_status", { robot_id: 3, performance_system_shooter: 2, performance_system_chassis: 1 });
        await referee(b, "set_robot_performance_selection_sync", { shooter: 2, chassis: 1, sentry_control: 1 });
        await until(() => wire.updates.length >= received + 4, "Periodic updates stopped");
        const staticChange = await snapshot(3, 1, FULL);
        assert.equal(staticChange.performanceGeneration, unchanged);
        assert.equal(staticChange.robotStaticStatus.performance_system_shooter, 2);
        assert.equal(staticChange.robotStaticStatus.performance_system_chassis, 1);
        assert.deepEqual(staticChange.robotPerformanceSelectionSync, { shooter: 2, chassis: 1, sentry_control: 1 });
        await inputs(a, { shooter: 0, chassis: MAX });
        await ui(a, "saved").filter({ hasText: "冷却优先" }).waitFor();
        await capture("dirty");
        await ui(a, "revert").click();
        await inputs(a, FULL);

        step = "invalid decimal text";
        const invalid = ["-1", "1.5", "0x12", "1e2", "NaN", "4294967296"];
        for (const key of FIELDS) {
            for (const value of invalid) {
                await ui(a, key).fill(value);
                assert.equal(await save.isEnabled(), false, key + " accepted " + value);
            }
            if (key === "shooter") await capture("invalid");
            await ui(a, "revert").click();
            await inputs(a, FULL);
        }
        assert.equal((await state()).performanceGeneration, unchanged);
        assert.equal(wire.writes.length, CASES.length);

        step = "replace, clear and empty";
        await fill(b, { shooter: 88 });
        await submit({ chassis: 0 });
        await inputs(b, { chassis: 0 });
        await ui(b, "feedback").filter({ hasText: /草稿|变化|变更|已更新/ }).waitFor();
        await submit(null);
        await ui(a, "saved").filter({ hasText: "未配置" }).waitFor();
        await submit({});
        await ui(a, "saved").filter({ hasText: "空包" }).waitFor();

        step = "two editors, stale request";
        await inputs(b, {});
        const pending = await submit({ chassis: 42 }, "request");
        assert.equal(await save.isEnabled(), false);
        await fill(b, { shooter: 77 });
        await ui(b, "save").click();
        await ui(b, "saved").filter({ hasText: "77" }).waitFor();
        pending.release();
        await until(() => pending.reply, "Missing rejection");
        assert.equal(pending.reply.ok, false);
        await inputs(a, { shooter: 77 });
        await snapshot(3, 1, { shooter: 77 });

        step = "mouse held on clear across a peer's replacement";
        const clear = ui(a, "clear");
        const beforeClick = wire.writes.length;
        await clear.hover();
        await a.mouse.down();
        try {
            await fill(b, { shooter: 78 });
            await ui(b, "save").click();
            await ui(a, "saved").filter({ hasText: "78" }).waitFor();
            await inputs(a, { shooter: 78 });
            // Scroll anchoring may move the panel. Release on the actual replacement button.
            await clear.hover();
            assert.ok(await clear.evaluate(el => el.matches(":hover")), "Pointer left the clear button");
        } finally {
            await a.mouse.up();
        }
        const afterClick = wire.updates.length;
        await until(() => wire.updates.length >= afterClick + 2, "Missing broadcasts after mouse-up");
        assert.equal(wire.writes.length, beforeClick, "An old press cleared the peer's saved sample");
        await snapshot(3, 1, { shooter: 78 });

        step = "delayed successful reply after round change";
        const earlier = await submit({ chassis: 26 }, "reply");
        await referee(b, "set_round_config", { total_rounds: 3, current_round: 2 });
        await owner(a, 3, 2);
        await inputs(a, null);
        await snapshot(3, 2, null);
        const later = await submit({ sentry_control: 0 }, "request");
        const count = wire.updates.length;
        earlier.release();
        await until(() => wire.updates.length > count, "Missing broadcast after old reply");
        assert.equal(await save.isEnabled(), false);
        assert.doesNotMatch(await feedback.innerText(), /已保存|成功/);
        later.release();
        await until(() => later.reply, "No current reply");
        assert.equal(later.reply.ok, true);
        await inputs(a, { sentry_control: 0 });
        await snapshot(3, 2, { sentry_control: 0 });

        step = "timeout and old seat";
        const late = await submit({ shooter: 7 }, "request");
        await feedback.filter({ hasText: /未收到|超时/ }).waitFor({ timeout: 10000 });
        await capture("timeout");
        await snapshot(3, 2, { sentry_control: 0 });
        await select(103, 2, null);
        await submit({ chassis: MAX });
        late.release();
        await until(() => late.reply, "No old seat reply");
        assert.equal(late.reply.ok, false);
        await inputs(a, { chassis: MAX });
        await snapshot(103, 2, { chassis: MAX });
        await select(3, 2, { sentry_control: 0 });

        step = "disconnect, reconnect and reset";
        await inputs(b, { sentry_control: 0 });
        await fill(b, { shooter: 99 });
        await b.context().setOffline(true);
        try {
            await b.locator(".connection.active").waitFor({ state: "hidden" });
            await readOnly(b);
            assert.equal(await b.locator(".robot-selector select").isEnabled(), false);
            await select(103, 2, { chassis: MAX });
            await submit(FULL);
        } finally {
            await b.context().setOffline(false);
        }
        await b.locator(".connection.active").waitFor({ timeout: 15000 });
        await owner(b, 103, 2);
        await inputs(b, FULL);
        assert.equal(await b.locator(".robot-selector select").inputValue(), "103");
        const reconnected = wire.updates.length;
        await until(() => wire.updates.length >= reconnected + 2, "Missing broadcasts after reconnect");
        await snapshot(103, 2, FULL);
        step = "same-round reset";
        const beforeReset = await select(3, 2, { sentry_control: 0 });
        await referee(b, "reset_all");
        await owner(a, 3, 2);
        await inputs(a, null);
        assert.notEqual((await snapshot(3, 2, null)).performanceGeneration, beforeReset.performanceGeneration);
        await submit({ shooter: 2 });
        await fill(a, { shooter: 100 });
        await referee(b, "reset_all");
        await inputs(a, null);
        await snapshot(3, 2, null);
        await select(103, 2, null);
        assert.deepEqual(wire.commands.filter(name => ![COMMAND, "set_current_robot"].includes(name)), []);
        assert.ok(wire.writes.every(item => typeof item.reply?.ok === "boolean"));
        assert.deepEqual(errors, []);
        fs.writeFileSync(path.join(directory, "checks.json"), JSON.stringify({ checks, screenshots, writes: wire.writes }, null, 2));
        fs.writeFileSync(path.join(directory, "browser.json"), JSON.stringify({
            mqttConnected: online, checks: checks.length, screenshots: screenshots.length, seats: CASES.length, invalid: FIELDS.length * invalid.length,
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
                    // Let Edge close the active Socket.IO transport before its context disappears.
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
