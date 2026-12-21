// AT-049/062/063. Drive the visible editor during the two-commander Qt check.
const assert = require("node:assert/strict");
const path = require("node:path");

const postures = { 1: "进攻", 2: "防御", 3: "移动" };
const switches = ["is_weakened", "is_powered"];
const option = value => value === undefined ? "省略" : value ? "是" : "否";

function savedLines(sample) {
    if (sample === null) return ["未配置，暂停下发"];
    if (!Object.keys(sample).length) return ["已保存空包，三项均省略"];
    const id = sample.posture_id;
    const posture = id === undefined ? "省略" : id + " " + (postures[id] ?? "未知值");
    return ["已保存", "姿态 " + posture, "弱化 " + option(sample.is_weakened),
        "强化 " + option(sample.is_powered)];
}

module.exports = async function operateSentryLive(page, { action, step, robot, round, sample }, capture) {
    assert.equal(path.basename(step), step);
    assert.ok([6, 106].includes(robot));
    const card = page.locator("#sentry-sample");
    const get = key => card.locator("#sentry-" + key);
    const owner = (robot === 6 ? "红方 6" : "蓝方 106") + " 号 · 第 " + round + " 局";
    const raw = key => String(sample?.[key] ?? "");
    await card.getByText(owner, { exact: true }).waitFor();
    await get("link").filter({ hasText: "MQTT 已连接" }).waitFor();
    await get("posture_id:enabled").waitFor();

    if (action === "save") {
        assert.notEqual(sample, null);
        const id = sample.posture_id;
        if (postures[id]) {
            await card.getByRole("button", { name: id + " " + postures[id], exact: true }).click();
        } else {
            await get("posture_id").fill(raw("posture_id"));
        }
        for (const key of switches) await get(key).selectOption({ label: option(sample[key]) });
        assert.equal(await get("save").innerText(), Object.keys(sample).length ? "保存样本" : "保存空包");
        await get("save").click();
    } else if (action === "clear") {
        assert.equal(sample, null);
        await card.getByRole("button", { name: "清除并停发", exact: true }).click();
    } else {
        assert.equal(action, "inspect");
    }

    const expected = savedLines(sample);
    for (const line of expected) await get("saved").getByText(line, { exact: true }).waitFor();
    await get("posture_id:enabled").waitFor();
    assert.deepEqual(await get("saved").locator("span").allTextContents(), expected);
    for (const key of ["posture_id", ...switches]) assert.equal(await get(key).inputValue(), raw(key));
    assert.equal(await get("owner").innerText(), owner);
    assert.equal(await get("link").innerText(), "MQTT 已连接");
    // With no stored sample, the untouched empty form can still publish a zero-byte report.
    assert.equal(await get("save").isEnabled(), sample === null);
    assert.equal(await get("revert").isEnabled(), false);
    assert.equal(await get("clear").isEnabled(), sample !== null);

    const visible = await card.evaluate(el => {
        el.scrollIntoView({ block: "center", behavior: "instant" });
        const box = el.getBoundingClientRect();
        return [box.left + 10, box.right - 10].every(x =>
            [box.top + 10, box.bottom - 10].every(y => el.contains(document.elementFromPoint(x, y))));
    });
    assert.ok(visible, "The sticky header or another panel covers the sentry editor");
    await card.screenshot({ path: path.join(path.dirname(capture), step + ".png") });
};
