// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.robotIdentity = (() => {
    // P-003 与附录二按同一套角色号解释红蓝两方。
    const names = [null, '重装', '保留位', '步兵', '步兵', '步兵', '空中', '哨兵', '飞镖', '雷达', '基地', '前哨'];

    function typeForId(id) {
        if (!Number.isInteger(id)) {
            return null;
        }
        if (id >= 1 && id <= 11) {
            return id;
        }
        if (id >= 101 && id <= 111) {
            return id - 100;
        }
        return null;
    }

    return { typeForId, names };
})();

window.consoleRobotStatic = function (socket) {
    const { typeForId: robotTypeForId, names: robotRoles } = window.robotIdentity;
    const saveTimeoutMs = 5000;

    return {
        data() {
            return {
                robotStaticStateFields: [
                    { key: 'connection_state', id: 'robot-static-connection-state', label: '机器人连接状态', values: ['未连接', '已连接'] },
                    { key: 'field_state', id: 'robot-static-field-state', label: '上场状态', values: ['已上场', '未上场'] },
                    { key: 'alive_state', id: 'robot-static-alive-state', label: '存活状态', values: ['未知', '存活', '战亡'] },
                    { key: 'performance_system_shooter', id: 'robot-static-performance-system-shooter', label: '发射性能', values: { 1: '冷却优先', 2: '爆发优先' } },
                    { key: 'performance_system_chassis', id: 'robot-static-performance-system-chassis', label: '底盘性能', values: { 1: '血量优先', 2: '功率优先' } },
                    { key: 'level', id: 'robot-static-level', label: '当前等级' },
                    { key: 'max_health', id: 'robot-static-max-health', label: '血量上限（点）' },
                    { key: 'max_heat', id: 'robot-static-max-heat', label: '热量上限' },
                    { key: 'heat_cooldown_rate', id: 'robot-static-heat-cooldown-rate', label: '每秒冷却', float: true },
                    { key: 'max_power', id: 'robot-static-max-power', label: '最大功率（W）' },
                    { key: 'max_buffer_energy', id: 'robot-static-max-buffer-energy', label: '最大缓冲能量（J）' },
                    { key: 'max_chassis_energy', id: 'robot-static-max-chassis-energy', label: '最大底盘能量' }
                ],
                robotStaticStatus: {},
                robotStaticStatusEdits: {},
                robotStaticStatusGeneration: null,
                robotStaticStatusBusy: false,
                robotStaticStatusFeedback: ''
            };
        },
        methods: {
            resetRobotStaticStatusEdits(feedback = '') {
                this.robotStaticStatusEdits = {};
                this.robotStaticStatusBusy = false;
                this.robotStaticStatusFeedback = feedback;
            },
            robotStaticValue(key) {
                const value = this.robotStaticStatus[key];
                return key === 'heat_cooldown_rate' ? this.float32Value(value) : value;
            },
            robotStaticStatusInput(key) {
                return this.robotStaticStatusEdits[key] ?? this.robotStaticValue(key) ?? '';
            },
            // 先保留输入原文，提交时才决定省略或发送零。
            editRobotStaticStatusField(key, value) {
                this.$set(this.robotStaticStatusEdits, key, value);
                this.robotStaticStatusFeedback = '';
            },
            robotStaticStateDisplay(field) {
                const value = this.robotStaticValue(field.key);
                if (value == null) {
                    return '—';
                }
                return field.values ? `${field.values[value] ?? '未知'}（${value}）` : String(value);
            },
            sendRobotStaticStatus() {
                if (!this.canSendRobotStaticStatus) {
                    return;
                }
                const edits = { ...this.robotStaticStatusEdits };
                const { error, fields } = this.parseStatusFields(this.robotStaticStateFields, edits, true);
                if (error) {
                    this.robotStaticStatusFeedback = error;
                    return;
                }
                const connection = socket.id;
                const generation = this.robotStaticStatusGeneration;
                const { robot_id, robot_type } = this.robotStaticStatus;
                const request = {
                    command: 'send_robot_static_status',
                    ...fields,
                    robot_id,
                    robot_type,
                    expected_round: this.gameStatus.current_round,
                    expected_generation: generation
                };
                this.robotStaticStatusBusy = true;
                this.robotStaticStatusFeedback = '正在保存…';
                socket.volatile.timeout(saveTimeoutMs).emit('referee_command', request, (timeout, reply) => {
                    if (connection !== socket.id || robot_id !== this.currentRobotId || generation !== this.robotStaticStatusGeneration) {
                        return;
                    }
                    this.robotStaticStatusBusy = false;
                    if (timeout || !reply?.ok) {
                        this.robotStaticStatusFeedback = timeout ? '保存超时，请检查连接后重试' : reply?.error || '静态状态未保存';
                        return;
                    }
                    for (const [key, value] of Object.entries(edits)) {
                        if (this.robotStaticStatusEdits[key] === value) {
                            this.$delete(this.robotStaticStatusEdits, key);
                        }
                    }
                    this.robotStaticStatusFeedback = '已保存，按 1 Hz 发布';
                });
            }
        },
        computed: {
            staticIdentity() {
                const { robot_id: robotId, robot_type: robotType } = this.robotStaticStatus;
                const typeFromId = robotTypeForId(robotId);
                const role = robotRoles[typeFromId ?? robotType];
                return {
                    robotId: robotId ?? '—',
                    robotType: robotType ?? '—',
                    role: role ?? '未知',
                    fromType: typeFromId === null && Boolean(role),
                    typeMismatch: typeFromId !== null && robotType != null && robotType !== typeFromId
                };
            },
            canSendRobotStaticStatus() {
                const { robot_id: robotId, robot_type: robotType } = this.robotStaticStatus;
                return this.connected && this.gameStatusReady && !this.robotStaticStatusBusy
                    && this.robotStaticStatusGeneration != null && Object.keys(this.robotStaticStatusEdits).length > 0
                    && robotId === this.currentRobotId && robotType === robotTypeForId(robotId);
            }
        }
    };
};
