// 通信协议 §2.2.16。完整下行和四点预览的格式、提交与回执相互独立。
(function (root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    } else {
        root.PathSample = api;
    }
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';

    const scalars = [
        { key: 'intention', label: '意图编号' },
        { key: 'sender_id', label: '发送者 ID' },
        { key: 'start_pos_x', label: '起点 X（分米）' },
        { key: 'start_pos_y', label: '起点 Y（分米）' }
    ];
    const columns = [
        { key: 'offset_x', label: 'X 增量' },
        { key: 'offset_y', label: 'Y 增量' }
    ];
    const count = 49;

    function emptyDraft() {
        return Object.fromEntries([...scalars, ...columns].map(({ key }) => [key, '']));
    }

    // 示例独立生成两列，不能用四点预览插值补齐。
    function exampleDraft() {
        return {
            intention: '1', sender_id: '7', start_pos_x: '140', start_pos_y: '75',
            offset_x: Array.from({ length: count }, (_, i) => i - 24).join(', '),
            offset_y: Array.from({ length: count }, (_, i) => 12 - Math.abs(i - 24)).join(', ')
        };
    }

    function splitColumn(text) {
        return typeof text === 'string' && text !== '' ? text.split(/[,，]/) : [];
    }

    function columnSize(text) {
        return splitColumn(text).length;
    }

    function parseDraft(form) {
        const sample = {};
        for (const { key, label } of scalars) {
            const raw = form[key];
            if (raw === '') {
                continue;
            }
            const token = typeof raw === 'string' ? raw.trim() : '';
            if (!/^[0-9]+$/.test(token) || Number(token) > 4294967295) {
                return { invalid: key, error: label + '应填 0 至 4294967295 的整数，留空则省略' };
            }
            sample[key] = Number(token);
        }
        for (const { key, label } of columns) {
            const parts = splitColumn(form[key]);
            if (parts.length !== count) {
                return { invalid: key, error: label + '需要 49 项，当前有 ' + parts.length + ' 项' };
            }
            const values = [];
            for (const [i, part] of parts.entries()) {
                const token = part.trim();
                const value = Number(token);
                if (!/^-?[0-9]+$/.test(token) || value < -128 || value > 127) {
                    return { invalid: key, error: label + '第 ' + (i + 1) + ' 项应为 -128 至 127 的整数' };
                }
                values.push(value === 0 ? 0 : value);
            }
            sample[key] = values;
        }
        return { sample };
    }

    function editor(socket) {
        return {
            data: () => ({
                // MQTT 的 49 对增量独立填写，不用四点预览补齐。
                pathScalars: scalars,
                pathColumns: columns,
                pathCommand: emptyDraft(),
                pathContext: null,
                pathMqttReady: false,
                pathReceipt: null,
                pathDraftRevision: 0,
                pathRequest: 0,
                pathBusy: false,
                pathFeedback: null
            }),
            computed: {
                pathContextMissing() {
                    if (!this.connected) {
                        return '网页与模拟器已断开';
                    }
                    if (!this.gameStatusReady || !this.pathContext || this.statusRobotId !== this.currentRobotId ||
                            this.pathContext.expected_robot_id !== this.currentRobotId ||
                            this.pathContext.expected_round !== this.gameStatus.current_round) {
                        return '等待当前机器人和局次';
                    }
                    return '';
                },
                pathColumnSizes() {
                    return Object.fromEntries(this.pathColumns.map(({ key }) => [key, columnSize(this.pathCommand[key])]));
                },
                pathDraft() {
                    return parseDraft(this.pathCommand);
                },
                pathInputError() {
                    return Object.values(this.pathCommand).some(value => value !== '') ? this.pathDraft.error || '' : '';
                },
                pathUnavailable() {
                    return this.pathContextMissing || (this.pathMqttReady ? '' : 'MQTT 未连接，暂不能提交');
                },
                pathCanSend() {
                    return !this.pathBusy && !this.pathUnavailable && !!this.pathDraft.sample;
                }
            },
            methods: {
                resetPathSample() {
                    // 即使切回原席位，也不能使用上一次请求的回执。
                    ++this.pathRequest;
                    this.pathBusy = false;
                    this.pathContext = null;
                    this.pathMqttReady = false;
                    this.pathReceipt = null;
                    this.setPathDraft();
                },
                syncPathSample(data) {
                    const next = {
                        expected_round: data.gameStatus?.current_round,
                        expected_robot_id: data.currentRobotId,
                        expected_generation: data.robotPathPlanGeneration,
                        expected_mqtt_generation: data.mqttGeneration
                    };
                    const ready = data.mqttConnected === true;
                    if (!Object.values(next).every(Number.isInteger)) {
                        this.resetPathSample();
                        return;
                    }
                    if (!this.pathContext || ready !== this.pathMqttReady ||
                            Object.keys(next).some(key => this.pathContext[key] !== next[key])) {
                        this.resetPathSample();
                        this.pathContext = next;
                        this.pathMqttReady = ready;
                    }
                    // 周期快照仅更新服务端记录，不覆盖未提交的草稿。
                    this.pathReceipt = data.robotPathPlanInfo ?? null;
                },
                setPathDraft(example = false) {
                    if (this.pathBusy) {
                        return;
                    }
                    // 重建输入框，防止迟到的输入法确认事件改写下一局草稿。
                    ++this.pathDraftRevision;
                    this.pathCommand = example ? exampleDraft() : emptyDraft();
                    this.pathFeedback = null;
                },
                sendPathSample() {
                    if (!socket.connected || !this.pathCanSend) {
                        return;
                    }
                    const request = ++this.pathRequest;
                    const connection = socket.id;
                    const context = this.pathContext;
                    const details = { command: 'set_robot_path_plan', ...context, ...this.pathDraft.sample };
                    this.pathBusy = true;
                    this.pathFeedback = null;
                    socket.volatile.timeout(5000).emit('referee_command', details, (error, reply) => {
                        if (request !== this.pathRequest || connection !== socket.id ||
                                context !== this.pathContext || this.pathUnavailable) {
                            return;
                        }
                        this.pathBusy = false;
                        if (error || !reply?.ok) {
                            this.pathFeedback = { error: true, text: error
                                ? '网页未收到答复，请核对最近确认和接收记录。不会自动重发'
                                : reply?.error || '路径样本未获确认，请核对接收记录' };
                            return;
                        }
                        this.pathFeedback = { text: '本机 MQTT 已确认接收 49 对增量' };
                    });
                }
            }
        };
    }

    return { scalars, columns, emptyDraft, exampleDraft, columnSize, parseDraft, editor };
}));
