// AT-048. Use only the visible referee controls while the Qt clients are running.
const assert = require("node:assert/strict");
const path = require("node:path");

async function checkScenario(card, expected) {
    const { second, type, red, blue } = expected;
    const phase = type === 1 ? "小能量机关" : type === 2 ? "大能量机关" : "机关时段未知";
    await card.locator("#rune-scenario-phase").filter({ hasText: phase }).waitFor();
    const clock = card.locator(".rune-scenario-clock").filter({ hasText: "已暂停" });
    await clock.waitFor();
    if (type === null) assert.doesNotMatch(await clock.innerText(), /已过/);
    else await clock.filter({ hasText: "已过 " + second + " 秒" }).waitFor();
    assert.equal(await card.locator(".rune-actions:visible, .rune-inputs:visible").count(), 0);
    for (const [team, [status, remaining]] of Object.entries({ red, blue })) {
        const id = "#rune-scenario-" + team;
        const label = status === null ? "未知状态" : ["", "未激活", "正在激活", "已激活"][status];
        await card.locator(id + "-status").filter({ hasText: label }).waitFor();
        await card.locator(id + "-remaining").filter({
            hasText: remaining === null ? "未知" : new RegExp("^" + remaining + " 次$")
        }).waitFor();
        const count = await card.locator("." + team + " .rune-remaining").innerText();
        assert.equal(count.includes("已耗尽"), remaining === 0);
        assert.equal(await card.locator(id).isEnabled(), status === 1 && remaining > 0);
    }
}

module.exports = async function operateRuneLive(page, values, capture) {
    const { action, step, second, team, expected } = values;
    assert.equal(path.basename(step), step);
    const card = page.locator("#rune-control");
    const manual = card.getByRole("button", { name: "能量机关激活", exact: true });
    const red = card.getByLabel("红方", { exact: true });
    const large = card.getByLabel("大能量机关", { exact: true });
    const arms = card.locator("#rune-activated-arms");
    const rings = card.locator("#rune-average-rings");

    if (action === "manual") {
        await red.check();
        await large.check();
        await manual.click();
        await card.getByRole("status").filter({ hasText: "已开始模拟激活" }).waitFor();
        await arms.fill("4");
        await rings.fill("7.25");
        await rings.blur();
        await card.getByRole("status").filter({ hasText: "机关草稿已保存" }).waitFor();
    } else if (action === "begin") {
        await card.locator("#rune-scenario-begin").click();
        await card.locator("#rune-scenario-red:enabled").waitFor();
    } else if (action === "clock") {
        assert.equal(await page.locator("#baseGameStage").inputValue(), "4");
        await page.locator("#baseGameElapsed").fill(String(second));
        await page.getByLabel("暂停倒计时，固定测试值").check();
        await page.getByRole("button", { name: "应用比赛基础数据", exact: true }).click();
        await card.locator(".rune-scenario-clock").filter({ hasText: "已暂停" }).waitFor();
    } else if (action === "start") {
        assert.ok(["red", "blue"].includes(team));
        await card.locator("#rune-scenario-" + team).click();
        await card.locator("#rune-scenario-" + team + "-status").filter({ hasText: "正在激活" }).waitFor();
    } else if (action === "end") {
        await card.locator("#rune-scenario-end").click();
        await manual.waitFor();
    } else {
        assert.equal(action, "inspect");
        if (!expected) {
            await manual.waitFor();
            await card.locator(".rune-status-badge").filter({ hasText: "未激活" }).waitFor();
            assert.equal(await arms.count(), 0);
            assert.equal(await rings.count(), 0);
        }
    }

    if (action === "manual" || action === "end") {
        await card.locator(".rune-status-badge").filter({ hasText: "正在激活" }).waitFor();
        assert.ok(await red.isChecked() && await large.isChecked());
        assert.equal(await arms.inputValue(), "4");
        assert.equal(await rings.inputValue(), "7.25");
    }
    if (expected) {
        await card.locator("#rune-scenario-end:enabled").waitFor();
        await checkScenario(card, expected);
    }
    assert.equal(await card.locator("#rune-scenario-error").count(), 0);
    await card.screenshot({ path: path.join(path.dirname(capture), step + ".png") });
};
