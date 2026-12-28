// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleRobotDynamic = function (socket) {
    const saveTimeoutMs = 5000;

    return {
        data() {
            return {
                robotDynamicFields: [
                    { key: 'current_health', label: '当前血量', optional: true },
                    { key: 'current_heat', label: '当前热量', optional: true, float: true },
                    { key: 'last_projectile_fire_rate', label: '上一次弹丸射速', optional: true, float: true },
                    { key: 'current_buffer_energy', label: '当前缓冲能量（J）', optional: true },
                    { key: 'current_experience', label: '当前经验值', optional: true },
                    { key: 'experience_for_upgrade', label: '距下级仍需经验', optional: true },
                    { key: 'total_projectiles_fired', label: '累计已发弹量', optional: true },
                    { key: 'remaining_ammo', label: '剩余允许发弹量', optional: true },
                    { key: 'is_out_of_combat', label: '是否处于脱战状态', boolean: true, optional: true },
                    { key: 'out_of_combat_countdown', label: '脱战倒计时（秒）', optional: true },
                    { key: 'can_remote_heal', label: '是否可以远程回血', boolean: true, optional: true },
                    { key: 'can_remote_ammo', label: '是否可以远程补弹', boolean: true, optional: true }
                ],
                robotDynamicStatus: {},
                robotDynamicEdits: {},
                robotDynamicGeneration: null,
                robotDynamicBusy: false,
                robotDynamicFeedback: ''
            };
        },
        methods: {
            resetDynamicEdits(feedback = '') {
                this.robotDynamicEdits = {};
                this.teamFireRateEdits = {};
                this.teamCountErrorIndex = null;
                this.teamCountEdits = {};
                this.teamHeatEdits = {};
                this.robotDynamicBusy = false;
                this.robotDynamicFeedback = feedback;
            },
            dynamicFieldId(key) {
                return 'robot-' + key.replaceAll('_', '-');
            },
            dynamicInput(key) {
                const saved = this.robotDynamicStatus[key];
                const field = this.robotDynamicFields.find(item => item.key === key);
                const value = field?.float ? this.float32Value(saved) : typeof saved === 'boolean' ? Number(saved) : saved;
                return this.robotDynamicEdits[key] ?? value ?? '';
            },
            savedDynamicFlag(key) {
                const saved = this.robotDynamicStatus[key];
                return saved == null ? '—' : (saved ? '是' : '否');
            },
            editDynamicField(key, value) {
                this.$set(this.robotDynamicEdits, key, value);
                this.robotDynamicFeedback = '';
            },
            sendRobotDynamicStatus() {
                if (!this.canSendRobotDynamicStatus) {
                    return;
                }
                const edits = { ...this.robotDynamicEdits };
                const { fields, error } = this.parseStatusFields(this.robotDynamicFields, edits);
                if (error) {
                    this.robotDynamicFeedback = error;
                    return;
                }
                const connection = socket.id;
                const request = {
                    command: 'send_robot_dynamic_status',
                    robot_id: this.statusRobotId,
                    expected_round: this.gameStatus.current_round,
                    expected_generation: this.robotDynamicGeneration,
                    ...fields
                };
                this.robotDynamicBusy = true;
                this.robotDynamicFeedback = '正在保存…';
                socket.volatile.timeout(saveTimeoutMs).emit('referee_command', request, (timeout, reply) => {
                    if (connection !== socket.id || request.robot_id !== this.currentRobotId
                            || request.expected_generation !== this.robotDynamicGeneration) {
                        return;
                    }
                    this.robotDynamicBusy = false;
                    if (timeout || !reply?.ok) {
                        this.robotDynamicFeedback = timeout ? '保存超时，请检查连接后重试' : reply?.error || '动态状态未保存';
                        return;
                    }
                    // 保存时用户仍可能继续输入，回执不覆盖后改的值。
                    for (const [key, text] of Object.entries(edits)) {
                        if (this.robotDynamicEdits[key] === text) {
                            this.$delete(this.robotDynamicEdits, key);
                        }
                    }
                    this.robotDynamicFeedback = '已保存，按 10 Hz 发布';
                });
            }
        },
        computed: {
            dynamicContextReady() {
                return this.connected && this.robotDynamicGeneration != null && this.statusRobotId === this.currentRobotId;
            },
            canSendRobotDynamicStatus() {
                return this.dynamicContextReady && !this.robotDynamicBusy && Object.keys(this.robotDynamicEdits).length > 0;
            }
        }
    };
};
