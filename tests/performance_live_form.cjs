// AT-029/062/063. Exercise the visible simulator controls alongside both Qt clients.
const assert = require("node:assert/strict");
const path = require("node:path");

const fields = [
    ["shooter", "发射机构", { 1: "冷却优先", 2: "爆发优先" }],
    ["chassis", "底盘性能", { 1: "血量优先", 2: "功率优先" }],
    ["sentry_control", "哨兵控制", { 0: "自动", 1: "半自动" }]
];

function savedLines(sample) {
    if (sample === null) return ["未配置，暂停下发"];
    if (!Object.keys(sample).length) return ["已保存空包，三项均省略"];
    return ["已保存", ...fields.map(([key, label, meanings]) => {
        const value = sample[key];
        if (value === undefined) return label + " 省略";
        return label + " " + value + " " + (meanings[value] ?? "未知值");
    })];
}

async function editStatic(page, { shooter, chassis }) {
    const card = page.locator(".robot-status-card").filter({
        has: page.getByRole("heading", { name: "RobotStaticStatus", exact: true })
    });
    const input = label => card.locator(".control-line").filter({
        has: page.locator("label", { hasText: label })
    }).locator("input");
    const gun = input(/^发射(性能|机构)$/);
    const base = input(/^底盘(性能)?$/);
    await gun.fill(String(shooter));
    await base.fill(String(chassis));
    await card.getByRole("button", { name: "发送静态状态", exact: true }).click();
    await card.locator("#robot-static-feedback").filter({ hasText: "已保存，按 1 Hz 发布" }).waitFor();
    assert.equal(await gun.inputValue(), String(shooter));
    assert.equal(await base.inputValue(), String(chassis));
}

module.exports = async function operatePerformanceLive(page, values, capture) {
    const { action, step, robot, round, sample } = values;
    assert.equal(path.basename(step), step);
    const card = page.locator("#performance-sample");
    const get = key => card.locator("#performance-" + key);
    const owner = (robot < 100 ? "红方 " : "蓝方 ") + robot + " 号 · 第 " + round + " 局";
    const raw = key => String(sample?.[key] ?? "");
    await card.getByText(owner, { exact: true }).waitFor();
    await get("link").filter({ hasText: "MQTT 已连接" }).waitFor();

    if (action === "save") {
        assert.notEqual(sample, null);
        for (const [key] of fields) await get(key).fill(raw(key));
        assert.equal(await get("save").innerText(), Object.keys(sample).length ? "保存样本" : "保存空包");
        await get("save").click();
    } else if (action === "clear") {
        await get("clear").click();
    } else if (action === "reset") {
        await page.getByRole("button", { name: "重置所有", exact: true }).click();
    } else if (action === "static") {
        await editStatic(page, values);
    } else {
        assert.equal(action, "inspect");
    }

    const expected = savedLines(sample);
    for (const line of expected) await get("saved").getByText(line, { exact: true }).waitFor();
    assert.deepEqual(await get("saved").locator("span").allTextContents(), expected);
    await get("shooter:enabled").waitFor();
    for (const [key] of fields) assert.equal(await get(key).inputValue(), raw(key));
    assert.equal(await get("owner").innerText(), owner);
    assert.equal(await get("link").innerText(), "MQTT 已连接");
    assert.equal(await get("revert").isEnabled(), false);
    assert.equal(await get("clear").isEnabled(), sample !== null);
    const visible = await card.evaluate(el => {
        el.scrollIntoView({ block: "center", behavior: "instant" });
        const box = el.getBoundingClientRect();
        return [box.left + 10, box.right - 10].every(x =>
            [box.top + 10, box.bottom - 10].every(y => el.contains(document.elementFromPoint(x, y))));
    });
    assert.ok(visible, "The sticky header or another panel covers the performance editor");
    await card.screenshot({ path: path.join(path.dirname(capture), step + ".png") });
};
