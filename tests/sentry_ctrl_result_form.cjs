// AT-006/008/011/014/050/062/063. Use only with the loopback launcher check_sentry_ctrl_result_ui.py.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { chromium } = require("playwright-core");

async function until(test, message) {
    const limit = Date.now() + 8000;
    while (!await test()) {
        assert.ok(Date.now() < limit, message);
        await delay(25);
    }
}

// Hold the actual acknowledgement so the pending-state check is independent of loopback speed.
async function observe(page) {
    const trace = { writes: [], updates: 0 };
    await page.routeWebSocket(/\/socket\.io\//, client => {
        const server = client.connectToServer();
        trace.close = () => server.close({ code: 1000 });
        const pending = new Map();
        client.onMessage(frame => {
            const match = typeof frame === "string" && /^42(\d*)(\[.*\])$/.exec(frame);
            if (match) {
                const [event, body] = JSON.parse(match[2]);
                if (event === "referee_command" && body.command === "send_sentry_ctrl_result") {
                    const item = { body };
                    trace.writes.push(item);
                    pending.set(match[1], item);
                }
            }
            server.send(frame);
        });
        server.onMessage(frame => {
            if (typeof frame === "string" && frame.startsWith('42["update",')) trace.updates++;
            const ack = typeof frame === "string" && /^43(\d+)(\[.*\])$/.exec(frame);
            if (ack && pending.has(ack[1])) {
                const item = pending.get(ack[1]);
                pending.delete(ack[1]);
                item.reply = JSON.parse(ack[2])[0];
                item.release = () => client.send(frame);
                return;
            }
            client.send(frame);
        });
    });
    return trace;
}

