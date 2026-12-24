// AT-018/046/047/061–065. Operate the real heavy-seat editor in the shared browser session.
const assert = require("node:assert/strict");
const path = require("node:path");
const { captureCard } = require("./seat_sample_form.cjs");

// Communication §2.2.22, in wire order. P-004 gives seconds for both durations.
const fields = [
    ["maximum_difficulty_level", "最高可选难度"],
    ["basic_state", "核心位置", { 1: "初始位置", 2: "运动中", 3: "已到达对应位姿" }],
    ["putin_state", "能量单元放入", { 0: "未放入", 1: "已放入" }],
    ["move_state", "能量单元平移", { 0: "未平移", 1: "已平移" }],
    ["rotate_state", "能量单元旋转", { 0: "未旋转", 1: "已旋转" }],
    ["enemy_core_status", "对方核心状态", { 0: "当前未在装配", 1: "正在装配非四级", 2: "正在装配四级" }],
    ["remain_time_all", "装配总剩余"],
    ["remain_time_step", "步骤间隔剩余"]
];

function hint(key, value, names) {
    if (value === undefined) return "省略";
    if (names) return names[value] ?? "未知值";
    if (key === "maximum_difficulty_level") return value + (value >= 1 && value <= 4 ? " 级" : " 未知值");
    return value + " 秒";
}

function savedLines(sample) {
    if (sample === null) return ["未配置，暂停下发"];
    if (!Object.keys(sample).length) return ["已保存空包，八项均省略"];
    return ["已保存", ...fields.map(([key, label, names]) => {
        const value = sample[key];
        const raw = names && value !== undefined ? value + " " : "";
        return label + " " + raw + hint(key, value, names);
    })];
}

async function editLogistics(page, { team, level }) {
    assert.ok(["red", "blue"].includes(team));
    assert.ok(Number.isInteger(level) && level >= 0 && level <= 4294967295);
    const card = page.locator(`.score-control-card.${team}-card`);
    const input = card.locator(".control-line").filter({
        has: page.getByText("科技等级", { exact: true })
    }).getByRole("spinbutton");
    const submit = card.getByRole("button", { name: "同步协议字段", exact: true });
    await input.fill(String(level));
    assert.equal(await input.inputValue(), String(level));
    await submit.click();
    const feedback = card.locator(`#logistics-${team}-feedback`);
    if (await feedback.count()) {
        await feedback.filter({ hasText: /^已保存，按 1 Hz 周期发布$/ }).waitFor();
        assert.ok(await submit.isDisabled());
    }
    // The original form edits the displayed value directly. Wait for a new
    // server snapshot to reach the form before reading the input back.
    await page.locator("#app").evaluate((root, { team, level }) => new Promise((resolve, reject) => {
        const unwatch = root.__vue__.$watch("globalLogisticsStatus", status => {
            if (status[team + "_tech_level"] !== level) return;
            clearTimeout(timeout);
            unwatch();
            root.__vue__.$nextTick(resolve);
        });
        const timeout = setTimeout(() => {
            unwatch();
            reject(new Error(`No logistics snapshot for ${team} tech level ${level}`));
        }, 5000);
    }), { team, level });
    assert.equal(await input.inputValue(), String(level));
    return card;
}

