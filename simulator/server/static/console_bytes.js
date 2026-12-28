// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleBytes = function (socket) {
    const maxDataBytes = 300;
    const timeoutMs = 5000;

    function emptyByteDraft() {
        return { encoding: 'hex', hex_data: '', text_data: '' };
    }

    function countHexBytes(input) {
        // 与后端 str.split() 一致，U+0085 是分隔符，U+FEFF 不是。
        const text = input.replace(/[\p{White_Space}\u001c-\u001f]+/gu, ' ');
        const parts = text.split(/[ ,]+/);
        const emptyItem = text.includes(',') && text.split(',').some(part => /^ *$/.test(part));
        if (emptyItem || parts.some(part => !/^(?:[0-9a-fA-F]{2})*$/.test(part))) {
            return { error: '请填写成对的十六进制数字，用空格或逗号分隔' };
        }
        return { size: parts.reduce((sum, part) => sum + part.length / 2, 0) };
    }

    function measureByteDraft(form) {
        // 省略 data 与发出空字节串在协议中可区分。
        if (form.encoding === 'absent') {
            return { size: null };
        }
        let size;
        if (form.encoding === 'utf8') {
            if (/[\uD800-\uDFFF]/u.test(form.text_data)) {
                return { error: '文本无法编码为 UTF-8' };
            }
            size = new TextEncoder().encode(form.text_data).length;
        } else {
            const result = countHexBytes(form.hex_data);
            if (result.error) {
                return result;
            }
            size = result.size;
        }
        return { size, error: size > maxDataBytes ? '已超过 300 字节，请缩短内容' : '' };
    }

    function canSubmit(vm, action) {
        if (action === 'stop_custom_byte_stream') {
            // 运行编号已同步即可停止，无须等启动回执。
            return vm.customByteStream.active && vm.customByteBusy !== action;
        }
        return !vm.customByteUnavailable && !vm.customByteBusy && !vm.customByteStream.active
            && !vm.customByteMeasure.error;
    }

    function byteCommand(vm, action, context) {
        if (action === 'stop_custom_byte_stream') {
            return { command: action, stream_id: vm.customByteStream.stream_id };
        }
        const { encoding, text_data, hex_data } = vm.customByteBlockForm;
        const packet = { command: action, encoding, ...context };
        if (encoding === 'hex') {
            packet.hex_data = hex_data;
        } else if (encoding === 'utf8') {
            packet.text_data = text_data;
        }
        return packet;
    }

    function contextMatches(vm, context) {
        return context.expected_round === vm.gameStatus.current_round
            && context.expected_robot_id === vm.statusRobotId
            && context.expected_mqtt_generation === vm.customByteMqttGeneration
            && context.expected_generation === vm.customByteBlockGeneration;
    }

    return {
        data() {
            return {
                customByteBlockForm: emptyByteDraft(),
                customByteBlockGeneration: null,
                customByteBlockLast: null,
                customByteMqttGeneration: null,
                customByteMqttReady: false,
                customByteBusy: false,
                customByteFeedback: null,
                customByteStream: { active: false },
                customByteRequest: 0
            };
        },
        methods: {
            syncCustomByteBlock(data) {
                // 草稿属于当前身份、局次和连接，旧回执不能写入新会话。
                if (this.customByteBlockGeneration !== data.customByteBlockGeneration ||
                        this.customByteMqttGeneration !== data.customByteMqttGeneration ||
                        this.customByteMqttReady !== data.mqttConnected) {
                    this.resetCustomByteBlock();
                }
                this.customByteBlockGeneration = data.customByteBlockGeneration ?? null;
                this.customByteMqttGeneration = data.customByteMqttGeneration ?? null;
                this.customByteMqttReady = data.mqttConnected === true;
                this.customByteStream = data.customByteStream || { active: false };
                this.customByteBlockLast = data.customByteBlockLast ?? null;
            },
            resetCustomByteBlock() {
                this.customByteRequest++;
                this.customByteBusy = false;
                this.customByteFeedback = null;
                this.customByteBlockGeneration = null;
                this.customByteMqttGeneration = null;
                this.customByteMqttReady = false;
                this.customByteBlockForm = emptyByteDraft();
                this.customByteStream = { active: false };
                this.customByteBlockLast = null;
            },
            sendCustomByteBlock(action = 'send_custom_byte_block') {
                if (!socket.connected || !canSubmit(this, action)) {
                    return;
                }
                const context = {
                    expected_round: this.gameStatus.current_round,
                    expected_generation: this.customByteBlockGeneration,
                    expected_mqtt_generation: this.customByteMqttGeneration,
                    expected_robot_id: this.statusRobotId
                };
                const packet = byteCommand(this, action, context);
                const connection = socket.id;
                const request = ++this.customByteRequest;
                this.customByteBusy = action;
                this.customByteFeedback = null;
                socket.volatile.timeout(timeoutMs).emit('referee_command', packet, (error, reply) => {
                    if (connection !== socket.id || request !== this.customByteRequest || !contextMatches(this, context)) {
                        return;
                    }
                    this.customByteBusy = false;
                    const single = action === 'send_custom_byte_block';
                    if (error || !reply?.ok) {
                        const timeout = single ? '提交超时，请核对上次提交记录' : '测试操作超时，请核对当前运行状态';
                        this.customByteFeedback = { error: true, text: error ? timeout : reply?.error || '未提交字节块' };
                    } else if (single) {
                        this.customByteFeedback = { text: '已提交给本机 MQTT' };
                    }
                });
            }
        },
        computed: {
            customByteUnavailable() {
                if (!this.connected) {
                    return '网页与模拟器已断开';
                }
                if (!this.gameStatusReady || this.customByteBlockGeneration == null || this.customByteMqttGeneration == null ||
                        this.currentRobotId !== this.statusRobotId) {
                    return '等待当前机器人和局次';
                }
                if (!this.customByteMqttReady) {
                    return 'MQTT 未连接，暂不能提交';
                }
                return this.industrialCameraStatus?.is_streaming ? '工业相机正在使用字节通道' : '';
            },
            customByteStatus() {
                const warning = this.customByteUnavailable || this.customByteMeasure.error;
                return warning ? { error: true, text: warning } : this.customByteFeedback || { text: '' };
            },
            customByteStreamLabel() {
                const run = this.customByteStream;
                if (run.waiting) {
                    return '50 Hz 测试中 · 等待本机写出';
                }
                if (run.active) {
                    return '50 Hz 测试中 · 已提交 ' + run.count + ' 次';
                }
                if (!run.count) {
                    return '50 Hz 测试未启动';
                }
                return (run.reason === '手动停止' ? run.reason : '已停止 · ' + run.reason) + ' · ' + run.count + ' 次';
            },
            customByteLastLabel() {
                const last = this.customByteBlockLast;
                if (!last) {
                    return '暂无记录';
                }
                if (last.size === null) {
                    return '省略 data';
                }
                return last.size === 0 ? '0 字节 · 空数据' : last.size + ' 字节';
            },
            customByteMeasure() {
                return measureByteDraft(this.customByteBlockForm);
            }
        }
    };
};
