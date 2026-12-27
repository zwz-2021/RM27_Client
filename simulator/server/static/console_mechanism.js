// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleMechanism = function (socket) {
    const saveTimeoutMs = 5000;
    const idColumn = { min: 0, max: 0xffffffff, label: '机制编号' };
    const secondsColumn = { min: -2147483648, max: 2147483647, label: '对应秒数' };

    // 两列按下标配对，不能跳过无效项，也不能据零值截断。
    function parseColumn(text, { min, max, label }) {
        if (!text.trim()) {
            return [];
        }
        return text.split(/[,，]/).map(token => {
            const literal = token.trim();
            const value = Number(literal);
            if (!/^[+-]?\d+$/.test(literal) || value < min || value > max) {
                throw new Error(`${label}请填 ${min} 到 ${max} 的整数，多项用逗号分隔`);
            }
            return value;
        });
    }

    function acceptSave(vm, command, payload) {
        // 回执可能先于下一次控制台快照到达。
        if (command === 'set_global_special_mechanism') {
            vm.globalSpecialMechanism = payload;
            vm.mechanismDirty = false;
        } else {
            vm.mechanismPublishing = payload.enabled;
        }
        vm.mechanismFeedback = vm.mechanismPublishing
            ? '已保存，有样本时按 1 Hz 发布' : '已保存，机制计时周期发布已暂停';
    }

    return {
        data() {
            return {
                globalSpecialMechanism: null,
                mechanismIds: '',
                mechanismTimes: '',
                mechanismGeneration: null,
                mechanismDirty: false,
                mechanismBusy: false,
                mechanismRequestId: 0,
                mechanismPublishing: true,
                mechanismRequestedPublishing: null,
                mechanismFeedback: ''
            };
        },
        methods: {
            resetMechanismForm(generation, feedback) {
                this.mechanismGeneration = generation;
                this.mechanismRequestId++;
                this.mechanismBusy = false;
                this.mechanismDirty = false;
                this.mechanismRequestedPublishing = null;
                this.globalSpecialMechanism = null;
                this.mechanismIds = '';
                this.mechanismTimes = '';
                this.mechanismFeedback = feedback;
            },
            saveMechanism() {
                try {
                    const ids = parseColumn(this.mechanismIds, idColumn);
                    const seconds = parseColumn(this.mechanismTimes, secondsColumn);
                    if (ids.length !== seconds.length) {
                        throw new Error('机制编号与对应秒数的个数必须相同');
                    }
                    this.sendMechanismCommand('set_global_special_mechanism', {
                        mechanism_id: ids,
                        mechanism_time_sec: seconds
                    });
                } catch (error) {
                    this.mechanismFeedback = error.message;
                }
            },
            sendMechanismCommand(command, payload) {
                if (!this.connected || this.mechanismBusy || this.mechanismGeneration == null) {
                    return;
                }
                this.mechanismBusy = true;
                this.mechanismFeedback = '正在保存…';
                if (command === 'set_global_special_mechanism_publishing') {
                    this.mechanismRequestedPublishing = payload.enabled;
                }
                const requestId = ++this.mechanismRequestId;
                const packet = { command, ...payload, expected_generation: this.mechanismGeneration };
                socket.timeout(saveTimeoutMs).emit('referee_command', packet, (error, reply) => {
                    if (requestId !== this.mechanismRequestId) {
                        return;
                    }
                    this.mechanismBusy = false;
                    this.mechanismRequestedPublishing = null;
                    if (error || !reply?.ok) {
                        this.mechanismFeedback = error ? '保存超时，请检查连接后重试' : reply?.error || '保存失败';
                        return;
                    }
                    acceptSave(this, command, payload);
                });
            }
        }
    };
};