module.exports = async function operateCoreLive(page, options, capture) {
    const { action, step, robot, round, sample } = options;
    assert.equal(path.basename(step), step);
    assert.ok([1, 101].includes(robot));
    const card = page.locator("#tech-core-sample");
    const get = key => card.locator("#tech-core-" + key);
    const owner = (robot === 1 ? "红方 1" : "蓝方 101") + " 号 · 第 " + round + " 局";
    const save = get("save"), saved = get("saved"), revert = get("revert");
    const expected = savedLines(sample);
    const screenshot = name => captureCard(card, path.dirname(capture), name, []);
    await card.getByText(owner, { exact: true }).waitFor();
    await get("link").filter({ hasText: "MQTT 已连接" }).waitFor();
    await get("basic_state:enabled").waitFor();

    let editedCard;
    if (action === "clock") {
        const { stage, second, remaining } = options;
        assert.ok([1, 4].includes(stage));
        assert.ok(Number.isInteger(second) && second >= -2147483648 && second <= 2147483647);
        assert.ok(Number.isInteger(remaining) && remaining > 0 && remaining <= 2147483647);
        assert.deepEqual(await saved.locator("span").allTextContents(), expected);
        const clock = page.locator(".score-control-card").filter({ has: page.locator("#baseGameStage") });
        await clock.locator("#baseGameStage").selectOption(String(stage));
        await clock.locator("#baseGameRemaining").fill(String(remaining));
        await clock.locator("#baseGameElapsed").fill(String(second));
        await clock.getByLabel("暂停倒计时，固定测试值").check();
        await clock.getByRole("button", { name: "应用比赛基础数据", exact: true }).click();
        const current = `当前：${stage === 4 ? "比赛中" : "准备阶段"}，剩余 ${remaining} 秒，已过 ${second} 秒，已暂停。`;
        await clock.getByText(current, { exact: true }).waitFor();
        editedCard = clock;
    } else if (action === "logistics") {
        assert.deepEqual(await saved.locator("span").allTextContents(), expected);
        editedCard = await editLogistics(page, options);
    } else if (action === "save") {
        assert.notEqual(sample, null);
        for (const [key, label, names] of fields) {
            const value = sample[key];
            if (names?.[value] !== undefined) {
                await card.getByRole("button", { name: value + " " + names[value], exact: true }).click();
            } else if (value === undefined && await get(key).inputValue()) {
                await card.getByRole("button", { name: "省略" + label, exact: true }).click();
            } else {
                await get(key).fill(String(value ?? ""));
            }
            assert.equal(await get(key).inputValue(), String(value ?? ""));
        }
        assert.equal(await save.innerText(), Object.keys(sample).length ? "保存样本" : "保存空包");
        assert.ok(await save.isEnabled(), "Expected a changed draft or an unconfigured sample");
        await save.click();
    } else if (action === "clear") {
        assert.equal(sample, null);
        await card.getByRole("button", { name: "清除并停发", exact: true }).click();
    } else if (action === "legacy") {
        const legacy = page.locator(".protocol-sync-panel").filter({ hasText: "科技核心旧版演示" });
        await legacy.getByRole("button", { name: "基础状态=运动中", exact: true }).click();
    } else if (action === "reject") {
        assert.equal(Object.keys(sample).length, fields.length);
        assert.deepEqual(await saved.locator("span").allTextContents(), expected);
        const input = get("remain_time_step");
        await input.fill("4294967296");
        await get("feedback").filter({ hasText: /0 到 4294967295 的十进制整数/ }).waitFor();
        assert.equal(await input.getAttribute("aria-invalid"), "true");
        assert.equal(await save.isEnabled(), false);
        // Attempt a real pointer click without waiting for the disabled button to become enabled.
        await save.click({ force: true });
        assert.equal(await input.inputValue(), "4294967296");
        assert.deepEqual(await saved.locator("span").allTextContents(), expected);
        await screenshot(step + "-invalid");
        await revert.click();
    } else {
        assert.equal(action, "inspect");
    }

    for (const line of expected) await saved.getByText(line, { exact: true }).waitFor();
    await get("basic_state:enabled").waitFor();
    assert.deepEqual(await saved.locator("span").allTextContents(), expected);
    for (const [key, label, names] of fields) {
        const value = sample?.[key];
        const group = card.getByRole("group", { name: label, exact: true });
        assert.equal(await get(key).inputValue(), String(value ?? ""));
        assert.equal(await group.locator("span").first().innerText(), hint(key, value, names));
        assert.deepEqual(await group.locator('button[aria-pressed="true"]').allTextContents(),
            names?.[value] === undefined ? [] : [value + " " + names[value]]);
    }
    assert.match(await get("maximum_difficulty_level-note").innerText(), /可选上限.*实际选择/);
    assert.match(await get("enemy_core_status-note").innerText(), /仅己方四级装配可用时有效/);
    assert.match(await get("remain_time_all-note").innerText(), /秒.*仅己方正在进行四级装配时有效/);
    assert.match(await get("remain_time_step-note").innerText(), /秒.*正在进行四级装配或.*战亡临时激活缓冲期时有效/);
    assert.equal(await get("owner").innerText(), owner);
    assert.equal(await get("link").innerText(), "MQTT 已连接");
    assert.equal(await save.isEnabled(), sample === null);
    assert.equal(await revert.isEnabled(), false);
    assert.equal(await get("clear").isEnabled(), sample !== null);
    assert.equal(await card.locator('input[aria-invalid="true"]').count(), 0);
    if (editedCard) {
        await editedCard.screenshot({ path: path.join(path.dirname(capture), step + ".png") });
    } else {
        await screenshot(step);
    }
};
