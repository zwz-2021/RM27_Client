// AT-051/062/063. Use the visible sample editor, separate from the manual gate demo.
const assert = require("node:assert/strict");
const path = require("node:path");

const fields = [
    ["target_id", "目标", { 1: "前哨站", 2: "基地固定目标", 3: "基地随机固定目标",
        4: "基地随机移动目标", 5: "基地末端移动目标" }],
    ["open", "闸门", { 0: "关闭", 1: "开启中", 2: "已开启" }]
];

function savedLines(sample) {
    if (sample === null) return ["未配置，暂停下发"];
    if (!Object.keys(sample).length) return ["已保存空包，两项均省略"];
    return ["已保存", ...fields.map(([key, label, names]) => {
        const code = sample[key];
        return label + " " + (code === undefined ? "省略" : code + " " + (names[code] ?? "未知值"));
    })];
}

module.exports = async function operateDartLive(page, { action, step, robot, round, sample, second }, capture) {
    assert.equal(path.basename(step), step);
    assert.ok([6, 106].includes(robot));
    if (action === "clock") {
        const clock = page.locator(".score-control-card").filter({ has: page.locator("#baseGameStage") });
        await clock.locator("#baseGameStage").selectOption("4");
        await clock.locator("#baseGameElapsed").fill(String(second));
        await clock.getByLabel("暂停倒计时，固定测试值").check();
        await clock.getByRole("button", { name: "应用比赛基础数据", exact: true }).click();
        await clock.locator(".base-game-current").filter({ hasText: "已过 " + second + " 秒，已暂停" }).waitFor();
        await clock.screenshot({ path: path.join(path.dirname(capture), step + ".png") });
        return;
    }
    const card = page.locator("#dart-sample");
    const get = key => card.locator("#dart-" + key);
    const owner = (robot === 6 ? "红方 6" : "蓝方 106") + " 号 · 第 " + round + " 局";
    const raw = key => String(sample?.[key] ?? "");
    await card.getByText(owner, { exact: true }).waitFor();
    await get("link").filter({ hasText: "MQTT 已连接" }).waitFor();
    await get("target_id:enabled").waitFor();

    if (action === "save") {
        assert.notEqual(sample, null);
        for (const [key, label, names] of fields) {
            const code = sample[key];
            if (names[code] !== undefined) {
                await card.getByRole("button", { name: code + " " + names[code], exact: true }).click();
            } else if (code === undefined && await get(key).inputValue()) {
                await card.getByRole("button", { name: "省略" + label, exact: true }).click();
            } else {
                await get(key).fill(raw(key));
            }
            assert.equal(await get(key).inputValue(), raw(key));
        }
        assert.equal(await get("save").innerText(), Object.keys(sample).length ? "保存样本" : "保存空包");
        assert.ok(await get("save").isEnabled(), "Expected a different draft or an unconfigured sample");
        await get("save").click();
    } else if (action === "clear") {
        assert.equal(sample, null);
        await card.getByRole("button", { name: "清除并停发", exact: true }).click();
    } else {
        assert.equal(action, "inspect");
    }

    const expected = savedLines(sample);
    for (const line of expected) await get("saved").getByText(line, { exact: true }).waitFor();
    await get("target_id:enabled").waitFor();
    assert.deepEqual(await get("saved").locator("span").allTextContents(), expected);
    for (const [key, label, names] of fields) {
        const code = sample?.[key];
        const group = card.getByRole("group", { name: label, exact: true });
        assert.equal(await get(key).inputValue(), raw(key));
        assert.equal(await group.locator("span").innerText(), code === undefined ? "省略" : names[code] ?? "未知值");
        assert.deepEqual(await group.locator('button[aria-pressed="true"]').allTextContents(),
            names[code] === undefined ? [] : [code + " " + names[code]]);
    }
    assert.equal(await get("owner").innerText(), owner);
    assert.equal(await get("link").innerText(), "MQTT 已连接");
    assert.equal(await get("save").isEnabled(), sample === null);
    assert.equal(await get("revert").isEnabled(), false);
    assert.equal(await get("clear").isEnabled(), sample !== null);

    const visible = await card.evaluate(el => {
        el.scrollIntoView({ block: "center", behavior: "instant" });
        const box = el.getBoundingClientRect();
        return [box.left + 10, box.right - 10].every(x =>
            [box.top + 10, box.bottom - 10].every(y => el.contains(document.elementFromPoint(x, y))));
    });
    assert.ok(visible, "The sticky header or another panel covers the dart editor");
    await card.screenshot({ path: path.join(path.dirname(capture), step + ".png") });
};