async function run() {
    const [url, directory, mode] = process.argv.slice(2);
    assert.ok(["online", "offline"].includes(mode));
    assert.equal(new URL(url).hostname, "127.0.0.1");
    const online = mode === "online";
    const browser = await chromium.launch({ channel: "msedge" });
    const errors = [], invalid = ["", "-1", "1.5", "0x1", "1e2", "NaN", "4294967296"];
    let page, trace, identityWait;
    try {
        page = await browser.newPage({ baseURL: url, locale: "zh-CN", viewport: { width: 1366, height: 900 },
            extraHTTPHeaders: { Connection: "close" } });
        page.setDefaultTimeout(8000);
        page.on("pageerror", error => errors.push(error.message));
        trace = await observe(page);
        const card = page.locator("#sentry-ctrl-demo");
        const ui = key => card.locator("#sentry-ctrl-" + key);
        const command = ui("command"), code = ui("code"), send = ui("send");
        const draft = () => Promise.all([command.inputValue(), code.inputValue()]);
        const capture = name => card.screenshot({ path: path.join(directory, name + ".png") });
        async function state() {
            const response = await page.request.get("/api/state", { headers: { Connection: "close" } });
            assert.ok(response.ok());
            return response.json();
        }
        async function updates() {
            const n = trace.updates;
            await until(() => trace.updates >= n + 3, "No periodic console broadcasts");
        }
        async function submit(id, value, index) {
            await command.selectOption(String(id));
            await code.fill(String(value));
            await code.blur();
            await updates();
            assert.deepEqual(await draft(), [String(id), String(value)], "Broadcast overwrote local draft");
            const before = await state();
            await send.click();
            await until(() => trace.writes[index]?.reply, "Missing real submission or response");
            const item = trace.writes[index];
            assert.deepEqual(item.body, { command: "send_sentry_ctrl_result", command_id: id, result_code: value,
                expected_generation: before.sentryCtrlGeneration, expected_mqtt_generation: before.mqttGeneration });
            assert.equal(item.reply.ok, true);
            assert.equal(item.reply.outcome, "submitted");
            assert.equal(await send.isEnabled(), false, "Second submission allowed before reply");
            item.release();
            await ui("feedback").filter({ hasText: "已提交" }).waitFor();
            await ui("last").filter({ hasText: "结果=" + value }).waitFor();
            await ui("send:enabled").waitFor();
            const after = await state();
            assert.deepEqual(after.lastSentryCtrlResult, { command_id: id, result_code: value });
            if (value === 0) assert.equal(after.sentryStatusSync.posture_id, 1);
            else assert.deepEqual(after.sentryStatusSync, before.sentryStatusSync);
            assert.equal(after.sentryStatusSample, null);
            assert.equal(after.sentryStatusGeneration, before.sentryStatusGeneration);
            assert.deepEqual(await draft(), [String(id), String(value)]);
            await capture("result-" + value);
        }

        async function hold(id, value, index) {
            await command.selectOption(String(id));
            await code.fill(String(value));
            await send.click();
            await until(() => trace.writes[index]?.reply, "No acknowledgement to hold");
            const item = trace.writes[index];
            assert.equal(item.body.command_id, id);
            assert.equal(item.body.result_code, value);
            assert.equal(await send.isEnabled(), false);
            return item;
        }
        async function checkWidth(width) {
            await page.setViewportSize({ width, height: 850 });
            await updates();
            const fits = await card.evaluate(node => node.scrollWidth <= node.clientWidth + 1 &&
                [...node.querySelectorAll("select,input,button,strong,p")].every(el =>
                    el.getBoundingClientRect().right <= node.getBoundingClientRect().right + 1));
            assert.ok(fits, "Demo form overflow at " + width);
            await capture("width-" + width);
        }
        await page.goto(url);
        await page.locator(".connection.active").waitFor();
        await card.waitFor();
        await updates();
        const first = await state();
        assert.equal(first.mqttConnected, online);
        assert.deepEqual(first.lastSentryCtrlResult, {});
        assert.deepEqual(await draft(), ["", ""]);
        assert.equal(await send.isEnabled(), false);
        const choices = await command.locator("option").evaluateAll(options => options.map(o => o.value).filter(Boolean));
        assert.deepEqual(choices, ["1", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]);
        if (online) {
            await until(async () => (await state()).sentryCtrlWait === "", "Initial prerequisites not confirmed");
            await code.fill("0");
            assert.equal(await send.isEnabled(), false, "No command selected");
            await command.selectOption("7");
            for (const raw of invalid) {
                await code.fill(raw);
                assert.equal(await send.isEnabled(), false, "Accepted invalid input " + raw);
            }
            await capture("invalid");
            assert.deepEqual((await state()).lastSentryCtrlResult, {});
            await submit(7, 0, 0);
            await submit(8, 4294967295, 1);
            await command.selectOption("12");
            for (const width of [1366, 390, 320]) await checkWidth(width);
            await page.setViewportSize({ width: 1366, height: 900 });
            const refused = await hold(1, 123, 2);
            assert.equal(refused.reply.ok, false);
            refused.release();
            await ui("feedback").filter({ hasText: "未接受" }).waitFor();
            await ui("send:enabled").waitFor();
            assert.deepEqual((await state()).lastSentryCtrlResult, { command_id: 8, result_code: 4294967295 });
            await capture("rejected");
            const previous = await hold(9, 1, 3);
            assert.equal(previous.reply.outcome, "submitted");
            await page.locator(".robot-selector select").selectOption("6");
            await until(async () => (await state()).currentRobotId === 6, "Seat change failed");
            await until(() => fs.existsSync(path.join(directory, "held-identity")), "No held identity receipt");
            await ui("feedback").filter({ hasText: "身份" }).waitFor();
            identityWait = (await state()).sentryCtrlWait;
            assert.match(identityWait, /身份/);
            assert.deepEqual(await draft(), ["", ""]);
            assert.deepEqual((await state()).lastSentryCtrlResult, {});
            await command.selectOption("12");
            await code.fill("3");
            assert.equal(await send.isEnabled(), false, "Submission enabled before identity confirmation");
            await updates();
            assert.deepEqual(await draft(), ["12", "3"]);
            assert.ok((await ui("feedback").innerText()).includes(identityWait));
            assert.equal(await send.isEnabled(), false);
            assert.equal(trace.writes.length, 4);
            await capture("waiting-identity");
            fs.writeFileSync(path.join(directory, "release-identity"), identityWait);
            await ui("send:enabled").waitFor();
            assert.equal((await state()).sentryCtrlWait, "");
            assert.deepEqual(await draft(), ["12", "3"], "Identity confirmation erased the draft");
            assert.equal(trace.writes.length, 4, "Confirmation submitted the draft automatically");
            const current = await hold(12, 3, 4);
            assert.equal(current.reply.outcome, "submitted");
            // The previous seat's acknowledgement must not finish the new submission.
            previous.release();
            await updates();
            assert.equal(await send.isEnabled(), false);
            assert.match(await ui("feedback").innerText(), /正在提交/);
            const timedOut = ui("feedback").filter({ hasText: "提交超时" });
            await timedOut.waitFor();
            await ui("send:enabled").waitFor();
            current.release();
            await updates();
            assert.equal(await timedOut.isVisible(), true, "Late acknowledgement changed timeout feedback");
            await capture("timeout");
            assert.deepEqual((await state()).lastSentryCtrlResult, { command_id: 12, result_code: 3 });
            await code.fill("");
        } else {
            await card.filter({ hasText: "未连接" }).waitFor();
            if (await command.isEnabled()) await command.selectOption("7");
            if (await code.isEditable()) await code.fill("0");
            await updates();
            assert.deepEqual((await state()).lastSentryCtrlResult, {});
            await capture("offline");
        }
        assert.equal(await send.isEnabled(), false);
        assert.equal(trace.writes.length, online ? 5 : 0);
        assert.deepEqual(errors, []);
        fs.writeFileSync(path.join(directory, "browser.json"), JSON.stringify({
            mqttConnected: online, invalid: online ? invalid.length : 0, writes: trace.writes,
            identityWait, updates: trace.updates, pageErrors: errors.length
        }, null, 2));
    } catch (error) {
        console.error(errors, trace?.writes);
        await page?.screenshot({ path: path.join(directory, "failure.png") }).catch(() => {});
        throw error;
    } finally {
        try {
            if (trace?.close) {
                await trace.close();
                await page.locator(".connection.active").waitFor({ state: "hidden" });
            }
            if (page) await page.context().close();
        } finally {
            await browser.close();
        }
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
