// 通信协议 §2.2.17。标记下行独立编辑，不复制客户端的上行请求。
(function (root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    } else {
        root.MapClickSample = api;
    }
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';

    const recipientBytes = 7;
    const fields = [
        { key: 'is_send_all', label: '发送范围', options: { 0: '指定', 1: '广播，不含哨兵', 2: '广播，含哨兵' } },
        { key: 'robot_id', label: '接收编号', hint: '用逗号分隔，最多 7 项' },
        { key: 'mode', label: '标记类型', options: { 1: '攻击', 2: '防御', 3: '警戒', 4: '自定义' } },
        { key: 'ascii', label: '自定义图标', hint: '字母或 ASCII 码' },
        { key: 'type', label: '标记模式', options: { 1: '地图', 2: '对方机器人' } },
        { key: 'enemy_id', label: '对方 ID', inputmode: 'numeric' },
        { key: 'map_x', label: '地图 X（米）', inputmode: 'decimal' },
        { key: 'map_y', label: '地图 Y（米）', inputmode: 'decimal' }
    ];

    function emptyDraft() {
        return Object.fromEntries(fields.map(field => [field.key, '']));
    }

    function exampleDraft(blue = false) {
        return {
            ...emptyDraft(), is_send_all: '0', robot_id: blue ? '101, 107' : '1, 7',
            mode: '4', ascii: 'C', type: '1', map_x: '1.25', map_y: '12.5'
        };
    }

    function parseRecipients(text) {
        const parts = text.split(/[,，]/);
        if (parts.length > recipientBytes) {
            return { error: '接收编号最多 7 项' };
        }
        const ids = [];
        for (const [index, part] of parts.entries()) {
            const token = part.trim();
            const id = Number(token);
            if (!/^[0-9]+$/.test(token) || id > 255) {
                return { error: '接收编号第 ' + (index + 1) + ' 项应为 0 到 255 的整数' };
            }
            if (id && ids.includes(0)) {
                return { error: '接收编号第 ' + (index + 1) + ' 项在补零之后，只能填 0' };
            }
            ids.push(id);
        }
        while (ids.length < recipientBytes) {
            ids.push(0);
        }
        return { ids };
    }

    function parseDraft(form) {
        const sample = {};
        for (const { key, label, options } of fields) {
            const raw = form[key];
            if (raw === '') {
                continue;
            }
            const token = typeof raw === 'string' ? raw.trim() : '';
            const invalid = error => ({ invalid: key, error });
            if (key === 'robot_id') {
                const recipients = parseRecipients(token);
                if (recipients.error) {
                    return invalid(recipients.error);
                }
                sample[key] = recipients.ids;
            } else if (key === 'ascii') {
                if (sample.mode !== 4) {
                    return invalid('填写图标前请将标记类型设为自定义');
                }
                const code = /^[A-Z]$/.test(token) ? token.charCodeAt(0)
                    : /^[0-9]+$/.test(token) ? Number(token) : NaN;
                if (!(code >= 67 && code <= 76 || code === 78 || code === 79 || code >= 81 && code <= 90)) {
                    return invalid('图标应为大写 C–L、N、O、Q–Z 或对应的 ASCII 码');
                }
                sample[key] = code;
            } else if (key === 'map_x' || key === 'map_y') {
                const value = Number(token);
                const rounded = Math.fround(value);
                // 检查尾数，避免非零文本被 Number 提前舍入成 0。
                if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(token) ||
                        !Number.isFinite(rounded) || (rounded === 0 && /[1-9]/.test(token.split(/[eE]/)[0]))) {
                    return invalid(label + '应为单精度范围内的有限数值');
                }
                sample[key] = value === 0 ? 0 : value;
            } else {
                const value = Number(token);
                if (!/^[0-9]+$/.test(token) || (options ? !Object.hasOwn(options, value) : value > 4294967295)) {
                    return invalid(options ? '请选择有效的' + label : label + '应为 0 到 4294967295 的整数');
                }
                sample[key] = value;
            }
        }
        return { sample };
    }

    function displayValue(field, value) {
        if (value == null) {
            return '省略';
        }
        if (field.options) {
            return value + ' · ' + field.options[value];
        }
        if (field.key === 'ascii') {
            return String.fromCharCode(value) + ' · ' + value;
        }
        if (Array.isArray(value)) {
            return value.join(', ');
        }
        if (field.key === 'map_x' || field.key === 'map_y') {
            return String(this.float32Value(value));
        }
        return String(value);
    }

    function editor(socket) {
        return {
            data: () => ({
                mapClickFields: fields,
                mapClickForm: emptyDraft(),
                mapClickContext: null,
                mapClickOnline: false,
                mapClickReceipt: null,
                mapClickRevision: 0,
                mapClickRequest: 0,
                mapClickComposing: false,
                mapClickBusy: false,
                mapClickFeedback: null
            }),
            computed: {
                mapClickDraft() {
                    return parseDraft(this.mapClickForm);
                },
                mapClickBytes() {
                    if (this.mapClickForm.robot_id === '') {
                        return '省略';
                    }
                    const result = parseRecipients(this.mapClickForm.robot_id);
                    return result.error ? '请核对接收编号' : result.ids.join(', ');
                },
                mapClickEmpty() {
                    return Object.values(this.mapClickForm).every(raw => raw === '');
                },
                mapClickContextMissing() {
                    if (!this.connected) {
                        return '网页与模拟器已断开';
                    }
                    const context = this.mapClickContext;
                    if (!this.gameStatusReady || !context || this.statusRobotId !== this.currentRobotId ||
                            context.expected_robot_id !== this.currentRobotId ||
                            context.expected_round !== this.gameStatus.current_round) {
                        return '等待当前机器人和局次';
                    }
                    return '';
                },
                mapClickUnavailable() {
                    return this.mapClickContextMissing || (this.mapClickOnline ? '' : 'MQTT 未连接，暂不能提交');
                },
                mapClickCanSubmit() {
                    return !this.mapClickBusy && !this.mapClickComposing && !this.mapClickUnavailable &&
                        !!this.mapClickDraft.sample;
                },
                mapClickNotice() {
                    if (this.mapClickUnavailable) {
                        return this.mapClickUnavailable;
                    }
                    if (this.mapClickBusy) {
                        return '等待本机 MQTT 确认';
                    }
                    return this.mapClickFeedback?.text || '';
                }
            },
            methods: {
                mapClickDisplay: displayValue,
                setMapClickDraft(example = false) {
                    if (this.mapClickBusy) {
                        return;
                    }
                    // 替换输入框时一起清除中文输入法还未提交的内容。
                    this.mapClickRevision++;
                    this.mapClickComposing = false;
                    this.mapClickForm = example ? exampleDraft(this.statusRobotId >= 100) : emptyDraft();
                    this.mapClickFeedback = null;
                },
                resetMapClick() {
                    this.mapClickRequest++;
                    this.mapClickBusy = false;
                    this.mapClickContext = null;
                    this.mapClickReceipt = null;
                    this.mapClickOnline = false;
                    this.setMapClickDraft();
                },
                syncMapClick(data) {
                    const next = {
                        expected_round: data.gameStatus?.current_round,
                        expected_robot_id: data.currentRobotId,
                        expected_generation: data.mapClickGeneration,
                        expected_mqtt_generation: data.mqttGeneration
                    };
                    const online = data.mqttConnected === true;
                    if (!Object.values(next).every(Number.isInteger)) {
                        this.resetMapClick();
                        return;
                    }
                    if (!this.mapClickContext || online !== this.mapClickOnline ||
                            Object.keys(next).some(key => this.mapClickContext[key] !== next[key])) {
                        this.resetMapClick();
                        this.mapClickContext = next;
                        this.mapClickOnline = online;
                    }
                    // 回执只取服务器快照，空对象表示已确认的空样本。
                    this.mapClickReceipt = data.mapClickInfo ?? null;
                },
                sendMapClick() {
                    if (!socket.connected || !this.mapClickCanSubmit) {
                        return;
                    }
                    const request = ++this.mapClickRequest;
                    const connection = socket.id;
                    const context = this.mapClickContext;
                    const details = { command: 'set_map_click_info', ...context, ...this.mapClickDraft.sample };
                    this.mapClickBusy = true;
                    this.mapClickFeedback = null;
                    socket.volatile.timeout(5000).emit('referee_command', details, (error, reply) => {
                        if (request !== this.mapClickRequest || connection !== socket.id ||
                                context !== this.mapClickContext || this.mapClickUnavailable) {
                            return;
                        }
                        this.mapClickBusy = false;
                        if (error || !reply?.ok) {
                            this.mapClickFeedback = { error: true, text: error
                                ? '网页未收到答复，请核对最近确认和接收记录。不会自动重发'
                                : reply?.error || '标记样本未获确认，请核对接收记录' };
                            return;
                        }
                        this.mapClickFeedback = { text: '本机 MQTT 已确认接收本次标记样本' };
                    });
                }
            }
        };
    }

    return { fields, emptyDraft, exampleDraft, parseDraft, editor };
}));
