// Exercise a real simulator form on the temporary loopback server.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

async function setRound(page, current, total) {
    const rounds = page.locator(".score-control-card").filter({ has: page.getByRole("heading", { name: "局次与流程" }) });
    await rounds.getByRole("spinbutton").nth(0).fill(String(current));
    await rounds.getByRole("spinbutton").nth(1).fill(String(total));
    await rounds.getByRole("button", { name: "应用局次" }).click();
    await page.locator(".scoreboard-meta").getByText(`第 ${current} / ${total} 局`).waitFor();
}

async function operateOutpostHp(page, values, capture) {
    const card = page.locator("#outpost-health");
    const healthFeedback = card.locator('[role="status"]:not(#outpost-status-feedback)');
    await card.getByLabel(values.team === "red" ? "红方" : "蓝方", { exact: true }).check();
    await card.getByRole("button", { name: values.hp === 0 ? "摧毁" : "满血", exact: true }).click();
    await healthFeedback.filter({ hasText: values.event ? "已提交事件 2" : "未触发事件" }).waitFor();
    await card.locator(".hp-text").filter({ hasText: new RegExp(`^\\s*${values.hp} / 1000\\s*$`) }).waitFor();
    await card.screenshot({ path: capture.replace(/\.png$/, `-outpost-${values.team}-${values.hp}-${values.event}.png`) });
    if (values.nextRound) {
        await setRound(page, values.nextRound, 3);
        await healthFeedback.filter({ hasText: /^\s*$/ }).waitFor({ state: "attached" });
    }
}

async function operateOutpostStatus(page, values, capture) {
    const card = page.locator("#outpost-health");
    await page.locator(".robot-selector select option:checked").filter({
        hasText: values.robot === 3 ? "红" : "蓝"
    }).waitFor({ state: "attached" });
    assert.equal(await page.locator(".robot-selector select").inputValue(), String(values.robot));
    await card.getByLabel(values.team === "red" ? "红方" : "蓝方", { exact: true }).check();
    if (values.action === "stop") {
        await card.getByRole("button", { name: "前哨站停转", exact: true }).click();
    } else {
        await card.getByRole("spinbutton").fill(String(values.status));
        await card.getByRole("button", { name: "设置前哨站状态", exact: true }).click();
    }
    await card.locator("#outpost-status-feedback").filter({ hasText: values.feedback }).waitFor();
    await card.screenshot({ path: capture.replace(/\.png$/, `-outpost-${values.robot}-${values.step}.png`) });
}

async function operateBaseArmor(page, values, capture) {
    const card = page.locator("#base-armor");
    const feedback = card.locator("#base-armor-feedback");
    if (values.action === "round") {
        await setRound(page, values.nextRound, values.totalRounds);
        await feedback.filter({ hasText: /^\s*$/ }).waitFor({ state: "attached" });
    } else {
        assert.equal(await page.locator(".robot-selector select").inputValue(), String(values.robot));
        await card.getByLabel(values.team === "red" ? "红方" : "蓝方", { exact: true }).check();
        await card.locator("#base-armor-open").click();
        await feedback.filter({ hasText: values.feedback }).waitFor();
    }
    await card.screenshot({ path: capture.replace(/\.png$/, `-base-armor-${values.robot}-${values.step}.png`) });
}

