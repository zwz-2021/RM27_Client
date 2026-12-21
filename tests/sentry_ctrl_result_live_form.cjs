// AT-008/011/014/035/050/062/063. Drive the normal demo while both commanders are listening.
const assert = require("node:assert/strict");
const path = require("node:path");

const names = {
    1: "补血点补弹", 3: "远程补弹", 4: "远程回血", 5: "确认复活", 6: "确认花费金币复活",
    7: "进攻姿态", 8: "防御姿态", 9: "移动姿态", 10: "强化进攻姿态", 11: "强化防御姿态", 12: "强化移动姿态"
};
const ready = "0 表示成功，其他值表示失败。仅供本地演示。";
const submitted = "已提交给本机 MQTT。请在订阅端核对收件。";
const invalid = "请输入 0 到 4294967295 的十进制整数。";

async function checkLast(recent, last) {
    if (!Object.keys(last).length) {
        await recent.filter({ hasText: /^暂无$/ }).waitFor();
        return;
    }
    const { command_id: id, result_code: code } = last;
    assert.ok(names[id]);
    const expected = [id + " · " + names[id], "结果=" + code + (code === 0 ? "（成功）" : "（失败）")];
    for (const line of expected) await recent.getByText(line, { exact: true }).waitFor();
    assert.deepEqual(await recent.locator("span").allTextContents(), expected);
}

module.exports = async function operateSentryResult(page, { action, step, robot, round, command, code, last }, capture) {
    assert.equal(path.basename(step), step);
    assert.ok([6, 106].includes(robot));
    const owner = (robot === 6 ? "红方 6" : "蓝方 106") + " 号 · 第 " + round + " 局";
    const card = page.locator("#sentry-ctrl-demo");
    const get = key => card.locator("#sentry-ctrl-" + key);
    const feedback = get("feedback"), recent = get("last"), send = get("send");
    await page.locator("#sentry-sample").getByText(owner, { exact: true }).waitFor();
    await page.locator("#sentry-link").filter({ hasText: "MQTT 已连接" }).waitFor();
    await get("command:enabled").waitFor();
    // After a seat or round change, MQTT may be connected before the new context is confirmed.
    await feedback.filter({ hasText: /^(0 表示成功|已提交给本机 MQTT|请输入 0 到 4294967295)/ }).waitFor();

    if (action === "send" || action === "invalid") {
        assert.ok(names[command]);
        if (action === "invalid") await checkLast(recent, last);
        await get("command").selectOption(String(command));
        // Clear the previous acknowledgement even for identical consecutive submissions.
        await get("code").fill("");
        await feedback.filter({ hasText: ready }).waitFor();
        await get("code").fill(String(code));
        await get("code").blur();
        if (action === "send") {
            assert.deepEqual(last, { command_id: command, result_code: code });
            await get("send:enabled").waitFor();
            assert.equal(await feedback.innerText(), ready);
            await send.click();
            await feedback.filter({ hasText: submitted }).waitFor();
            await get("send:enabled").waitFor();
        } else {
            assert.equal(typeof code, "string");
            await feedback.filter({ hasText: code ? invalid : ready }).waitFor();
            assert.equal(await get("code").getAttribute("aria-invalid"), code ? "true" : "false");
            assert.equal(await send.isEnabled(), false);
        }
        assert.equal(await get("command").inputValue(), String(command));
        assert.equal(await get("code").inputValue(), String(code));
    } else {
        assert.equal(action, "inspect");
    }

    await checkLast(recent, last);
    assert.equal(await page.locator("#sentry-owner").innerText(), owner);
    assert.equal(await page.locator("#sentry-link").innerText(), "MQTT 已连接");
    await card.evaluate(node => node.scrollIntoView({ block: "center", behavior: "instant" }));
    await card.screenshot({ path: path.join(path.dirname(capture), step + ".png") });
};
