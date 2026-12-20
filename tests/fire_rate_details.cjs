// AT-020/062/063. Run only with an isolated loopback simulator.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { chromium } = require("playwright-core");

async function until(test, message, timeout = 8000) {
    const end = Date.now() + timeout;
    while (!await test()) {
        assert.ok(Date.now() < end, message);
        await delay(25);
    }
}

// Use the existing second console for concurrent corrections. Keep a single
// request outstanding so every reply corresponds to exactly one UI step.
const replies = require("node:readline").createInterface({ input: process.stdin, crlfDelay: Infinity });
async function referee(command, fields = {}) {
    const reply = new Promise(resolve => replies.once("line", resolve));
    process.stdout.write(JSON.stringify({ command, fields }) + "\n");
    return JSON.parse(await reply);
}

async function run() {
    const [url, directory] = process.argv.slice(2);
    assert.equal(new URL(url).hostname, "127.0.0.1");
    const browser = await chromium.launch({ channel: "msedge" });
    const errors = [], commands = [], checks = [];
    let page;
    try {
        page = await browser.newPage({ baseURL: url, locale: "zh-CN", viewport: { width: 1366, height: 900 },
            extraHTTPHeaders: { Connection: "close" } });
        page.setDefaultTimeout(8000);
        page.on("pageerror", error => errors.push(error.message));
        page.on("websocket", ws => ws.on("framesent", ({ payload }) => {
            const matched = typeof payload === "string" && /^42\d*(\[.*\])$/.exec(payload);
            if (!matched) return;
            const [event, body] = JSON.parse(matched[1]);
            if (event === "referee_command" && ["set_basic_robot_values", "set_robot_detail"].includes(body.command)) {
                commands.push(body);
            }
        }));
        const state = () => referee("state");
        await page.goto("/");
        await page.locator(".connection.active").waitFor();
        await referee("set_round_config", { current_round: 1 });
        await referee("reset_all");
        const seat = page.locator(".robot-selector select");
        const reading = page.locator("#robot-last-projectile-fire-rate-value");
        const correct = value => referee("send_robot_dynamic_status", { last_projectile_fire_rate: value });
        for (const robot of [3, 103]) {
            const cell = page.locator("#team-fire-rate-" + robot);
            const card = page.locator(".robot-card").filter({ has: cell });
            const power = card.locator("label").filter({ hasText: "功率" }).locator("input");
            const alert = card.locator(".team-fire-rate-error");
            await seat.selectOption(String(robot));
            await until(async () => (await state()).currentRobotId === robot && await cell.isEnabled(), "seat");
            const initial = await state();
            const index = initial.robotIds.indexOf(robot);
            const expected = fire_rate => ({
                command: "set_basic_robot_values", robot_index: index, fire_rate, expected_round: 1,
                expected_generation: initial.robotDynamicStatusGeneration
            });
            const detail = async () => {
                const { globalUnitStatus: row } = await state();
                return ["level", "heat", "power", "bullets", "fire_rate"].map(k => row["robot_" + k][index]);
            };
            async function check(label, saved, team, draft = String(team)) {
                await until(async () => await reading.innerText() === saved && await cell.inputValue() === draft &&
                    (await detail())[4] === Math.fround(team), label);
                const view = await state();
                const dynamic = view.robotDynamicStatus;
                if (saved === "—") assert.ok(!("last_projectile_fire_rate" in dynamic));
                else assert.equal(dynamic.last_projectile_fire_rate, Math.fround(Number(saved)));
                assert.equal(view.currentRobotId, robot);
                checks.push({ robot, label, saved, team, draft });
            }

            await correct(8.5);
            await check("initial", "8.5", 8.5);
            await power.focus();
            await correct(17.625);
            await check("another editor corrects the focused row", "17.625", 17.625);
            let start = commands.length;
            await power.fill("17");
            await power.blur();
            await until(async () => (await detail())[2] === 17, "power update");
            await check("power alone", "17.625", 17.625);
            await card.getByText("超功率", { exact: true }).click();
            await until(async () => (await detail())[2] === 150, "overpower fixture");
            await card.getByText("超热量", { exact: true }).click();
            // The demo may already have applied its periodic cooling before the HTTP read.
            await until(async () => (await detail())[1] > 0, "overheat fixture");
            assert.equal(commands.at(-1).heat, 300);
            assert.ok(commands.length >= start + 3);
            for (const body of commands.slice(start)) assert.ok(!("fire_rate" in body), JSON.stringify(body));
            await check("other demo buttons", "17.625", 17.625);

            start = commands.length;
            for (const raw of ["1e-999", "1_2", "", "-1", "4e38"]) {
                await cell.fill(raw);
                await cell.press("Tab");
                await alert.waitFor();
                assert.match(await alert.innerText(), /射速/);
                await check("reject without losing text", "17.625", 17.625, raw);
            }
            await cell.fill("13.375");
            await referee("send_robot_dynamic_status", { current_heat: 9.125, current_buffer_energy: 47 });
            const before = await detail();
            assert.equal(before[1], 9.125);
            await check("draft during heat correction", "17.625", 17.625, "13.375");
            await cell.press("Enter");
            await check("single-cell save", "13.375", 13.375);
            await alert.waitFor({ state: "hidden" });
            assert.deepEqual(commands.slice(start), [expected("13.375")]);
            assert.deepEqual((await detail()).slice(0, 4), before.slice(0, 4));
            assert.equal((await state()).robotDynamicStatus.current_buffer_energy, 47);

            await correct(null);
            await check("omit tag, retain demo", "—", 13.375);
            await cell.fill("0.1");
            await cell.press("Tab");
            await check("update demo without restoring tag", "—", .1);
            await card.getByText("超射速", { exact: true }).click();
            await check("overfire button changes only team rate", "—", 40);
            assert.deepEqual(commands.slice(start), [expected("13.375"), expected("0.1"), expected("40")]);
            assert.deepEqual((await detail()).slice(0, 4), before.slice(0, 4));

            start = commands.length;
            await cell.fill("88");
            await referee("set_current_robot", { robot_id: robot === 3 ? 103 : 3 });
            await until(async () => await seat.inputValue() !== String(robot) && await cell.inputValue() === "40",
                "change of seat must discard the draft");
            await cell.blur();
            await card.screenshot({ path: path.join(directory, "details-" + robot + ".png") });
            assert.equal(commands.length, start);
            assert.equal((await detail())[4], 40);
            checks.push({ robot, label: "stale blur suppressed" });
        }

        // Press in the old context, release after a same-seat, same-round reset.
        const count = commands.length;
        const button = page.locator(".robot-card").filter({ has: page.locator("#team-fire-rate-3") })
            .getByText("超射速", { exact: true });
        await correct(8.5);
        await until(async () => await reading.innerText() === "8.5", "before reset");
        await button.hover();
        await page.mouse.down();
        await referee("reset_all");
        await until(async () => await reading.innerText() === "0", "reset while holding button");
        await page.mouse.up();
        await correct(7.5);
        await until(async () => await reading.innerText() === "7.5", "updated after mouseup");
        assert.equal(commands.length, count);
        assert.equal((await state()).robotDynamicStatus.last_projectile_fire_rate, 7.5);
        checks.push({ robot: 3, label: "held overfire cannot cross reset" });
        await referee("close_page");
        await page.locator(".connection.active").waitFor({ state: "hidden" });
        assert.deepEqual(errors, []);
        fs.writeFileSync(path.join(directory, "details.json"), JSON.stringify({
            passed: true, checks, commands
        }, null, 2));
        console.error("PASS detail controls", checks.length, "checks", commands.length, "commands");
    } finally {
        replies.close();
        try {
            if (page && !page.isClosed()) await page.context().close();
        } finally {
            await browser.close();
        }
    }
}

run().catch(error => { replies.close(); console.error(error); process.exitCode = 1; });
