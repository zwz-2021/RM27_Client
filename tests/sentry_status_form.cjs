// AT-049/062/063. Use only with the temporary local simulator started by check_sentry_status_ui.py.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { chromium } = require("playwright-core");

const COMMAND = "set_sentry_status_sample";
const RED = { posture_id: 3, is_weakened: false, is_powered: true };
const BLUE = { posture_id: 4294967295, is_weakened: true, is_powered: true };
const ZERO = { posture_id: 0, is_weakened: false };
const FIELDS = ["posture_id", "is_weakened", "is_powered"];
const ui = (page, key) => page.locator("#sentry-" + key);

async function until(test, message) {
    const end = Date.now() + 8000;
    while (!await test()) {
        assert.ok(Date.now() < end, message);
        await delay(25);
    }
}

// Delay a real outgoing edit or its reply. Never synthesize a state or acknowledgement.
async function observe(page) {
    const wire = { commands: [], writes: [], updates: [], hold: null };
    await page.routeWebSocket(/\/socket\.io\//, client => {
        const server = client.connectToServer();
        wire.close = async () => {
            await server.close({ code: 1000 });
            await page.locator(".connection.active").waitFor({ state: "hidden" });
        };
        const ids = new Map();
        client.onMessage(frame => {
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
                wire.updates.push(JSON.parse(frame.slice(2))[1].sentryStatusGeneration);
            }
            client.send(frame);
        });
    });
    return wire;
}

async function referee(page, command, fields = {}) {
    const reply = await page.evaluate(body => {
        const socket = window.io({ forceNew: true, reconnection: false, transports: ["websocket"] });
        return new Promise((resolve, reject) => {
            socket.on("connect_error", reject);
            socket.timeout(5000).emit("referee_command", body, (err, result) => err ? reject(err) : resolve(result));
        }).finally(() => socket.disconnect());
    }, { command, ...fields });
    assert.equal(reply?.ok, true, JSON.stringify(reply));
}

