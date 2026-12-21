// Shared by the two local commander editors. Keep each form's field and wire expectations separate.
const assert = require("node:assert/strict");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");

async function until(test, message) {
    const end = Date.now() + 8000;
    while (!await test()) {
        assert.ok(Date.now() < end, message);
        await delay(25);
    }
}

// Delay a real outgoing edit or its reply. Never synthesize a state or acknowledgement.
async function observe(page, command, selectUpdate) {
    const wire = { commands: [], writes: [], updates: [], hold: null };
    await page.routeWebSocket(/\/socket\.io\//, client => {
        const server = client.connectToServer();
        wire.close = async () => {
            await server.close({ code: 1000 });
            await page.locator(".connection.active").waitFor({ state: "hidden" });
        };
        const ids = new Map();
        client.onMessage(frame => {
            const match = typeof frame === "string" && /^42(\d*)(\[.*\])$/.exec(frame);
            if (match) {
                const [event, body] = JSON.parse(match[2]);
                if (event === "referee_command") {
                    wire.commands.push(body.command);
                    if (body.command === command) {
                        const item = { body, hold: wire.hold };
                        wire.hold = null;
                        ids.set(match[1], item);
                        wire.writes.push(item);
                        if (item.hold === "request") {
                            item.release = () => server.send(frame);
                            return;
                        }
                    }
                }
            }
            server.send(frame);
        });
        server.onMessage(frame => {
            const ack = typeof frame === "string" && /^43(\d+)(\[.*\])$/.exec(frame);
            if (ack && ids.has(ack[1])) {
                const item = ids.get(ack[1]);
                ids.delete(ack[1]);
                item.reply = JSON.parse(ack[2])[0];
                if (item.hold === "reply") {
                    item.release = () => client.send(frame);
                    return;
                }
            }
            if (typeof frame === "string" && frame.startsWith('42["update",')) {
                wire.updates.push(selectUpdate(JSON.parse(frame.slice(2))[1]));
            }
            client.send(frame);
        });
    });
    return wire;
}

async function referee(page, command, fields = {}) {
    const reply = await page.evaluate(body => {
        const socket = window.io({ forceNew: true, reconnection: false, transports: ["websocket"] });
        return new Promise((resolve, reject) => {
            socket.on("connect_error", reject);
            socket.timeout(5000).emit("referee_command", body, (err, result) => err ? reject(err) : resolve(result));
        }).finally(() => socket.disconnect());
    }, { command, ...fields });
    assert.equal(reply?.ok, true, JSON.stringify(reply));
}

async function captureCard(card, directory, name, screenshots) {
    await card.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }));
    await card.screenshot({ path: path.join(directory, name + ".png") });
    const size = await card.evaluate(el => {
        const box = el.getBoundingClientRect();
        const controls = [...el.querySelectorAll("input, button, select")].filter(node => node.offsetWidth);
        const clipped = controls.filter(node => {
            const r = node.getBoundingClientRect();
            return r.left < box.left - 1 || r.right > box.right + 1 || node.scrollWidth > node.clientWidth + 2;
        }).map(node => node.id || node.textContent);
        return { left: box.left, right: box.right, width: innerWidth, overflow: el.scrollWidth - el.clientWidth, clipped };
    });
    assert.ok(size.left >= -1 && size.right <= size.width + 1 && size.overflow <= 2, JSON.stringify(size));
    assert.deepEqual(size.clipped, []);
    screenshots.push({ name, ...size });
}

module.exports = { until, observe, referee, captureCard };
