// Run against an isolated simulator. Exercise the same control panel an operator uses.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

async function run() {
    const browser = await chromium.launch({ channel: "msedge" });
    try {
        const page = await browser.newPage();
        await page.goto(process.argv[2]);
        await page.locator(".connection.active").waitFor();
        const card = page.locator("#rune-control");
        const select = name => card.getByLabel(name, { exact: true }).check();
        const start = card.getByRole("button", { name: "能量机关激活", exact: true });
        const arms = card.locator("#rune-activated-arms");
        const rings = card.locator("#rune-average-rings");
        const feedback = card.getByRole("status");
        await select("大能量机关");
        await start.click();
        await arms.fill("6");
        await rings.fill("7.5");
        await select("蓝方");
        await start.click();
        await rings.waitFor();
        assert.equal(await rings.inputValue(), "0", "红方草稿进入了蓝方表单");

        await arms.fill("7");
        const finish = card.getByRole("button", { name: "能量机关完成激活", exact: true });
        await rings.fill("10.00000000000000001");
        await finish.click();
        await feedback.filter({ hasText: "平均环数须为 1 到 10" }).waitFor();
        await rings.focus();
        await rings.blur();
        await feedback.filter({ hasText: "平均环数须为 0 到 10" }).waitFor();
        assert.equal(await rings.inputValue(), "10.00000000000000001", "草稿拒绝后应保留填写的原值");
        await rings.fill("1.0000000000000001");
        await rings.blur();
        await page.waitForFunction(async () => {
            const state = await (await fetch("/api/state")).json();
            return state.refereeInfoByTeam.blue.average_rings_text === "1.0000000000000001";
        });
        await select("红方");
        await select("蓝方");
        assert.equal(await rings.inputValue(), "1.0000000000000001", "再次打开时环数精度丢失");
        await rings.fill("8.250");
        await finish.click();
        await feedback.filter({ hasText: "已完成激活并提交事件 3、4" }).waitFor();
        await select("红方");
        assert.equal(await feedback.count(), 0, "蓝方的完成回执出现在红方表单");

        await rings.fill("9.875");
        const roundPanel = page.locator(".score-control-card").filter({ hasText: "应用局次" });
        await roundPanel.locator("input").first().fill("2");
        await roundPanel.getByRole("button", { name: "应用局次" }).click();
        await card.locator(".rune-status-badge").filter({ hasText: "未激活" }).waitFor();
        await start.click();
        await rings.waitFor();
        assert.equal(await rings.inputValue(), "0", "上一局草稿进入了新局");
        assert.equal(await arms.inputValue(), "0");
        console.log("通过：直接点击完成、阵营切换、局次切换");
    } finally {
        await browser.close();
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
