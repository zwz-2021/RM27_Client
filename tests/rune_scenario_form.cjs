// AT-048/062. Run only against a fresh, disposable loopback simulator.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { chromium } = require("playwright-core");

// Use a separate referee connection to control the clock, never the UI's socket.
async function referee(page, command, fields = {}) {
    const reply = await page.evaluate(async data => {
        const socket = window.io({ forceNew: true, reconnection: false, transports: ["websocket"] });
        try {
            return await new Promise((resolve, reject) => {
                socket.on("connect_error", reject);
                socket.timeout(5000).emit("referee_command", data,
                    (err, ack) => err ? reject(err) : resolve(ack));
            });
        } finally {
            socket.disconnect();
        }
    }, { command, ...fields });
    assert.equal(reply?.ok, true, JSON.stringify({ command, fields, reply }));
}

// Delay only start requests on the console's Socket.IO connection. The real
// server handles them and returns the acknowledgements, including rejections.
async function delayStarts(page) {
    const held = new Map();
    const replies = new Map();
    let upgraded = false;
    await page.routeWebSocket(/\/socket\.io\//, client => {
        const server = client.connectToServer();
        client.onMessage(frame => {
            if (frame === "5") upgraded = true;
            const command = typeof frame === "string" && /^42(\d+)(\["referee_command",.*\])$/.exec(frame);
            if (command) {
                const [, data] = JSON.parse(command[2]);
                if (data.command === "rune_scenario" && data.action === "start") {
                    held.set(data.team, { id: command[1], send: () => server.send(frame) });
                    return;
                }
            }
            server.send(frame);
        });
        server.onMessage(frame => {
            const reply = typeof frame === "string" && /^43(\d+)(\[.*\])$/.exec(frame);
            if (reply && Array.from(held.values()).some(item => item.id === reply[1])) {
                replies.set(reply[1], JSON.parse(reply[2])[0]);
            }
            client.send(frame);
        });
    });
    async function until(test) {
        const deadline = Date.now() + 3000;
        while (!test()) {
            assert.ok(Date.now() < deadline, "Missing Socket.IO frame: " + test);
            await delay(10);
        }
    }
    await page.reload();
    await until(() => upgraded);
    return {
        wait: team => until(() => held.has(team)),
        async release(team, expected) {
            const item = held.get(team);
            item.send();
            await until(() => replies.has(item.id));
            assert.equal(replies.get(item.id).ok, expected);
            held.delete(team);
            await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
        }
    };
}

