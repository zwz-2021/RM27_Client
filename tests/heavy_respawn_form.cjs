// AT-064. Use one visible form for both heavy seats, including failed edits.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const fields = ["is_pending_respawn", "total_respawn_progress", "current_respawn_progress",
    "can_free_respawn", "gold_cost_for_respawn", "can_pay_for_respawn"];

module.exports = async function respawn(page, request, capture) {
    const { action, robot, round, step, values = {} } = request;
    const card = page.locator("#robot-respawn-status");
    const save = card.locator("#respawn-save");
    const feedback = card.locator("#respawn-feedback");
    const publishing = card.locator("#respawn-publishing");
    const seat = await page.locator(".robot-selector select").inputValue();
    assert.equal(seat, String(robot));
    await card.locator(".hint").filter({ hasText: `当前机器人 ${seat}。` }).waitFor();
    await page.locator(".scoreboard-meta").getByText(`第 ${round} / 3 局`).waitFor();
    await card.locator("#respawn-save:enabled").waitFor();

    if (action === "static") {
        const status = page.locator(".robot-status-card").filter({ hasText: "RobotStaticStatus" });
        const input = status.locator(".control-line").filter({ hasText: "存活状态" }).locator("input");
        await input.fill(String(request.life));
        await status.getByRole("button", { name: "发送静态状态" }).click();
    } else if (action === "publish") {
        const edit = (await feedback.innerText()).includes("尚未保存");
        if (await publishing.isChecked() !== request.enabled) {
            await publishing.setChecked(request.enabled);
            await feedback.filter({ hasText: request.enabled ? "按 1 Hz 发布" : "周期发布已暂停" }).waitFor();
        }
        assert.equal(await publishing.isChecked(), request.enabled);
        if (edit) assert.match(await feedback.innerText(), /^复活状态尚未保存/);
    } else {
        assert.ok(["save", "invalid", "draft", "publishing-draft", "read"].includes(action));
        const expected = fields.map(name => String(values[name] ?? ""));
        if (action !== "read" && action !== "publishing-draft") {
            for (const [index, name] of fields.entries()) {
                const field = card.locator("#respawn-" + name);
                if (await field.inputValue() === expected[index]) continue;
                if (await field.evaluate(e => e.tagName === "SELECT")) await field.selectOption(expected[index]);
                else await field.fill(expected[index]);
            }
        }
        if (action === "save" || action === "invalid") {
            await save.click();
            const text = action === "save" ? /^已保存/ : /所需金币应为 0 到 4294967295/;
            await feedback.filter({ hasText: text }).waitFor();
        }
        if (action === "draft" || action === "publishing-draft") {
            assert.match(await feedback.innerText(), /^复活状态尚未保存/);
        }
        if (action === "read") assert.equal((await feedback.innerText()).trim(), "");
        const actual = await Promise.all(fields.map(name => card.locator("#respawn-" + name).inputValue()));
        assert.deepEqual(actual, expected);
        assert.equal(path.basename(step), step);
        await card.screenshot({ path: path.join(path.dirname(capture), "web-" + step + ".png") });
        const evidence = { step, seat, round, action, actual, feedback: await feedback.innerText(),
            publishing: await publishing.isChecked() };
        fs.appendFileSync(path.join(path.dirname(capture), "web.jsonl"), JSON.stringify(evidence) + "\n");
    }
};
