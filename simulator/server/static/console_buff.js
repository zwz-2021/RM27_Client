// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleBuff = function (socket) {
    function presetFields(type) {
        const durationSec = 30;
        return { buff_type: type, buff_level: 1, buff_max_time: durationSec, buff_left_time: durationSec };
    }

    const buffFields = [
        { key: 'robot_id', id: 'buff-robot', label: '目标 ID' },
        { key: 'buff_type', id: 'buff-type', label: '类型编号' },
        { key: 'buff_level', id: 'buff-level', label: '增益值' },
        { key: 'buff_max_time', id: 'buff-max', label: '最大剩余（秒）' },
        { key: 'buff_left_time', id: 'buff-left', label: '剩余（秒）' }
    ];

    function emptyBuffDraft() {
        return Object.fromEntries(buffFields.map(field => [field.key, '']));
    }

    // 等提交时再解析原文，避免浏览器将无效数字转换成省略字段。
    function parseBuffDraft(form) {
        const sample = {};
        for (const { key, label } of buffFields) {
            const raw = form[key];
            if (raw === '') {
                continue;
            }
            const signed = key === 'buff_level';
            const [min, max] = signed ? [-2147483648, 2147483647] : [0, 4294967295];
            const value = Number(raw);
            if (!/^-?[0-9]+$/.test(raw) || (!signed && raw.startsWith('-')) ||
                    !Number.isInteger(value) || value < min || value > max) {
                return { invalid: key, error: label + '应为 ' + min + ' 至 ' + max + ' 的整数' };
            }
            sample[key] = value;
        }
        return { sample };
    }

    function buffUnit(type) {
        if ([1, 2, 4, 5].includes(type)) {
            return '%';
        }
        return type === 3 ? '/秒' : '';
    }

    const timeoutMs = 5000;

    function packetFor(vm, action, preset) {
        const packet = {
            command: action,
            expected_round: vm.gameStatus.current_round,
            expected_robot_id: vm.statusRobotId,
            expected_generation: vm.buffGeneration,
            expected_mqtt_generation: vm.buffMqttGeneration
        };
        if (action === 'stop_buff_stream') {
            packet.stream_id = vm.buffStream.stream_id;
        } else if (action !== 'clear_buff_record') {
            Object.assign(packet, vm.buffDraft.sample);
            if (preset !== null) {
                Object.assign(packet, presetFields(preset));
            }
        }
        return packet;
    }

    function isCurrent(vm, packet) {
        return packet.expected_round === vm.gameStatus.current_round
            && packet.expected_robot_id === vm.statusRobotId
            && packet.expected_generation === vm.buffGeneration
            && packet.expected_mqtt_generation === vm.buffMqttGeneration;
    }

    function feedback(action, error, reply) {
        const stream = action === 'start_buff_stream' || action === 'stop_buff_stream';
        if (error || !reply?.ok) {
            const timeout = stream ? '操作超时，请核对定时测试状态' : '操作超时，请核对最近提交记录';
            return { error: true, text: error ? timeout : reply?.error || '未能完成增益操作' };
        }
        if (stream) {
            return null;
        }
        return { text: action === 'clear_buff_record' ? '已清除本地记录，未发送报文' : '已提交给本机 MQTT' };
    }

    return {
        data() {
            return {
                buffFields,
                buffCommand: emptyBuffDraft(),
                buffGeneration: null,
                buffMqttGeneration: null,
                buffMqttReady: false,
                buffStream: { active: false },
                buffRequest: 0,
                buffBusy: false,
                buffFeedback: null,
                lastBuffStatus: null,
                buffPresetOptions: [
                    { buff_type: 1, label: '攻击增益' },
                    { buff_type: 2, label: '防御/易伤增益' },
                    { buff_type: 3, label: '射击热量冷却增益' },
                    { buff_type: 4, label: '底盘功率增益' },
                    { buff_type: 5, label: '回血增益' },
                    { buff_type: 6, label: '可兑换允许发弹量' },
                    { buff_type: 7, label: '地形跨越增益（预备）' }
                ]
            };
        },
        methods: {
            getBuffTypeName(buffType) {
                const option = this.buffPresetOptions.find((item) => Number(item.buff_type) === Number(buffType));
                return option ? option.label : '未定义类型';
            },
            syncBuff(data) {
                // 按服务器局次和连接版本判定草稿有效期，快照只更新记录，不覆盖手动输入。
                if (this.buffGeneration !== data.buffGeneration || this.buffMqttGeneration !== data.mqttGeneration ||
                        this.buffMqttReady !== data.mqttConnected) {
                    this.resetBuffForm();
                }
                this.buffGeneration = data.buffGeneration ?? null;
                this.buffMqttGeneration = data.mqttGeneration ?? null;
                this.buffMqttReady = data.mqttConnected === true;
                this.buffStream = data.buffStream ?? { active: false };
                this.lastBuffStatus = data.lastBuffStatus ?? null;
            },
            resetBuffForm() {
                this.buffRequest++;
                this.buffBusy = false;
                this.buffFeedback = null;
                this.buffGeneration = null;
                this.buffMqttGeneration = null;
                this.buffMqttReady = false;
                this.buffCommand = emptyBuffDraft();
                this.buffStream = { active: false };
                this.lastBuffStatus = null;
            },
            buffReading(key) {
                const sample = this.lastBuffStatus;
                const value = sample?.[key];
                if (value == null) {
                    return '省略';
                }
                if (key === 'buff_type') {
                    return value + ' · ' + this.getBuffTypeName(value);
                }
                if (key === 'buff_level') {
                    return value + buffUnit(sample.buff_type);
                }
                if (key === 'buff_max_time' || key === 'buff_left_time') {
                    return value + ' 秒';
                }
                return String(value);
            },
            clearBuffDraft() {
                this.buffCommand = emptyBuffDraft();
                this.buffFeedback = null;
            },
            useCurrentBuffRobot() {
                this.buffCommand.robot_id = String(this.statusRobotId);
                this.buffFeedback = null;
            },
            sendBuff(action = 'send_buff', preset = null) {
                if (!socket.connected || this.buffContextMissing) {
                    return;
                }
                const allowed = {
                    send_buff: this.buffCanSend,
                    clear_buff_record: this.buffCanClear,
                    start_buff_stream: this.buffCanStart,
                    stop_buff_stream: this.buffCanStop
                };
                if (!allowed[action]) {
                    return;
                }
                const packet = packetFor(this, action, preset);
                const request = ++this.buffRequest;
                const connection = socket.id;
                this.buffBusy = action;
                this.buffFeedback = null;
                socket.volatile.timeout(timeoutMs).emit('referee_command', packet, (error, reply) => {
                    if (request !== this.buffRequest || connection !== socket.id || !isCurrent(this, packet)) {
                        return;
                    }
                    this.buffBusy = false;
                    const result = feedback(action, error, reply);
                    if (result) {
                        this.buffFeedback = result;
                    }
                });
            }
        },
        computed: {
            buffContextMissing() {
                if (!this.connected) {
                    return '网页与模拟器已断开';
                }
                if (!this.gameStatusReady || this.buffGeneration == null || this.buffMqttGeneration == null ||
                        this.statusRobotId !== this.currentRobotId) {
                    return '等待当前机器人和局次';
                }
                return '';
            },
            buffDraft() {
                return parseBuffDraft(this.buffCommand);
            },
            buffUnavailable() {
                return this.buffContextMissing || (this.buffMqttReady ? '' : 'MQTT 未连接，暂不能提交');
            },
            buffCanSend() {
                return !this.buffBusy && !this.buffUnavailable && !this.buffDraft.error && !this.buffStream.active;
            },
            buffCanClear() {
                return !this.buffBusy && !this.buffContextMissing && !this.buffStream.active && !!this.lastBuffStatus;
            },
            buffCanStart() {
                return this.buffCanSend && this.buffDraft.sample.buff_left_time > 0;
            },
            buffCanStop() {
                // 启动回执可能晚到，已有运行编号即可请求停止。
                return !this.buffContextMissing && this.buffBusy !== 'stop_buff_stream' && this.buffStream.active;
            },
            buffStreamLabel() {
                const run = this.buffStream;
                if (!run.count) {
                    return '未启动';
                }
                const phase = run.waiting ? '等待本机写出' : run.active ? '1 Hz 运行中' : run.reason;
                return phase + ' · 已提交 ' + run.count + ' 次';
            },
            buffTargetLabel() {
                const id = this.buffCommand.robot_id;
                if (id === '') {
                    return '省略';
                }
                return this.buffDraft.invalid === 'robot_id' ? '格式有误' : String(Number(id));
            },
            buffTypeHint() {
                const type = this.buffDraft.sample?.buff_type;
                if (type == null) {
                    return '按原值提交';
                }
                const unit = buffUnit(type);
                return this.getBuffTypeName(type) + (unit === '%' ? ' · 百分比' : unit ? ' · 每秒增加量' : ' · 原值');
            }
        }
    };
};
