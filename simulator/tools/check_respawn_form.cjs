// Real Vue form in Edge with deterministic console updates and delayed acknowledgements.
const assert = require("node:assert/strict");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function run() {
    const staticDir = path.resolve(__dirname, "../server/static");
    const browser = await chromium.launch({ channel: "msedge" });
    try {
        const page = await browser.newPage({ locale: "zh-CN" });
        const errors = [];
        page.on("pageerror", error => errors.push(error.message));
        await page.route("http://simulator.test/**", async route => {
            const pathname = new URL(route.request().url()).pathname;
            if (pathname === "/vendor/socket.io.min.js") {
                await route.fulfill({ contentType: "application/javascript", body: `
                    const handlers = {};
                    const replies = [];
                    window.io = () => ({
                        on: (event, fn) => { handlers[event] = fn; },
                        emit: () => {},
                        timeout: () => ({emit: (event, data, ack) => replies.push(ack)})
                    });
                    window.consoleEvent = (name, data) => handlers[name](data);
                    window.answer = (index, result) => replies[index](null, result);
                ` });
            } else {
                await route.fulfill({ path: path.join(staticDir, pathname === "/" ? "index.html" : pathname) });
            }
        });
        await page.goto("http://simulator.test");
        await page.evaluate(() => window.consoleEvent("connect"));
        const state = (id, generation, cost) => page.evaluate(([robot, version, gold]) => {
            window.consoleEvent("update", {
                currentRobotId: robot, injuryFormGeneration: version, robotRespawnPublishing: true,
                robotRespawnStatuses: { [robot]: { gold_cost_for_respawn: gold } }
            });
        }, [id, generation, cost]);
        const reply = (index, result) => page.evaluate(([i, r]) => window.answer(i, r), [index, result]);
        const cost = page.locator("#respawn-gold_cost_for_respawn");
        const save = page.locator("#respawn-save");
        const feedback = page.locator("#respawn-feedback");
        await state(3, 0, 10);
        await cost.fill("20");
        await state(3, 0, 11);
        assert.equal(await cost.inputValue(), "20", "periodic update overwrote draft");
        await save.click();
        assert.ok(await cost.isDisabled(), "input must stay locked until this save is acknowledged");

        // Robot switch, then round change while a second save is in flight.
        await state(103, 1, 30);
        assert.equal(await cost.inputValue(), "30");
        assert.ok(await save.isEnabled(), "previous robot's save still blocks the new form");
        await cost.fill("31");
        await save.click();
        await reply(0, { ok: true });
        assert.ok(await save.isDisabled(), "previous robot's ACK unlocked a newer request");
        await state(103, 2, 0);
        await cost.fill("7");
        await reply(1, { ok: false, error: "上一局已结束" });
        await state(103, 2, 0);
        assert.equal(await cost.inputValue(), "7");
        assert.equal(await feedback.innerText(), "");

        // The new connection can reuse the same robot and generation.
        await save.click();
        await page.evaluate(() => window.consoleEvent("disconnect"));
        assert.ok(await save.isDisabled());
        assert.match(await feedback.innerText(), /断开/);
        await page.evaluate(() => window.consoleEvent("connect"));
        await state(103, 2, 5);
        await cost.fill("8");
        await reply(2, { ok: true });
        await state(103, 2, 5);
        assert.equal(await cost.inputValue(), "8", "old connection's ACK dropped a new draft");
        await save.click();
        await reply(3, { ok: false, error: "测试错误" });
        await state(103, 2, 5);
        assert.equal(await cost.inputValue(), "8");
        assert.match(await feedback.innerText(), /测试错误/);
        await save.click();
        await reply(4, { ok: true });
        await state(103, 2, 8);
        assert.match(await feedback.innerText(), /已保存/);
        const publishing = page.locator("#respawn-publishing");
        await publishing.uncheck();
        await reply(5, { ok: false, error: "开关被拒绝" });
        assert.match(await feedback.innerText(), /开关被拒绝/);
        assert.ok(await publishing.isChecked(), "rejected switch must show the last reported state");
        assert.deepEqual(errors, []);
        console.log("PASS: Edge respawn draft, identity/round switch, disconnection, delayed ACK, rejection and retry.");
    } finally {
        await browser.close();
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
