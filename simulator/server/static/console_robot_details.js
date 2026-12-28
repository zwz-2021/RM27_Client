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

    const detailKeys = ['robot_health', 'robot_level', 'robot_power'];
    const structureKeys = [
        'outpost_max_health', 'red_outpost_control', 'blue_outpost_control',
        'red_outpost_health', 'blue_outpost_health', 'red_base_control',
        'blue_base_control', 'red_base_status', 'blue_base_status',
        'base_max_health', 'red_base_health', 'blue_base_health'
    ];

    return {
        data() {
            return {
                editingRobotDetailIndices: [],
                teamFireRateEdits: {},
                teamCountErrorIndex: null,
                teamCountEdits: {},
                teamHeatEdits: {}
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
                // 结构字段缺项表示当前未知，不延续上一帧。
                for (const key of structureKeys) {
                    merged[key] = incomingStatus[key] ?? null;
                }
                for (const key of detailKeys) {
                    preserveEdits(this, merged, key);
                }
                return merged;
            },
            isGlobalBulletRobot(robotId) {
                return [1, 3, 4, 7, 101, 103, 104, 107].includes(Number(robotId));
            },
            setBasicRobotField(index, key, input) {
                // 只提交当前单元格，避免覆盖其他网页在本行修改的值。
                if (!input.value || !input.reportValidity()) {
                    return;
                }
                this.saveTeamValue(index, key, input.valueAsNumber);
            },
            teamCountValue(index) {
                if (!this.connected || this.robotDynamicGeneration == null) {
                    return '';
                }
                return this.teamCountEdits[index] ?? this.globalUnitStatus.robot_bullets[index];
            },
            editTeamCount(index, text) {
                this.teamCountErrorIndex = null;
                this.$set(this.teamCountEdits, index, text);
            },
            saveTeamCount(index) {
                const text = this.teamCountEdits[index];
                if (text === undefined) {
                    return;
                }
                this.$delete(this.teamCountEdits, index);
                if (!this.connected || this.robotDynamicGeneration == null) {
                    return;
                }
                const value = Number(text);
                if (!/^-?[0-9]+$/.test(text) || value < -2147483648 || value > 2147483647) {
                    this.teamCountErrorIndex = index;
                    return;
                }
                this.saveTeamValue(index, 'bullets', value);
            },
            saveTeamValue(index, key, value) {
                if (!this.connected || this.robotDynamicGeneration == null) {
                    return;
                }
                // 每次只发本格。切席或换局后由同一版本校验拒绝旧页面和旧回执。
                this.sendGameStatusCommand('set_basic_robot_values', {
                    robot_index: index, [key]: value, expected_generation: this.robotDynamicGeneration
                });
            },
            saveTeamHeat(index) {
                const heat = this.teamHeatEdits[index];
                if (heat === undefined) {
                    return;
                }
                this.$delete(this.teamHeatEdits, index);
                if (!this.connected || this.robotDynamicGeneration == null) {
                    return;
                }
                if (heat === '') {
                    this.baseInputError = '全队热量需要数值。要省略当前热量，请在动态状态中留空。';
                    return;
                }
                this.saveTeamValue(index, 'heat', heat);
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
                    power: this.globalUnitStatus.robot_power[index]
                });
            }
        }
    };
};
