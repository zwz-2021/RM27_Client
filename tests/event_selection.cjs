// AT-025/046/060/061/062/064. Inspect the selection before sending any Event.
const assert = require("node:assert/strict");

// Communication §2.2.7. Compare both the selected options and their visible preview.
const events = {
    1: "比赛淘汰通知", 2: "前哨站被摧毁", 4: "能量机关已激活",
    5: "红方前哨阵地", 6: "蓝方前哨阵地", 7: "红方基地阵地", 8: "蓝方基地阵地",
    14: "重装战亡临时激活，进入强制退出缓冲期", 15: "装配结果通知", 16: "42 mm 已安装"
};
const results = ["成功", "拔出", "超时", "离开装配区过久", "重装战亡", "四级难度未满足完成协作时限",
    "主动退出", "完成装配但结算时未检测到有能量单元", "缓冲期到期，装配流程强制结束"];
const red = "红1 重装（1）", blue = "蓝1 重装（101）";

async function inspect(card, id, ...choices) {
    const view = await card.evaluate(root => {
        root.scrollIntoView({ block: "center", behavior: "instant" });
        const preview = root.querySelector("#outpost-event-selection");
        const send = root.querySelector("#outpost-event-send");
        const area = root.getBoundingClientRect();
        const errors = [];
        for (const node of [preview, send]) {
            const box = node.getBoundingClientRect();
            const text = document.createRange();
            text.selectNodeContents(node);
            const clipped = [...text.getClientRects()].some(r => r.left < box.left - 1 || r.right > box.right + 1 ||
                r.top < box.top - 1 || r.bottom > box.bottom + 1);
            if (!box.width || !box.height || box.left < Math.max(area.left, 0) - 1 ||
                box.right > Math.min(area.right, innerWidth) + 1 || clipped ||
                node.scrollWidth > node.clientWidth + 1 || node.scrollHeight > node.clientHeight + 1 ||
                !node.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2))) {
                errors.push(node.id);
            }
        }
        const selects = [...root.querySelectorAll("select")];
        if (selects.some(s => s.getBoundingClientRect().bottom > preview.getBoundingClientRect().top + 1) ||
            preview.getBoundingClientRect().bottom > send.getBoundingClientRect().top + 1 || send.disabled) {
            errors.push("overlap or disabled button");
        }
        return { width: innerWidth, errors, parts: [...preview.children].map(child => child.innerText.trim()),
            options: selects.map(s => s.selectedOptions[0].text.trim()) };
    });
    assert.deepEqual(view.errors, [], JSON.stringify(view));
    assert.deepEqual(view.options, [events[id], ...choices]);
    if (id === 1) {
        const [victim, killer] = choices.map(choice => choice.startsWith("请选择") ? "未选择" : choice);
        assert.deepEqual(view.parts, [events[1], "被淘汰方 " + victim, "淘汰方 " + killer]);
    } else {
        assert.deepEqual(view.parts, [events[id], choices[0] ?? "无需参数"]);
    }
}

module.exports = async function(page, values, capture) {
    const original = page.viewportSize();
    const card = page.locator("#outpost-control-event");
    const event = card.locator("#outpost-event-id");
    const param = card.locator("#outpost-event-param");
    const save = name => card.screenshot({ path: capture.replace(/\.png$/, "-selection-" + name + ".png") });
    try {
        // Logical viewports for 1080p at 100%, 125% and 150%, plus mobile and the original regression.
        for (const [width, height] of [[1920, 1080], [1536, 864], [1280, 720], [360, 800], [1440, 1400]]) {
            await page.setViewportSize({ width, height });
            await event.selectOption("15");
            for (const [code, label] of results.entries()) {
                await param.selectOption(String(code));
                await inspect(card, 15, label);
                if (code === 7 && [360, 1440].includes(width)) await save(width + "-7");
            }
            for (const id of [14, 16]) {
                await event.selectOption(String(id));
                await inspect(card, id);
                if (id === 14 && width === 1280) await save("1280-14");
                await event.selectOption("15");
                assert.equal(await param.inputValue(), "0");
                await inspect(card, 15, results[0]);
            }
        }
        for (const [id, code, label] of [[2, 111, "蓝方前哨站"], [4, 2, "大能量机关"],
            [5, 3, "蓝方临时控制"], [6, 4, "蓝方完全控制"], [7, 2, "蓝方临时控制"], [8, 2, "红方临时控制"]]) {
            await event.selectOption(String(id));
            await param.selectOption(String(code));
            await inspect(card, id, label);
        }
        await event.selectOption("1");
        const victim = card.locator("#elimination-victim"), killer = card.locator("#elimination-killer");
        await inspect(card, 1, "请选择被淘汰方", "请选择淘汰方");
        await victim.selectOption("1");
        await inspect(card, 1, red, "请选择淘汰方");
        await killer.selectOption("101");
        await inspect(card, 1, red, blue);
        await victim.selectOption("101");
        await killer.selectOption("1");
        await inspect(card, 1, blue, red);
    } finally {
        await page.setViewportSize(original);
    }
    await event.selectOption("15");
    await param.press("End");
    await inspect(card, 15, results[8]);
    const online = page.locator(".connection.active");
    await page.context().setOffline(true);
    try {
        await online.waitFor({ state: "hidden", timeout: 8000 });
        assert.ok(await card.locator("#outpost-event-send").isDisabled());
        await param.press("ArrowUp");
        assert.equal(await param.inputValue(), "7");
        assert.equal(await card.locator("#outpost-event-selection span").innerText(), results[7]);
    } finally {
        await page.context().setOffline(false);
    }
    await online.waitFor({ timeout: 15000 });
    await inspect(card, 15, results[7]);
};