async function operateRune(page, values, capture) {
    const card = page.locator(".rune-panel");
    const screenshot = capture.replace(/\.png$/, `-rune-${values.size}-${values.step || values.action}.png`);
    if (values.action === "round") {
        await setRound(page, values.nextRound, values.totalRounds);
        await card.getByRole("status").waitFor({ state: "hidden" });
        await card.locator(".rune-status-badge").filter({ hasText: /^\s*未激活\s*$/ }).waitFor();
        await card.screenshot({ path: screenshot });
        return;
    }
    if (values.team) {
        await card.getByLabel(values.team === "red" ? "红方" : "蓝方", { exact: true }).check();
    }
    await card.getByLabel(values.size === 1 ? "小能量机关" : "大能量机关", { exact: true }).check();
    if (values.action === "start" || values.action === "reset") {
        const start = values.action === "start";
        await card.getByRole("button", { name: start ? "能量机关激活" : "能量机关重置", exact: true }).click();
        await card.getByRole("status").filter({ hasText: values.feedback }).waitFor();
        await card.locator(".rune-status-badge").filter({ hasText: start ? "正在激活" : "未激活" }).waitFor();
        await card.screenshot({ path: screenshot });
        return;
    }
    if (!["repeat", "idle"].includes(values.action)) {
        if (values.start || ["edit", "invalid"].includes(values.action) || values.size === 1) {
            await card.getByRole("button", { name: "能量机关激活", exact: true }).click();
        }
        await card.locator(".rune-status-badge").filter({ hasText: "正在激活" }).waitFor();
        if (values.size === 2) {
            await card.locator("#rune-activated-arms").fill(String(values.arms));
            const rings = card.locator("#rune-average-rings");
            await rings.fill(String(values.rings));
            if (values.action === "edit" || values.action === "reject-draft") await rings.blur();
            else assert.ok(await rings.evaluate(input => input === document.activeElement));
            assert.equal(await rings.inputValue(), String(values.rings));
        }
    }
    if (values.action === "reject-draft") {
        await card.getByRole("status").filter({ hasText: values.feedback }).waitFor();
        assert.equal(await card.locator("#rune-average-rings").inputValue(), String(values.rings));
    } else if (values.action !== "edit") {
        await card.getByRole("button", { name: "能量机关完成激活", exact: true }).click();
        const feedback = values.feedback || {
            repeat: "机关已处于已激活状态", invalid: "平均环数须为 1 到 10 的数值",
            finish: values.size === 1 ? "已完成激活并提交事件 4" : "已完成激活并提交事件 3、4",
        }[values.action];
        await card.getByRole("status").filter({ hasText: feedback }).waitFor();
        if (values.checkDraft) {
            await card.locator(".rune-status-badge").filter({ hasText: "正在激活" }).waitFor();
            assert.equal(await card.locator("#rune-activated-arms").inputValue(), String(values.arms));
            assert.equal(await card.locator("#rune-average-rings").inputValue(), String(values.rings));
        }
    }
    await card.screenshot({ path: screenshot });
}

