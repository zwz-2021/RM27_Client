// Optional browser portion of AT-022. Only contacts the test's loopback simulator.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

async function run() {
    const [url, capture, fields, mode] = process.argv.slice(2);
    const browser = await chromium.launch({ channel: "msedge" });
    try {
        const page = await browser.newPage({ locale: "zh-CN" });
        const errors = [];
        page.on("pageerror", error => errors.push(error.message));
        await page.goto(url);
        await page.locator(".connection.active").waitFor();
        await page.locator(".robot-selector select").selectOption("3");
        await page.locator("#robot-injury-stat .hint").filter({ hasText: "当前机器人 3。" }).waitFor();
        for (const [name, value] of Object.entries(JSON.parse(fields))) {
            await page.locator("#injury-" + name).fill(String(value));
        }
        await page.locator("#injury-save").click();
        await page.locator("#injury-feedback").filter({ hasText: "已保存" }).waitFor();
        if (mode === "full") {
            await page.locator("#robot-injury-stat").screenshot({ path: capture });
        } else {
            await page.locator("#injury-total_damage").fill("4294967296");
            await page.locator("#injury-save").click();
            await page.locator("#injury-feedback").filter({ hasText: "4294967295" }).waitFor();
        }
        assert.deepEqual(errors, []);
    } finally {
        await browser.close();
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
