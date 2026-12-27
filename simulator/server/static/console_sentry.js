// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleSentry = function (socket) {
    const timeoutMs = 5000;
    const normal = 0;
    const weakened = 1;
    const powered = 2;

    // 快捷表单用一个选项表示弱化或强化，单字段样本由独立编辑器处理。
    function syncPosture(vm) {
        const status = vm.sentryStatusSync;
        const form = vm.sentryStatusForm;
        const mode = status.is_powered ? powered : status.is_weakened ? weakened : normal;
        form.posture_id = Number(status.posture_id ?? form.posture_id);
        form.is_weakened = mode;
        form.is_powered = mode === powered ? 1 : 0;
        vm.sentryStatusDirty = false;
    }

    function resultFeedback(timeout, reply) {
        if (timeout) {
            return '提交超时，请核对收件记录。不会自动重发。';
        }
        if (reply?.ok === true && reply.outcome === 'submitted') {
            return '已提交给本机 MQTT。请在订阅端核对收件。';
        }
        return reply?.error || '未确认提交，请核对收件记录。';
    }

    return {
        data() {
            return {
                sentryStatusSync: {
                    posture_id: 0,
                    is_weakened: false,
                    is_powered: false
                },
                sentryStatusForm: {
                    posture_id: 0,
                    is_weakened: 0,
                    is_powered: 0
                },
                sentryStatusDirty: false,
                lastSentryCtrlResult: {},
                sentryCtrlCommand: '',
                sentryCtrlCode: '',
                sentryCtrlGeneration: null,
                sentryCtrlMqttGeneration: null,
                sentryCtrlReady: false,
                sentryCtrlWait: '',
                sentryCtrlBusy: false,
                sentryCtrlRequest: 0,
                sentryCtrlFeedback: '',
                sentryPostureOptions: [
                    { value: 1, label: '1: 进攻姿态' },
                    { value: 2, label: '2: 防御姿态' },
                    { value: 3, label: '3: 移动姿态' }
                ],
                sentryCommandOptions: [
                    { value: 1, label: '1 · 补血点补弹' },
                    { value: 3, label: '3 · 远程补弹' },
                    { value: 4, label: '4 · 远程回血' },
                    { value: 5, label: '5 · 确认复活' },
                    { value: 6, label: '6 · 确认花费金币复活' },
                    { value: 7, label: '7 · 进攻姿态' },
                    { value: 8, label: '8 · 防御姿态' },
                    { value: 9, label: '9 · 移动姿态' },
                    { value: 10, label: '10 · 强化进攻姿态' },
                    { value: 11, label: '11 · 强化防御姿态' },
                    { value: 12, label: '12 · 强化移动姿态' }
                ]
            };
        },
        methods: {
            syncSentryPanel(data) {
                const seatChanged = this.sentryCtrlGeneration !== data.sentryCtrlGeneration;
                this.sentryStatusSync = data.sentryStatusSync || this.sentryStatusSync;
                if (!this.sentryStatusDirty || seatChanged) {
                    syncPosture(this);
                }
                // 只能等待同席位、同连接的结果，版本切换时撤销旧等待。
                if (seatChanged || this.sentryCtrlMqttGeneration !== data.mqttGeneration
                        || this.sentryCtrlReady !== data.mqttConnected) {
                    this.resetSentryResult();
                    this.sentryCtrlGeneration = data.sentryCtrlGeneration;
                    this.sentryCtrlMqttGeneration = data.mqttGeneration;
                    this.sentryCtrlReady = data.mqttConnected === true;
                }
                this.sentryCtrlWait = typeof data.sentryCtrlWait === 'string'
                    ? data.sentryCtrlWait : '等待局次和身份确认。';
                this.lastSentryCtrlResult = data.lastSentryCtrlResult || {};
            },
            getSentryPostureName(postureId) {
                const option = this.sentryPostureOptions.find((item) => Number(item.value) === Number(postureId));
                return option ? option.label.replace(/^\d+:\s*/, '') : `姿态 ${Number(postureId) || 0}`;
            },
            getSentryCommandName(commandId) {
                const option = this.sentryCommandOptions.find((item) => Number(item.value) === Number(commandId));
                return option ? option.label : `指令 ${Number(commandId) || 0}`;
            },
            sendSentryStatusSync() {
                if (!this.connected || !socket.connected) {
                    return;
                }
                this.sentryStatusDirty = false;
                const sentryMode = Number(this.sentryStatusForm.is_weakened);
                this.sendCommand('set_sentry_status_sync', {
                    posture_id: Number(this.sentryStatusForm.posture_id),
                    is_weakened: sentryMode === weakened,
                    is_powered: sentryMode === powered
                });
            },
            resetSentryResult() {
                ++this.sentryCtrlRequest;
                this.sentryCtrlBusy = false;
                this.sentryCtrlReady = false;
                this.sentryCtrlWait = '';
                this.sentryCtrlGeneration = null;
                this.sentryCtrlMqttGeneration = null;
                this.sentryCtrlCommand = '';
                this.sentryCtrlCode = '';
                this.sentryCtrlFeedback = '';
                this.lastSentryCtrlResult = {};
            },
            sendSentryCtrlResult() {
                if (!this.canSubmitSentryResult || !socket.connected) {
                    return;
                }
                const connection = socket.id;
                const request = ++this.sentryCtrlRequest;
                this.sentryCtrlBusy = true;
                this.sentryCtrlFeedback = '';
                socket.volatile.timeout(timeoutMs).emit('referee_command', {
                    command: 'send_sentry_ctrl_result',
                    command_id: this.sentryCtrlCommand,
                    result_code: Number(this.sentryCtrlCode),
                    expected_generation: this.sentryCtrlGeneration,
                    expected_mqtt_generation: this.sentryCtrlMqttGeneration
                }, (error, reply) => {
                    if (request !== this.sentryCtrlRequest || connection !== socket.id) {
                        return;
                    }
                    this.sentryCtrlBusy = false;
                    this.sentryCtrlFeedback = resultFeedback(error, reply);
                });
            }
        },
        computed: {
            sentryCtrlCodeValid() {
                return this.validStatusUint32(this.sentryCtrlCode);
            },
            canSubmitSentryResult() {
                const ready = this.connected && this.sentryCtrlReady && !this.sentryCtrlWait && !this.sentryCtrlBusy;
                const sameSeat = this.statusRobotId === this.currentRobotId && this.sentryCtrlGeneration != null;
                return ready && sameSeat && Number.isInteger(this.sentryCtrlMqttGeneration)
                    && this.sentryCtrlCodeValid && this.sentryCommandOptions.some(item => item.value === this.sentryCtrlCommand);
            },
            sentryCtrlHint() {
                if (!this.connected || !this.sentryCtrlReady) {
                    return '未连接到控制台或 MQTT，不能提交演示结果。';
                }
                if (this.sentryCtrlBusy) {
                    return '正在提交演示结果…';
                }
                if (this.sentryCtrlWait) {
                    return this.sentryCtrlWait;
                }
                if (this.sentryCtrlCode && !this.sentryCtrlCodeValid) {
                    return '请输入 0 到 4294967295 的十进制整数。';
                }
                return this.sentryCtrlFeedback || '0 表示成功，其他值表示失败。仅供本地演示。';
            }
        }
    };
};