async function operateForm(page, form, capture, values, mode) {
    if (form === "rune-live") return require("./rune_live_form.cjs")(page, values, capture);
    if (form === "respawn-live") return require("./heavy_respawn_form.cjs")(page, values, capture);
    if (form === "performance-live") return require("./performance_live_form.cjs")(page, values, capture);
    if (form === "techCore-live") return require("./tech_core_motion_state_live_form.cjs")(page, values, capture);
    if (form === "dart-live") return require("./dart_status_live_form.cjs")(page, values, capture);
    if (form === "sentry-live") return require("./sentry_status_live_form.cjs")(page, values, capture);
    if (form === "sentry-ctrl-live") return require("./sentry_ctrl_result_live_form.cjs")(page, values, capture);
    if (form === "team-cell") {
        const label = await page.locator(".robot-selector select option:checked").innerText();
        const cell = page.getByLabel(label.trim() + values.label, { exact: true });
        if ("draft" in values) {
            await cell.fill(String(values.draft));
            return;
        }
        await page.waitForFunction(([id, value]) => document.getElementById(id).value === value,
            ["robot-" + values.neighbor, String(values.saved)]);
        assert.equal(await cell.inputValue(), String(values.submit));
        await cell.press("Tab");
        await page.waitForFunction(([id, value]) => document.getElementById(id).value === value,
            ["robot-" + values.field, String(values.submit)]);
        return;
    }
    if (form === "current-heat") {
        const input = page.getByLabel("当前热量", { exact: true });
        await input.fill(String(values.heat));
        await page.getByRole("button", { name: "发送动态状态", exact: true }).click();
        await page.locator("#robot-dynamic-feedback").filter({ hasText: "已保存，按 10 Hz 发布" }).waitFor();
        assert.equal(await input.inputValue(), String(values.heat));
        return;
    }
    const dynamicInputs = {
        "last-projectile-fire-rate": ["上一次弹丸射速", "rate"],
        "current-health": ["当前血量", "health", " 点"],
        "current-buffer-energy": ["当前缓冲能量（J）", "joules", " J"],
        "current-experience": ["当前经验值", "experience"],
        "experience-for-upgrade": ["距下级仍需经验", "needed"],
        "total-projectiles-fired": ["累计已发弹量", "total"],
        "remaining-ammo": ["剩余允许发弹量", "remaining"],
        "is-out-of-combat": ["是否处于脱战状态", "flag"],
        "out-of-combat-countdown": ["脱战倒计时（秒）", "seconds", " 秒"],
        "can-remote-heal": ["是否可以远程回血", "flag"],
        "can-remote-ammo": ["是否可以远程补弹", "flag"],
    };
    if (Object.hasOwn(dynamicInputs, form)) {
        const [label, valueKey, unit = ""] = dynamicInputs[form];
        const expected = values[valueKey];
        const energy = form === "current-buffer-energy";
        const boolean = valueKey === "flag";
        const input = page.getByLabel(label, { exact: true });
        const feedback = page.locator("#robot-dynamic-feedback");
        const rawValue = value => String(typeof value === "boolean" ? Number(value) : value ?? "");
        const edit = value => boolean ? input.selectOption(rawValue(value)) : input.fill(rawValue(value));
        if (boolean && values.read) {
            assert.deepEqual(await input.locator("option").allTextContents(), ["未填", "否", "是"]);
        }
        if (values.round) {
            await edit(boolean ? !expected : 333);
            await setRound(page, values.round, 3);
        } else if ("draft" in values) {
            await edit(values.draft);
            return;
        } else if (!values.read) {
            if (boolean && values.invalid) {
                // A normal select only offers valid choices. Exercise rejection before sending.
                await input.evaluate((select, value) => select.add(new Option(value, value)), values.invalid);
            }
            if (!values.submitDraft) await edit(values.invalid ?? values.decimal ?? expected);
            for (const [key, value] of Object.entries(values.neighbors ?? {})) {
                await page.waitForFunction(([id, text]) => document.getElementById(id).value === text,
                    ["robot-" + key.replaceAll("_", "-"), rawValue(value)]);
            }
            if (values.submitDraft) {
                assert.equal(await input.inputValue(), rawValue(expected), "Concurrent edit replaced the draft");
                if (valueKey === "rate") {
                    const saved = await page.locator("#robot-" + form + "-value").innerText();
                    assert.equal(saved, rawValue(values.saved));
                }
                if (boolean) {
                    const saved = await page.locator("#robot-" + form + "-value").innerText();
                    assert.equal(saved, values.saved == null ? "—" : values.saved ? "是" : "否");
                }
            }
            await page.getByRole("button", { name: "发送动态状态", exact: true }).click();
            const error = valueKey === "rate" ? "必须是 float32 范围内的非负数，或留空以省略"
                : boolean ? "选项无效" : "必须是 0～4294967295 的整数";
            const message = values.invalid ? label + error : "已保存，按 10 Hz 发布";
            await feedback.filter({ hasText: message }).waitFor();
        }
        const saved = expected == null ? "—" : boolean ? (expected ? "是" : "否") : expected + unit;
        await page.waitForFunction(([id, raw, saved]) =>
            document.getElementById(id).value === raw && document.getElementById(id + "-value").textContent.trim() === saved,
        ["robot-" + form, values.invalid ?? rawValue(expected), saved]);
        if (boolean && values.invalid) {
            await input.locator(`option[value="${values.invalid}"]`).evaluate(option => option.remove());
        }
        if (form === "current-health") {
            const warning = page.getByText("此血量超出兼容 UDP 范围", { exact: false });
            assert.equal(await warning.isVisible(), expected > 65535);
        }
        if (values.capture) {
            const card = page.locator(".robot-status-card").filter({ has: input });
            const viewport = page.viewportSize();
            if (valueKey === "rate") {
                const height = await card.evaluate(node => node.offsetHeight);
                await page.setViewportSize({ width: viewport.width, height: height + 400 });
            }
            await card.evaluate(element => element.scrollIntoView({ block: "center", behavior: "instant" }));
            if (valueKey === "rate") {
                const box = await card.boundingBox();
                const bar = await page.locator(".app-header").boundingBox();
                assert.ok(box.y >= bar.y + bar.height && box.y + box.height <= page.viewportSize().height);
            }
            await card.screenshot({
                path: capture.replace(/\.png$/, '-' + (energy ? 'current-buffer' : form) + '-' + values.capture + '.png'),
            });
            if (valueKey === "rate") await page.setViewportSize(viewport);
        }
        return;
    }
    if (["max-health", "max-heat", "heat-cooldown-rate", "max-power", "max-buffer-energy", "max-chassis-energy"].includes(form)) {
        const id = `robot-static-${form}`;
        const input = page.locator(`#${id}`);
        if (form === "max-power") {
            assert.equal(await page.locator(`label[for="${id}"]`).innerText(), "最大功率（W）");
        } else if (form === "max-buffer-energy") {
            assert.equal(await page.locator(`label[for="${id}"]`).innerText(), "最大缓冲能量（J）");
        } else if (form === "max-chassis-energy") {
            assert.equal(await page.locator(`label[for="${id}"]`).innerText(), "最大底盘能量");
        }
        const feedback = page.locator("#robot-static-feedback");
        if (values.round) {
            await input.fill("333");
            await setRound(page, values.round, 3);
        } else if ("edit" in values) {
            await input.fill(values.edit);
            await page.getByRole("button", { name: "发送静态状态", exact: true }).click();
            const invalid = form === "heat-cooldown-rate" ? /每秒冷却.*float32/ : /整数|4294967295/;
            await feedback.filter({ hasText: values.invalid ? invalid : "已保存" }).waitFor();
        }
        const expected = values.expected;
        await page.waitForFunction(([id, value]) => document.getElementById(id).textContent.trim() === value,
            [id + "-value", String(expected ?? "—")]);
        await page.waitForFunction(([id, value]) => document.getElementById(id).value === value,
            [id, values.invalid ? values.edit : String(expected ?? "")]);
        if (values.capture) {
            await page.locator(".robot-status-card").filter({ has: input }).screenshot({
                path: capture.replace(/\.png$/, `-${form}-${values.capture}.png`),
            });
        }
        return;
    }
    if (form === "base-armor") {
        await operateBaseArmor(page, values, capture);
        return;
    }
    if (form === "module-installation") {
        const event = page.locator("#outpost-event-id");
        const feedback = page.locator("#outpost-event-feedback");
        if (values.action === "round") {
            await setRound(page, values.nextRound, values.totalRounds);
            await feedback.filter({ hasText: /^\s*$/ }).waitFor({ state: "attached" });
        } else {
            if (values.checkForm) {
                await page.locator("#legacy-event-id").fill("16");
                await page.locator("#legacy-event-send:disabled").waitFor({ state: "attached" });
                // Leave a value in a parameter-bearing event before switching.
                await event.selectOption("15");
                await page.locator("#outpost-event-param").selectOption("8");
            }
            await event.selectOption("16");
            assert.equal(await event.locator("option:checked").innerText(), "42 mm 已安装");
            await page.getByText("模拟裁判通知重装机器人成功安装模块化 42 mm 发射机构。无需参数。",
                                 { exact: true }).waitFor();
            await page.locator("#outpost-event-param").waitFor({ state: "hidden" });
            await page.locator("#outpost-event-send").click();
            await feedback.filter({ hasText: values.feedback }).waitFor();
            if (!values.feedback.startsWith("MQTT")) assert.doesNotMatch(await feedback.innerText(), /参数/);
        }
        const screenshot = capture.replace(/\.png$/, "-module-installation-" + values.step + ".png");
        await page.locator("#outpost-control-event").screenshot({ path: screenshot });
        return;
    }
    if (form === "event-selection") return require("./event_selection.cjs")(page, values, capture);
    if (form === "heavy-buffer") {
        // Switching from an event with parameters must not reuse its old value.
        await page.locator("#outpost-event-id").selectOption("15");
        await page.locator("#outpost-event-param").selectOption("8");
        await page.locator("#outpost-event-id").selectOption("14");
        assert.match(await page.locator("#outpost-event-id option:checked").innerText(), /重装战亡.*缓冲/);
        await page.locator("#outpost-event-param").waitFor({ state: "hidden" });
        assert.equal(await page.getByText("Event 14 对方请求四级装配", { exact: true }).count(), 0);
        await page.locator("#outpost-event-send").click();
        await page.locator("#outpost-event-feedback").filter({
            hasText: `已提交第 ${values.round} 局事件 14`
        }).waitFor();
        await page.locator("#outpost-control-event").screenshot({
            path: capture.replace(/\.png$/, `-buffer-${values.step || values.round}.png`)
        });
        return;
    }
    if (form === "assembly-result") {
        const event = page.locator("#outpost-event-id");
        const previous = await event.inputValue();
        await event.selectOption("15");
        const choices = page.locator("#outpost-event-param");
        if (previous !== "15") {
            const codes = await choices.locator("option").evaluateAll(options => options.map(option => option.value));
            assert.deepEqual(codes, Array.from("012345678"));
            assert.equal(await choices.inputValue(), "0");
        }
        await choices.selectOption(values.param);
        assert.equal((await choices.locator("option:checked").innerText()).trim(), values.label);
        await page.locator("#outpost-event-send").click();
        await page.locator("#outpost-event-feedback").filter({
            hasText: `已提交第 ${values.round} 局事件 15，参数 ${values.param}`
        }).waitFor();
        if (values.step || values.param === "0" || values.param === "2") {
            await page.locator("#outpost-control-event").screenshot({
                path: capture.replace(/\.png$/, `-assembly-${values.step || values.round}-${values.param}.png`)
            });
        }
        return;
    }
    if (form === "elimination") {
        await page.locator("#outpost-event-id").selectOption("1");
        await page.getByLabel("被淘汰方", { exact: true }).selectOption(values.victim);
        await page.getByLabel("淘汰方", { exact: true }).selectOption(values.killer);
        await page.locator("#outpost-event-send").click();
        const message = values.victim && values.killer
            ? `已提交第 ${values.round} 局事件 1，参数 ${values.victim},${values.killer}`
            : "请分别选择被淘汰方和淘汰方";
        await page.locator("#outpost-event-feedback").filter({ hasText: message }).waitFor();
        await page.locator("#outpost-control-event").screenshot({
            path: capture.replace(/\.png$/, `-elimination-${values.round}-${values.victim}-${values.killer}.png`)
        });
        return;
    }
    const section = { injury: "#robot-injury-stat", respawn: "#robot-respawn-status",
        mechanism: "#global-special-mechanism", "outpost-event": "#outpost-event-id",
        "outpost-hp": "#outpost-health", "outpost-status": "#outpost-health", rune: ".rune-panel" }[form];
    assert.ok(section, "Unknown form " + form);
    if (form === "rune" || form === "outpost-hp" || form === "outpost-status") {
        if (form === "rune") await operateRune(page, values, capture);
        else if (form === "outpost-status") await operateOutpostStatus(page, values, capture);
        else await operateOutpostHp(page, values, capture);
        return;
    }
    if (form !== "outpost-event") await page.locator(".robot-selector select").selectOption("3");
    if (form === "injury" || form === "respawn") {
        await page.locator(section + " .hint").filter({ hasText: "当前机器人 3" }).waitFor();
    }
    if (form === "outpost-event" && [2, 4, 7, 8].includes(values.id)) {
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
                const expected = value === 2 ? [["11", "红方前哨站"], ["111", "蓝方前哨站"]] :
                    allowed.map((label, i) => [String(i + 1), label]);
                assert.deepEqual(options, expected);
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
}

async function run() {
    const [url, form, capture, fields, mode] = process.argv.slice(2);
    const persistent = form === "--session";
    const browser = await chromium.launch({ channel: "msedge" });
    let page;
    let action = "connecting";
    let expectedSeat = fields;
    const errors = [];
    const failures = [];
    try {
        page = await browser.newPage({ locale: "zh-CN", viewport: { width: 1440, height: 1400 } });
        page.on("pageerror", error => errors.push(error.message));
        page.on("requestfailed", req => failures.push([req.url(), req.failure()?.errorText]));
        page.on("response", res => { if (res.status() >= 400) failures.push([res.url(), res.status()]); });
        await page.goto(url);
        await page.locator(".connection.active").waitFor();
        if (!persistent) {
            action = form;
            await operateForm(page, form, capture, JSON.parse(fields), mode);
            assert.deepEqual(errors, []);
            return;
        }

        const seat = page.locator(".robot-selector select");
        async function selectSeat(id) {
            await seat.selectOption(id);
            // Wait until the server confirms the selection, not just the local input.
            await page.locator(".robot-status-card .hint")
                .filter({ hasText: `当前机器人 ${id}。` }).first().waitFor({ timeout: 10000 });
            assert.equal(await seat.inputValue(), id);
        }
        await selectSeat(fields);
        process.stdout.write("ready\n");
        const requests = require("node:readline").createInterface({ input: process.stdin, crlfDelay: Infinity });
        try {
            for await (const line of requests) {
                const request = JSON.parse(line);
                action = JSON.stringify(request);
                await page.locator(".connection.active").waitFor();
                assert.equal(await seat.inputValue(), expectedSeat, "Unexpected simulator seat");
                if (request.form === "seat") {
                    expectedSeat = String(request.values.to);
                    await selectSeat(expectedSeat);
                } else if (request.form === "round") {
                    await setRound(page, request.values.to, request.values.total);
                } else {
                    await operateForm(page, request.form, capture, request.values, "full");
                }
                assert.deepEqual(errors, []);
                process.stdout.write("ok\n");
            }
        } finally {
            requests.close();
        }
    } catch (error) {
        const connection = page && !page.isClosed() ? await page.locator(".connection").allTextContents() : [];
        console.error(JSON.stringify({ url, action, seat: persistent ? expectedSeat : undefined, connection, errors, failures }));
        throw error;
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
