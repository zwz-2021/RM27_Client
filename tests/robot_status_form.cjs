// Exercise a real simulator form on the temporary loopback server.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

async function operateRune(page, values, capture) {
    const card = page.locator(".rune-panel");
    await card.getByLabel(values.size === 1 ? "小能量机关" : "大能量机关", { exact: true }).check();
    if (values.action !== "repeat") {
        if (["edit", "invalid"].includes(values.action) || values.size === 1) {
            await card.getByRole("button", { name: "能量机关激活", exact: true }).click();
        }
        await card.locator(".rune-status-badge").filter({ hasText: "正在激活" }).waitFor();
        if (values.size === 2) {
            await card.locator("#rune-activated-arms").fill(String(values.arms));
            const rings = card.locator("#rune-average-rings");
            await rings.fill(String(values.rings));
            if (values.action === "edit") await rings.blur();
            else assert.ok(await rings.evaluate(input => input === document.activeElement));
            assert.equal(await rings.inputValue(), String(values.rings));
        }
    }
    if (values.action !== "edit") {
        await card.getByRole("button", { name: "能量机关完成激活", exact: true }).click();
        const feedback = {
            repeat: "机关已处于已激活状态", invalid: "平均环数须为 1 到 10 的数值",
            finish: values.size === 1 ? "已完成激活并提交事件 4" : "已完成激活并提交事件 3、4",
        }[values.action];
        await card.getByRole("status").filter({ hasText: feedback }).waitFor();
    }
    await card.screenshot({ path: capture.replace(/\.png$/, `-rune-${values.size}-${values.action}.png`) });
}

async function run() {
    const [url, form, capture, fields, mode] = process.argv.slice(2);
    const section = { injury: "#robot-injury-stat", respawn: "#robot-respawn-status",
        mechanism: "#global-special-mechanism", "outpost-event": "#outpost-event-id", rune: ".rune-panel" }[form];
    assert.ok(section, "Unknown form " + form);
    const browser = await chromium.launch({ channel: "msedge" });
    let page;
    try {
        page = await browser.newPage({ locale: "zh-CN", viewport: { width: 1440, height: 1400 } });
        const errors = [];
        page.on("pageerror", error => errors.push(error.message));
        await page.goto(url);
        await page.locator(".connection.active").waitFor();
        if (form === "rune") {
            await operateRune(page, JSON.parse(fields), capture);
            assert.deepEqual(errors, []);
            return;
        }
        if (form !== "outpost-event") await page.locator(".robot-selector select").selectOption("3");
        if (form === "injury" || form === "respawn") {
            await page.locator(section + " .hint").filter({ hasText: "当前机器人 3" }).waitFor();
        }
        const values = JSON.parse(fields);
        if (form === "outpost-event" && [4, 7, 8].includes(values.id)) {
            // Switching from an outpost must discard a choice absent from the new event.
            await page.locator("#outpost-event-id").selectOption("6");
            await page.locator("#outpost-event-param").selectOption("4");
        }
        for (const [name, value] of Object.entries(values)) {
            const field = page.locator("#" + form + "-" + name);
            if (await field.evaluate(element => element.tagName === "SELECT")) {
                await field.selectOption(String(value));
                if (form === "outpost-event" && name === "id") {
                    const controls = page.locator("#outpost-event-param");
                    const options = await controls.evaluate(select =>
                        Array.from(select.options, option => [option.value, option.text.trim()]));
                    const eventChoices = { 4: ["小能量机关", "大能量机关"],
                        7: ["红方完全控制", "蓝方临时控制"], 8: ["蓝方完全控制", "红方临时控制"] };
                    const allowed = eventChoices[value] || ["红方临时控制", "红方完全控制", "蓝方临时控制", "蓝方完全控制"];
                    assert.deepEqual(options, allowed.map((label, i) => [String(i + 1), label]));
                    const selected = await controls.inputValue();
                    assert.ok(options.some(([param]) => param === selected), "Selected control is valid after switching");
                }
            } else {
                await field.fill(String(value));
            }
        }
        const save = page.locator("#" + form + (form === "outpost-event" ? "-send" : "-save"));
        const feedback = page.locator("#" + form + "-feedback");
        await save.click();
        if (form === "outpost-event") {
            await feedback.filter({ hasText: new RegExp(`已提交.*事件 ${values.id}，参数 ${values.param}$`) }).waitFor();
            const card = page.locator("#outpost-control-event");
            await card.screenshot({ path: capture.replace(/\.png$/, `-${values.id}-${values.param}.png`) });
            assert.deepEqual(errors, []);
            return;
        }
        await feedback.filter({ hasText: "已保存" }).waitFor();
        if (mode === "full") {
            const card = page.locator(section);
            await card.evaluate(element => element.scrollIntoView({ block: "center", behavior: "instant" }));
            await card.locator("h4").click({ trial: true });
            await card.screenshot({ path: capture });
        } else if (form === "mechanism") {
            await page.locator("#mechanism-ids").fill("3,4");
            await page.locator("#mechanism-times").fill("1");
            await save.click();
            await feedback.filter({ hasText: /长度|数量|个数/ }).waitFor();
        } else {
            const numericField = form === "injury" ? "#injury-total_damage" : "#respawn-gold_cost_for_respawn";
            await page.locator(numericField).fill("4294967296");
            await save.click();
            await feedback.filter({ hasText: "4294967295" }).waitFor();
        }
        assert.deepEqual(errors, []);
    } finally {
        try {
            if (page && !page.isClosed()) {
                // Let Edge close the page's live Socket.IO connection before
                // stopping the browser, including when a form assertion fails.
                await page.goto("about:blank");
                await page.context().close();
            }
        } finally {
            await browser.close();
        }
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
