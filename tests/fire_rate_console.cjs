// AT-020/062/063. Only interact with the ordinary simulator page in a private Edge context.
const assert = require("node:assert/strict");
const path = require("node:path");
const { createInterface } = require("node:readline");
const { chromium } = require("playwright-core");

async function run() {
    const [url, directory] = process.argv.slice(2);
    assert.equal(new URL(url).hostname, "127.0.0.1");
    const browser = await chromium.launch({ channel: "msedge" });
    const errors = [];
    let page, request;
    try {
        page = await browser.newPage({ locale: "zh-CN", viewport: { width: 1440, height: 900 },
            extraHTTPHeaders: { Connection: "close" } });
        page.setDefaultTimeout(8000);
        page.on("pageerror", error => errors.push(error.message));
        const connected = page.locator(".connection.active");
        const seat = page.locator(".robot-selector select");
        const input = page.locator("#robot-last-projectile-fire-rate");
        const saved = page.locator("#robot-last-projectile-fire-rate-value");
        const buffer = page.locator("#robot-current-buffer-energy");
        const card = page.locator(".robot-status-card").filter({ has: input });
        const send = card.getByRole("button", { name: "发送动态状态", exact: true });
        const feedback = card.locator("#robot-dynamic-feedback");
        await page.goto(url);
        await connected.waitFor();
        await input.waitFor();
        assert.equal(await input.getAttribute("type"), "text", "Malformed text must not become an empty edit");
        assert.equal(await card.getByLabel("上一次弹丸射速", { exact: true }).count(), 1);
        process.stdout.write("ready\n");
        const lines = createInterface({ input: process.stdin, crlfDelay: Infinity });
        for await (const line of lines) {
            request = JSON.parse(line);
            const { action, robot, raw, energy, capture } = request;
            if (action === "select") {
                await seat.selectOption(String(robot));
            } else if (action === "offline") {
                await page.context().setOffline(true);
                await connected.waitFor({ state: "hidden" });
                assert.ok(await send.isDisabled());
            } else if (action === "disconnected") {
                await connected.waitFor({ state: "hidden" });
                assert.ok(await send.isDisabled());
            } else if (action === "online") {
                await page.context().setOffline(false);
                await connected.waitFor({ timeout: 15000 });
            } else if (action === "read") {
                await page.locator(".robot-status-card .hint")
                    .filter({ hasText: "当前机器人 " + robot + "。" }).first().waitFor();
                assert.equal(await seat.inputValue(), String(robot));
                await page.waitForFunction(([value, text, energy]) =>
                    document.querySelector("#robot-last-projectile-fire-rate-value")?.textContent.trim() === value &&
                    document.querySelector("#robot-last-projectile-fire-rate").value === text &&
                    document.querySelector("#robot-current-buffer-energy").value === String(energy),
                    [request.saved, raw, energy]);
                assert.equal(await saved.innerText(), request.saved);
                assert.equal(await send.isEnabled(), request.pending);
            } else {
                if (energy !== undefined) await buffer.fill(String(energy));
                if (raw !== undefined) await input.fill(raw);
                assert.ok(await send.isEnabled(), "Failed to create a pending edit");
                if (action === "reject") {
                    await send.click();
                    await feedback.filter({ hasText: /上一次弹丸射速.*float32/ }).waitFor();
                    assert.equal(await input.inputValue(), raw);
                    assert.equal(await buffer.inputValue(), String(energy));
                    assert.ok(await send.isEnabled());
                } else if (action === "save") {
                    await send.click();
                    await feedback.filter({ hasText: "已保存，按 10 Hz 发布" }).waitFor();
                } else {
                    assert.equal(action, "draft");
                }
            }
            if (capture) {
                assert.equal(path.basename(capture), capture);
                // Keep normal interactions at desktop height. For evidence only, fit the
                // whole card below the sticky toolbar instead of covering the first rows.
                const viewport = page.viewportSize();
                const height = await card.evaluate(node => node.offsetHeight);
                await page.setViewportSize({ width: viewport.width, height: height + 400 });
                await card.evaluate(node => node.scrollIntoView({ block: "center", behavior: "instant" }));
                const box = await card.boundingBox();
                const bar = await page.locator(".app-header").boundingBox();
                assert.ok(box.y >= bar.y + bar.height && box.y + box.height <= page.viewportSize().height);
                await card.screenshot({ path: path.join(directory, capture + ".png") });
                await page.setViewportSize(viewport);
            }
            assert.deepEqual(errors, []);
            process.stdout.write("ok\n");
        }
        assert.deepEqual(errors, []);
    } catch (error) {
        console.error(JSON.stringify({ request, errors }));
        throw error;
    } finally {
        try {
            if (page && !page.isClosed()) await page.context().close();
        } finally {
            await browser.close();
        }
    }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
