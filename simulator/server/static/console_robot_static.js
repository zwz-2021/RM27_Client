// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleRobotStatic = function (socket) {
    const saveTimeoutMs = 5000;

    function formState(state, selectedId) {
        const robotId = Number(state.robot_id ?? selectedId ?? 1);
        return {
            connection_state: Number(state.connection_state ?? 1),
            field_state: Number(state.field_state ?? 0),
            alive_state: Number(state.alive_state ?? 1),
            robot_id: robotId,
            robot_type: Number(state.robot_type ?? (robotId % 100)),
            performance_system_shooter: Number(state.performance_system_shooter ?? 1),
            performance_system_chassis: Number(state.performance_system_chassis ?? 1),
            level: Number(state.level ?? 1)
        };
    }

    return {
        data() {
            return {
                robotStaticStatus: formState({}, 1),
                robotStaticStatusForm: formState({}, 1),
                robotStaticStatusDirty: false,
                robotStaticLimits: [
                    { key: 'max_health', label: '血量上限（点）', id: 'robot-static-max-health' },
                    { key: 'max_heat', label: '热量上限', id: 'robot-static-max-heat' },
                    { key: 'heat_cooldown_rate', label: '每秒冷却', id: 'robot-static-heat-cooldown-rate', float: true },
                    { key: 'max_power', label: '最大功率（W）', id: 'robot-static-max-power' },
                    { key: 'max_buffer_energy', label: '最大缓冲能量（J）', id: 'robot-static-max-buffer-energy' },
                    { key: 'max_chassis_energy', label: '最大底盘能量', id: 'robot-static-max-chassis-energy' }
                ],
                robotLimitDrafts: {},
                robotStaticFeedback: '',
                robotStaticBusy: false,
                isSyncingRobotStaticStatusForm: false
            };
        },
        methods: {
            syncRobotStaticStatusFormFromState(state = {}) {
                this.isSyncingRobotStaticStatusForm = true;
                this.robotStaticStatusForm = { ...this.robotStaticStatusForm, ...formState(state, this.currentRobotId) };
                // 等深度监听处理完本轮赋值后再放开用户编辑标记。
                this.$nextTick(() => {
                    this.isSyncingRobotStaticStatusForm = false;
                });
            },
            isRobotStaticStatusFormEqual(state = {}) {
                return Object.entries(formState(state, this.currentRobotId))
                    .every(([key, value]) => value === Number(this.robotStaticStatusForm[key]));
            },
            resetStaticDraft(feedback = '') {
                this.robotStaticStatusDirty = false;
                this.robotLimitDrafts = {};
                this.robotStaticBusy = false;
                this.robotStaticFeedback = feedback;
            },
            robotStaticValue(key) {
                const value = this.robotStaticStatus[key];
                return key === 'heat_cooldown_rate' ? this.float32Value(value) : value;
            },
            // 先保留输入原文，提交时才决定省略或发送零。
            editRobotStaticStatusField(key, value) {
                this.$set(this.robotLimitDrafts, key, value);
                this.robotStaticFeedback = '';
            },
            sendRobotStaticStatus() {
                if (!this.staticFormReady) {
                    return;
                }
                const edits = { ...this.robotLimitDrafts };
                const { error, fields } = this.parseStatusFields(this.robotStaticLimits, edits, true);
                if (error) {
                    this.robotStaticFeedback = error;
                    return;
                }
                if (this.robotStaticStatusDirty) {
                    for (const [key, value] of Object.entries(this.robotStaticStatusForm)) {
                        if (value !== this.robotStaticStatus[key]) {
                            fields[key] = this.toNonNegativeInt(value);
                        }
                    }
                }
                if (!Object.keys(fields).length) {
                    return;
                }
                const connection = socket.id;
                const generation = this.injuryFormGeneration;
                const { robot_id, robot_type } = this.robotStaticStatus;
                const request = {
                    command: 'send_robot_static_status',
                    ...fields,
                    robot_id,
                    robot_type,
                    expected_round: this.gameStatus.current_round,
                    expected_generation: generation
                };
                this.robotStaticBusy = true;
                this.robotStaticFeedback = '正在保存…';
                socket.volatile.timeout(saveTimeoutMs).emit('referee_command', request, (timeout, reply) => {
                    if (connection !== socket.id || robot_id !== this.currentRobotId || generation !== this.injuryFormGeneration) {
                        return;
                    }
                    this.robotStaticBusy = false;
                    if (timeout || !reply?.ok) {
                        this.robotStaticFeedback = timeout ? '保存超时，请检查连接后重试' : reply?.error || '静态状态未保存';
                        return;
                    }
                    this.robotLimitDrafts = {};
                    this.robotStaticFeedback = '已保存，按 1 Hz 发布';
                });
            }
        },
        computed: {
            staticFormReady() {
                return this.connected && !this.robotStaticBusy && this.injuryFormGeneration != null
                    && this.robotStaticStatus.robot_id === this.currentRobotId;
            }
        },
        watch: {
            robotStaticStatusForm: {
                handler() {
                    if (!this.isSyncingRobotStaticStatusForm) {
                        this.robotStaticStatusDirty = true;
                    }
                },
                deep: true
            }
        }
    };
};