async function run() {
    const [url, directory] = process.argv.slice(2);
    assert.ok(["127.0.0.1", "localhost", "[::1]"].includes(new URL(url).hostname));
    fs.mkdirSync(directory, { recursive: true });
    const browser = await chromium.launch({ channel: "msedge" });
    const errors = [];
    let page;
    let step = "open";
    try {
        page = await browser.newPage({ locale: "zh-CN", baseURL: url, viewport: { width: 1280, height: 900 } });
        page.setDefaultTimeout(10000);
        page.on("pageerror", error => errors.push(error.message));
        // A damaged saved selection must not silently become an infantry seat.
        await page.addInitScript(() => {
            if (!localStorage.getItem("currentRobotId")) localStorage.setItem("currentRobotId", "103.9");
        });
        await page.goto(url);
        const online = page.locator(".connection.active");
        await online.waitFor();
        const card = page.locator("#rune-control");
        const get = key => card.locator("#rune-scenario-" + key);
        const manual = card.getByRole("button", { name: "能量机关激活", exact: true });
        const seek = second => referee(page, "set_base_game_status", { stage_elapsed_sec: second, is_paused: true });
        const applyClock = page.getByRole("button", { name: "应用比赛基础数据", exact: true });
        async function setClock(second) {
            const form = page.locator(".score-control-card").filter({ has: applyClock });
            await form.locator('input[type=number]').last().fill(String(second));
            await form.getByLabel("暂停倒计时，固定测试值").check();
            await applyClock.click();
            assert.equal(await form.locator("select").inputValue(), "4");
        }
        async function state() {
            const response = await page.request.get("/api/state", { headers: { Connection: "close" } });
            assert.ok(response.ok());
            return response.json();
        }
        async function check(second, type, red, blue) {
            step = JSON.stringify({ second, type, red, blue });
            await card.locator("#rune-scenario").waitFor();
            await get("phase").filter({ hasText: type === 1 ? "小能量机关" : type === 2 ? "大能量机关" : "未知" }).waitFor();
            const clock = card.locator(".rune-scenario-clock").filter({ hasText: "已暂停" });
            await clock.waitFor();
            if (type) await clock.filter({ hasText: "已过 " + second + " 秒" }).waitFor();
            else assert.doesNotMatch(await clock.innerText(), /已过/);
            assert.equal(await manual.isVisible(), false);
            assert.equal(await card.locator(".rune-inputs input:visible").count(), 0);
            for (const [team, [status, count]] of Object.entries({ red, blue })) {
                const label = status === 1 ? "未激活" : status === 2 ? "正在激活" : "未知";
                await get(team + "-status").filter({ hasText: label }).waitFor();
                const number = count == null ? /未知/ : new RegExp("\\b" + count + "\\b");
                await get(team + "-remaining").filter({ hasText: number }).waitFor();
                assert.equal((await card.locator("." + team + " .rune-remaining").innerText()).includes("已耗尽"), count === 0);
                await get(team + (status === 1 && count > 0 ? ":enabled" : ":disabled")).waitFor();
            }
            const { gameStatus, runeScenario, refereeInfoByTeam } = await state();
            assert.deepEqual([gameStatus.current_stage, gameStatus.stage_elapsed_sec, gameStatus.is_paused],
                [4, second, true]);
            assert.equal(runeScenario.active, true);
            assert.equal(runeScenario.rune_type, type);
            for (const [team, expected] of Object.entries({ red, blue })) {
                assert.deepEqual([refereeInfoByTeam[team].rune_status, runeScenario.remaining[team]], expected, team);
            }
        }
        async function capture(name) {
            await card.screenshot({ path: path.join(directory, name + ".png") });
        }

        step = "manual sample";
        await card.getByLabel("大能量机关", { exact: true }).check();
        await manual.click();
        await card.locator(".rune-status-badge").filter({ hasText: "正在激活" }).waitFor();
        assert.equal((await state()).currentRobotId, 1);
        const arms = card.locator("#rune-activated-arms");
        const rings = card.locator("#rune-average-rings");
        await arms.fill("4");
        await rings.fill("11");
        await get("begin").click();
        await card.getByRole("status").filter({ hasText: "平均环数须为 0 到 10" }).waitFor();
        assert.equal((await state()).runeScenario.active, false);
        assert.equal(await rings.inputValue(), "11");
        await capture("invalid-draft");
        await rings.fill("7.25");
        await capture("manual");
        await get("begin").click();
        await get("red:enabled").waitFor();
        await setClock(90);
        await check(90, 1, [1, 2], [1, 2]);
        await get("red").click();
        await check(90, 1, [2, 1], [1, 2]);
        await setClock(109);
        await check(109, 1, [2, 1], [1, 2]);
        await get("blue").click();
        await check(109, 1, [2, 1], [2, 1]);
        await setClock(110);
        await check(110, 1, [1, 1], [2, 1]);
        await get("red").click();
        await check(110, 1, [2, 0], [2, 1]);
        await seek(130);
        await check(130, 1, [1, 0], [1, 1]);
        await capture("exhausted");

        step = "offline";
        await page.context().setOffline(true);
        try {
            await online.waitFor({ state: "hidden" });
            assert.equal(await applyClock.isEnabled(), false);
            assert.equal(await card.locator("button:enabled:visible").count(), 0);
            await capture("offline");
        } finally {
            await page.context().setOffline(false);
        }
        await online.waitFor({ timeout: 15000 });
        await check(130, 1, [1, 0], [1, 1]);

        // A small attempt ending exactly at 180 is unresolved. Only blue is blocked.
        await seek(160);
        await get("blue").click();
        await check(160, 1, [1, 0], [2, 0]);
        await setClock(180);
        await check(180, 2, [1, 1], [null, 1]);
        for (const [width, height] of [[1280, 900], [390, 844], [1600, 1000]]) {
            step = "layout " + width;
            await page.setViewportSize({ width, height });
            await capture("boundary-" + width);
            const clipped = await card.evaluate(panel => {
                const area = panel.getBoundingClientRect();
                return [panel, ...panel.querySelectorAll("[id^=rune-scenario]")].filter(node => {
                    const r = node.getBoundingClientRect();
                    return r.width && (r.left < Math.max(area.left, 0) - 1 ||
                        r.right > Math.min(area.right, innerWidth) + 1 ||
                        node.scrollWidth > node.clientWidth + 1);
                }).map(node => node.id);
            });
            assert.deepEqual(clipped, [], step);
        }
        await seek(255);
        await get("red").click();
        await check(255, 2, [2, 1], [null, 2]);
        await seek(275);
        await check(275, 2, [1, 1], [null, 2]);
        await seek(330);
        await check(330, 2, [1, 2], [null, 3]);
        await seek(329);
        await check(329, null, [null, null], [null, null]);
        await capture("rewind");

        step = "restore manual sample";
        await get("end").click();
        await manual.waitFor();
        await card.locator(".rune-status-badge").filter({ hasText: "正在激活" }).waitFor();
        assert.equal((await state()).runeScenario.active, false);
        assert.equal(await arms.inputValue(), "4");
        assert.equal(await rings.inputValue(), "7.25");
        await card.getByText("大能量机关阶段", { exact: true }).waitFor();
        await referee(page, "reset_all");
        await get("begin:enabled").click();
        await get("blue:enabled").waitFor();
        await seek(180);
        await check(180, 2, [1, 1], [1, 1]);
        await get("blue").click();
        await check(180, 2, [1, 1], [2, 0]);
        await seek(199);
        await check(199, 2, [1, 1], [2, 0]);
        await seek(200);
        await check(200, 2, [1, 1], [1, 0]);
        step = "round change";
        await referee(page, "set_round_config", { total_rounds: 3, current_round: 2 });
        await manual.waitFor();
        await card.locator(".rune-status-badge").filter({ hasText: "未激活" }).waitFor();
        const final = await state();
        assert.equal(final.gameStatus.current_round, 2);
        assert.equal(final.runeScenario.active, false);
        assert.deepEqual(final.runeScenario.remaining, { red: null, blue: null });
        await referee(page, "reset_all");
        await get("begin:enabled").click();
        await get("blue:enabled").waitFor();
        await seek(160);
        await check(160, 1, [1, 2], [1, 2]);
        await get("red").click();
        await check(160, 1, [2, 1], [1, 2]);
        await get("blue").click();
        await check(160, 1, [2, 1], [2, 1]);
        await seek(180);
        await check(180, 2, [null, 1], [null, 1]);
        await capture("both-unknown");
        step = "delayed replies";
        await referee(page, "reset_all");
        const delayed = await delayStarts(page);
        await get("begin:enabled").click();
        await get("red:enabled").click();
        await delayed.wait("red");
        await referee(page, "reset_all");
        await get("begin:enabled").click();
        await get("blue:enabled").waitFor();
        await seek(90);
        await check(90, 1, [1, 2], [1, 2]);
        await get("blue").click();
        await delayed.wait("blue");
        await delayed.release("red", false);
        assert.equal(await get("error").isVisible(), false);
        assert.equal(await get("end").isEnabled(), false);
        await delayed.release("blue", true);
        await check(90, 1, [1, 2], [2, 1]);
        assert.equal(await get("error").isVisible(), false);
        step = "start timeout";
        await get("red").click();
        await delayed.wait("red");
        await get("error").filter({ hasText: "未收到回执" }).waitFor();
        await capture("start-timeout");
        await check(90, 1, [1, 2], [2, 1]);
        await get("end").click();
        await manual.waitFor();
        await delayed.release("red", false);
        assert.equal(await get("error").isVisible(), false);
        assert.equal((await state()).runeScenario.active, false);
        assert.deepEqual(errors, []);
        console.log("PASS: rune scenario, draft, both teams, clocks, reconnect, boundary, rewind, round reset, late replies and timeout.");
    } catch (error) {
        if (page && !page.isClosed()) {
            const text = await page.locator("#rune-control").allInnerTexts();
            console.error(JSON.stringify({ step, errors, text }));
            await page.screenshot({ path: path.join(directory, "failure.png") }).catch(() => {});
        }
        throw error;
    } finally {
        try {
            if (page && !page.isClosed()) {
                // Let Edge close the live Socket.IO connection before shutdown.
                await page.goto("about:blank");
                await page.context().close();
            }
        } finally {
            await browser.close();
        }
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
