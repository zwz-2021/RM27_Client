// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleRobotDetails = function (socket) {
    // 旧详情命令用 robot_id 表示列表下标；referee_warning 则使用实际协议编号。
    const demoHeat = 300;
    const demoPowerW = 150;
    const demoFireRate = '40';
    const timeoutMs = 5000;

    function sendLimitSample(vm, index, change) {
        const status = vm.globalUnitStatus;
        vm.sendCommand('set_robot_detail', {
            robot_id: index,
            level: Number(status.robot_level[index] ?? 1),
            heat: Number(status.robot_heat[index] ?? 0),
            power: Number(status.robot_power[index] ?? 0),
            bullets: Number(status.robot_bullets[index] ?? 0),
            ...change
        });
    }

    function preserveEdits(vm, merged, key) {
        if (!Array.isArray(merged[key])) {
            return;
        }
        const current = vm.globalUnitStatus[key];
        const values = merged[key].slice();
        if (Array.isArray(current)) {
            vm.editingRobotDetailIndices.forEach((editing, index) => {
                if (editing) {
                    values[index] = current[index];
                }
            });
        }
        merged[key] = values;
    }

    const detailKeys = ['robot_health', 'robot_bullets', 'robot_level', 'robot_heat', 'robot_power'];

    return {
        data() {
            return {
                editingRobotDetailIndices: Array(8).fill(false),
                teamFireRateEdits: {}
            };
        },
        methods: {
            startEditRobotDetail(index) {
                this.$set(this.editingRobotDetailIndices, index, true);
            },
            finishEditRobotDetail(index) {
                this.$set(this.editingRobotDetailIndices, index, false);
            },
            mergeGlobalUnitStatusPreservingEdits(incomingStatus = {}) {
                const merged = { ...this.globalUnitStatus, ...incomingStatus };
                for (const key of detailKeys) {
                    preserveEdits(this, merged, key);
                }
                return merged;
            },
            setBasicRobotField(index, key, input) {
                // 只提交当前单元格，避免覆盖其他网页在本行修改的值。
                if (!input.value || !input.reportValidity()) {
                    return;
                }
                this.sendCommand('set_basic_robot_values', { robot_index: index, [key]: input.valueAsNumber });
            },
            setHp(index, hp) {
                this.sendCommand('set_hp', { robot_id: index, hp });
            },
            toProtocolRobotId(index) {
                const idx = Number(index);
                return Number(this.robotIds[idx] ?? 0);
            },
            applyPenalty(index, damage) {
                this.sendCommand('penalty', { robot_id: index, damage });
            },
            adjustRobotHp(index, delta) {
                this.sendCommand('adjust_robot_hp', { robot_id: index, delta });
            },
            issueWarning(index, level) {
                const robotId = this.toProtocolRobotId(index);
                if (!robotId) {
                    return;
                }
                this.sendCommand('referee_warning', { robot_id: robotId, level });
            },
            // 旧控制台 1 表示双方黄牌，服务端再转换为 MQTT 类型 2。
            issueDoubleYellow() {
                this.sendCommand('referee_warning', { level: 1, robot_id: 0 });
            },
            triggerOverheat(index) {
                sendLimitSample(this, index, { heat: demoHeat });
            },
            triggerOverfire(index) {
                this.editTeamFireRate(index, demoFireRate);
                this.saveTeamFireRate(index);
            },
            editTeamFireRate(index, text) {
                this.$set(this.teamFireRateEdits, index, { text, pending: false, error: '' });
            },
            saveTeamFireRate(index) {
                const draft = this.teamFireRateEdits[index];
                if (!draft || draft.pending || !this.dynamicContextReady || !socket.connected) {
                    return;
                }
                if (!this.validFireRate(draft.text)) {
                    draft.error = draft.text === '' ? '请填写射速。要省略该项，请在动态状态中留空。'
                        : '射速必须是 float32 范围内的非负数';
                    return;
                }
                draft.pending = true;
                draft.error = '';
                // 编辑或切席会替换草稿对象，旧回执不回填到新草稿。
                socket.volatile.timeout(timeoutMs).emit('referee_command', {
                    command: 'set_basic_robot_values',
                    robot_index: index,
                    fire_rate: draft.text,
                    expected_round: this.gameStatus.current_round,
                    expected_generation: this.robotDynamicGeneration
                }, (error, reply) => {
                    if (this.teamFireRateEdits[index] !== draft) {
                        return;
                    }
                    draft.pending = false;
                    if (error || !reply?.ok) {
                        draft.error = error ? '保存超时，请核对射速后重试' : reply?.error || '射速未保存';
                        return;
                    }
                    this.$delete(this.teamFireRateEdits, index);
                });
            },
            triggerOverpower(index) {
                sendLimitSample(this, index, { power: demoPowerW });
            },
            setDetail(index, options = {}) {
                this.sendCommand('set_robot_detail', {
                    robot_id: index,
                    level: this.globalUnitStatus.robot_level[index],
                    heat: this.globalUnitStatus.robot_heat[index],
                    hold_heat: Boolean(options.holdHeat),
                    power: this.globalUnitStatus.robot_power[index],
                    bullets: this.globalUnitStatus.robot_bullets[index]
                });
            }
        }
    };
};