async function fill(page, sample) {
    await ui(page, "posture_id").fill(String(sample.posture_id ?? ""));
    for (const key of FIELDS.slice(1)) await ui(page, key).selectOption(String(sample[key] ?? ""));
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
    if ([6, 106].includes(robot)) await ui(page, "posture_id:enabled").waitFor();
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
        wire = await observe(a);
        const card = ui(a, "sample"), save = ui(a, "save"), saved = ui(a, "saved"), clear = ui(a, "clear");
        async function state() {
            const reply = await a.request.get("/api/state", { headers: { Connection: "close" } });
            assert.ok(reply.ok());
            return reply.json();
        }
        async function snapshot(robot, round, sample) {
            const view = await state();
            assert.deepEqual([view.currentRobotId, view.gameStatus.current_round, view.sentryStatusSample],
                [robot, round, sample]);
            assert.ok(view.sentryStatusGeneration);
            await until(() => wire.updates.includes(view.sentryStatusGeneration), "Missing Socket.IO broadcast");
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
        async function submit(sample, hold = null) {
            const before = await state();
            const index = wire.writes.length;
            wire.hold = hold;
            if (sample !== null) await fill(a, sample);
            await (sample === null ? clear : save).click();
            await until(() => wire.writes.length > index, "Missing sentry edit");
            const packet = wire.writes[index];
            assert.deepEqual(packet.body, {
                command: COMMAND, sample, expected_robot_id: before.currentRobotId,
                expected_round: before.gameStatus.current_round, expected_generation: before.sentryStatusGeneration
            });
            if (hold === "request") return packet;
            await until(() => packet.reply, "Missing save reply");
            assert.equal(packet.reply.ok, true);
            const current = await snapshot(before.currentRobotId, before.gameStatus.current_round, sample);
            assert.notEqual(current.sentryStatusGeneration, before.sentryStatusGeneration);
            assert.equal(packet.reply.sentryStatusGeneration, current.sentryStatusGeneration);
            assert.deepEqual(current.sentryStatusSync, before.sentryStatusSync);
            assert.deepEqual(current.lastSentryCtrlResult, before.lastSentryCtrlResult);
            if (!hold) {
                await ui(a, "posture_id:enabled").waitFor();
                await inputs(a, sample);
            }
            assert.equal(wire.writes.length, index + 1);
            return packet;
        }
        async function delivered(hex) {
            if (!online) return;
            // Each literal checked here occurs for the first time in this scenario.
            await until(() => {
                const lines = fs.readFileSync(path.join(directory, "subscriber.jsonl"), "utf8").split("\n");
                return lines.slice(0, -1).some(line => JSON.parse(line).hex === hex);
            }, "Subscriber did not receive " + (hex || "a zero-byte report"));
        }
        async function capture(name) {
            await card.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }));
            await card.screenshot({ path: path.join(directory, name + ".png") });
            const size = await card.evaluate(el => {
                const box = el.getBoundingClientRect();
                const controls = [...el.querySelectorAll("input, button, select")].filter(node => node.offsetWidth);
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
        await until(() => wire.updates.length, "Socket.IO did not upgrade");
        await readOnly(a);
        assert.equal((await snapshot(1, 1, null)).mqttConnected, online);
        await a.locator(".protocol-deck-summary").click();
        await card.waitFor({ state: "hidden" });
        await a.emulateMedia({ reducedMotion: "reduce" });
        await a.locator('a[href="#sentry-sample"]').first().click();
        await card.waitFor();
        await until(() => card.evaluate(el => {
            const box = el.getBoundingClientRect();
            return el.contains(document.elementFromPoint(box.left + 24, box.top + 14)) &&
                box.top >= document.querySelector(".app-header").getBoundingClientRect().bottom;
        }), "Heading hidden after following sentry link");

        step = "red seat and independent flags";
        await select(6, 1, null);
        await saved.filter({ hasText: "未配置" }).waitFor();
        await ui(a, "link").filter({ hasText: online ? "MQTT 已连接" : /MQTT 未连接.*保存/ }).waitFor();
        assert.equal(await clear.isEnabled(), false);
        for (const key of FIELDS.slice(1)) {
            const options = await ui(a, key).locator("option").evaluateAll(nodes => nodes.map(n => [n.value, n.text.trim()]));
            assert.deepEqual(Object.fromEntries(options), { "": "省略", false: "否", true: "是" });
        }
        await submit(RED);
        for (const label of ["移动", /弱化\s*否/, /强化\s*是/]) await saved.filter({ hasText: label }).waitFor();
        await delivered("080310001801");
        await capture("known");
        const version = (await state()).sentryStatusGeneration;
        for (const [value, label] of [[1, "进攻"], [2, "防御"], [3, "移动"]]) {
            await card.getByRole("button", { name: value + " " + label, exact: true }).click();
            await inputs(a, { ...RED, posture_id: value });
        }
        await card.getByRole("button", { name: "省略姿态" }).click();
        await inputs(a, { is_weakened: false, is_powered: true });
        await ui(a, "revert").click();
        await inputs(a, RED);

        step = "invalid decimal text";
        const invalid = ["-1", "1.5", "0x12", "1e2", "NaN", "4294967296"];
        for (const raw of invalid) {
            await ui(a, "posture_id").fill(raw);
            assert.equal(await save.isEnabled(), false, "accepted " + raw);
            assert.equal(await ui(a, "posture_id").getAttribute("aria-invalid"), "true");
        }
        await capture("invalid");
        await ui(a, "revert").click();
        await inputs(a, RED);
        assert.equal((await state()).sentryStatusGeneration, version);
        assert.equal(wire.writes.length, 1);

        step = "blue raw value and both flags true";
        await select(106, 1, null);
        await submit(BLUE);
        await delivered("08ffffffff0f10011801");
        for (const label of ["4294967295", "未知", /弱化\s*是/, /强化\s*是/]) await saved.filter({ hasText: label }).waitFor();
        for (const width of [390, 320]) {
            await a.setViewportSize({ width, height: 820 });
            await capture("unknown-" + width);
            await fill(a, { posture_id: 2, is_powered: false });
            await ui(a, "revert").click();
            await inputs(a, BLUE);
        }
        await a.setViewportSize({ width: 1366, height: 900 });
        step = "excluded seats and independently saved infantry";
        for (const robot of [7, 107, 101, 3]) await select(robot, 1, null);
        await capture("excluded");
        await a.locator("#performance-shooter").fill("2");
        await a.locator("#performance-save").click();
        await a.locator("#performance-saved").filter({ hasText: "爆发优先" }).waitFor();
        await select(6, 1, RED);

        step = "draft survives normal updates and legacy demo";
        const b = await open();
        await b.addInitScript(() => localStorage.setItem("currentRobotId", "106"));
        await b.goto(url);
        await owner(b, 6, 1);
        await inputs(b, RED);
        await fill(a, ZERO);
        const before = (await state()).sentryStatusGeneration;
        const demo = ui(a, "demo");
        const demoPosture = demo.locator("select").first();
        await demoPosture.selectOption("2");
        await demoPosture.blur();
        const edited = wire.updates.length;
        await until(() => wire.updates.length >= edited + 3, "No updates after editing demo posture");
        assert.equal(await demoPosture.inputValue(), "2", "Periodic broadcast overwrote the demo draft");
        await demo.getByRole("button", { name: "更新演示姿态" }).click();
        await until(async () => (await state()).sentryStatusSync.posture_id === 2, "Legacy status did not update");
        const seen = wire.updates.length;
        await until(() => wire.updates.length >= seen + 3, "Periodic updates stopped");
        await inputs(a, ZERO);
        assert.equal((await snapshot(6, 1, RED)).sentryStatusGeneration, before);
        await saved.filter({ hasText: "移动" }).waitFor();

        step = "whole replacement, explicit zero, false and omitted flag";
        await fill(b, { posture_id: 2 });
        await submit(ZERO);
        await delivered("08001000");
        await inputs(b, ZERO);
        await ui(b, "feedback").filter({ hasText: /草稿|变化|变更|已更新/ }).waitFor();
        await saved.filter({ hasText: /强化\s*省略/ }).waitFor();
        await submit({ is_powered: false });
        await delivered("1800");
        await submit(null);
        await saved.filter({ hasText: "未配置" }).waitFor();
        assert.match(await save.innerText(), /空包/);
        await submit({});
        await saved.filter({ hasText: "空包" }).waitFor();
        await delivered("");
        await capture("empty");

        step = "delayed stale write";
        await inputs(b, {});
        const pending = await submit({ posture_id: 999 }, "request");
        assert.equal(await save.isEnabled(), false);
        await fill(b, { posture_id: 1 });
        await ui(b, "save").click();
        await saved.filter({ hasText: "进攻" }).waitFor();
        pending.release();
        await until(() => pending.reply, "Missing rejection");
        assert.equal(pending.reply.ok, false);
        await inputs(a, { posture_id: 1 });
        await snapshot(6, 1, { posture_id: 1 });

        step = "press clear before a peer's replacement, release after";
        const count = wire.writes.length;
        await clear.hover();
        await a.mouse.down();
        try {
            await fill(b, { posture_id: 2 });
            await ui(b, "save").click();
            await saved.filter({ hasText: "防御" }).waitFor();
            await inputs(a, { posture_id: 2 });
            await clear.hover();
            assert.ok(await clear.evaluate(el => el.matches(":hover")));
        } finally {
            await a.mouse.up();
        }
        const after = wire.updates.length;
        await until(() => wire.updates.length >= after + 2, "Missing updates after mouse-up");
        assert.equal(wire.writes.length, count, "Old press cleared the peer's new sample");
        await snapshot(6, 1, { posture_id: 2 });

        step = "disconnect and reconnect while the other page switches seats";
        await fill(b, { posture_id: 88 });
        await b.context().setOffline(true);
        try {
            await b.locator(".connection.active").waitFor({ state: "hidden" });
            await readOnly(b);
            await select(3, 1, null);
            assert.deepEqual((await state()).performanceSample, { shooter: 2 });
            await select(106, 1, BLUE);
            await submit({ is_weakened: false });
        } finally {
            await b.context().setOffline(false);
        }
        await b.locator(".connection.active").waitFor({ timeout: 15000 });
        await owner(b, 106, 1);
        await inputs(b, { is_weakened: false });
        await snapshot(106, 1, { is_weakened: false });

        step = "late acknowledgement cannot replace new-round draft";
        const previous = await submit(RED, "reply");
        await referee(b, "set_round_config", { total_rounds: 3, current_round: 2 });
        await owner(a, 106, 2);
        await inputs(a, null);
        await snapshot(106, 2, null);
        const later = await submit(ZERO, "request");
        const updates = wire.updates.length;
        previous.release();
        await until(() => wire.updates.length > updates, "No update after stale reply");
        assert.equal(await save.isEnabled(), false);
        assert.doesNotMatch(await ui(a, "feedback").innerText(), /已保存|成功/);
        later.release();
        await until(() => later.reply, "Missing new reply");
        assert.equal(later.reply.ok, true);
        await inputs(a, ZERO);
        await snapshot(106, 2, ZERO);

        step = "timeout before switching seats";
        const late = await submit({ posture_id: 99 }, "request");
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
        const allowed = [COMMAND, "set_current_robot", "set_performance_sample", "set_sentry_status_sync"];
        assert.deepEqual(wire.commands.filter(name => !allowed.includes(name)), []);
        assert.ok(wire.writes.every(item => typeof item.reply?.ok === "boolean"));
        assert.deepEqual(errors, []);
        fs.writeFileSync(path.join(directory, "checks.json"), JSON.stringify({ checks, screenshots, writes: wire.writes }, null, 2));
        fs.writeFileSync(path.join(directory, "browser.json"), JSON.stringify({
            mqttConnected: online, checks: checks.length, screenshots: screenshots.length, invalid: invalid.length,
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
