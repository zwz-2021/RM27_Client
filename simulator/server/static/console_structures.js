// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleStructures = function () {
    function teamValue(status, team, field) {
        const prefix = team === 'blue' ? 'blue' : 'red';
        return status[prefix + '_' + field];
    }

    // 只有兼容旧服务的读数才回退到单值，显式的零始终有效。
    function compatibleValue(status, team, field) {
        return teamValue(status, team, field) ?? status[field] ?? 0;
    }

    function syncShield(vm, team) {
        if (!vm.isEditingBaseShieldForm) {
            vm.baseShieldForm.shield = vm.getBaseShield(team);
        }
    }

    const attackResult = {
        published: '已提交己方基地遭到攻击通知（事件 11）',
        enemy_team: '对方基地，本席无受击通知',
        cooldown: '基地遭到攻击通知冷却中，本次未触发事件',
        unchanged: '基地血量已设置，未触发事件',
        health_only: '基地血量已设置，MQTT 未启动'
    };

    const armorResult = {
        published: '对方基地护甲已展开，已提交事件 13',
        own_team: '己方基地护甲已展开，本席无展开通知',
        already_open: '护甲已处于展开状态，本次未触发事件',
        updated: '基地模拟状态已设置，未触发事件'
    };

    const outpostResult = {
        published: '对方前哨站已停转，已提交事件 12',
        own_team: '己方前哨站已停转，本席无停转通知',
        already_stopped: '已处于停转状态，本次未触发事件',
        updated: '前哨站状态已设置'
    };

    return {
        data() {
            return {
                baseTeam: 'red',
                baseControlFeedback: '',
                baseArmorFeedback: '',
                baseAttackFeedback: '',
                baseAttackEventGeneration: null,
                outpostTeam: 'red',
                outpostHealthGeneration: null,
                outpostControlLabels: {
                    red_full: '红方完全控制',
                    red_temporary: '红方临时控制',
                    blue_temporary: '蓝方临时控制',
                    blue_full: '蓝方完全控制'
                },
                outpostControlFeedback: '',
                outpostHealthFeedback: '',
                outpostStatusFeedback: '',
                outpostStatusForm: {
                    status: 1
                },
                isEditingOutpostStatusForm: false,
                baseShieldForm: {
                    shield: 0
                },
                isEditingBaseShieldForm: false
            };
        },
        methods: {
            getBaseHp(team) {
                return this.globalUnitStatus[`${team}_base_health`];
            },
            getBaseStatus(team) {
                const value = teamValue(this.globalUnitStatus, team, 'base_status');
                if (value == null) {
                    return '—';
                }
                const names = ['有 100% 防御增益', '无 100% 防御增益，护甲未展开', '无 100% 防御增益，护甲展开'];
                return names[value] == null ? '未知值 ' + value : value + ' · ' + names[value];
            },
            baseControlText(team, value = this.globalUnitStatus[team + '_base_control']) {
                if (value == null) {
                    return '—';
                }
                if (value === 1) {
                    return team === 'red' ? '红方完全控制' : '蓝方完全控制';
                }
                if (value === 2) {
                    return team === 'red' ? '蓝方临时控制' : '红方临时控制';
                }
                return '未知值 ' + value;
            },
            getBaseShield(team) {
                return Number(compatibleValue(this.globalUnitStatus, team, 'base_shield'));
            },
            getOutpostHp(team) {
                return teamValue(this.globalUnitStatus, team, 'outpost_health') ?? null;
            },
            outpostControlText(team) {
                const value = this.globalUnitStatus[team + '_outpost_control'];
                if (value == null) {
                    return '—';
                }
                return Object.hasOwn(this.outpostControlLabels, value) ? this.outpostControlLabels[value] : '未知值 ' + value;
            },
            getOutpostStatus(team) {
                return Number(compatibleValue(this.globalUnitStatus, team, 'outpost_status'));
            },
            submitBaseAttack(command, fields = {}) {
                if (this.baseAttackEventGeneration == null) {
                    return;
                }
                this.submitEvent({
                    command, team: this.baseTeam, ...fields,
                    expected_robot_id: this.currentRobotId,
                    expected_generation: this.baseAttackEventGeneration
                }, 'baseAttackFeedback', reply => attackResult[reply.outcome]);
            },
            setBaseControl(control) {
                if (this.baseAttackEventGeneration == null) {
                    return;
                }
                this.submitEvent({
                    command: control === null ? 'clear_base_control' : 'set_base_control',
                    team: this.baseTeam, control,
                    expected_robot_id: this.currentRobotId,
                    expected_generation: this.baseAttackEventGeneration
                }, 'baseControlFeedback', control === null ? '已省略阵地状态' : '基地阵地已设置，未触发事件');
            },
            setBaseProtocolState(team, overrides = {}) {
                if (this.baseAttackEventGeneration == null) {
                    return;
                }
                this.submitEvent({
                    command: 'set_base_protocol_state',
                    team,
                    expected_robot_id: this.currentRobotId,
                    expected_generation: this.baseAttackEventGeneration,
                    ...overrides
                }, 'baseArmorFeedback', reply => armorResult[reply.outcome]);
            },
            submitOutpostHp(command, fields) {
                if (!this.outpostHealthAvailable) {
                    return;
                }
                this.submitEvent({ command, team: this.outpostTeam, ...fields,
                    expected_generation: this.outpostHealthGeneration
                }, 'outpostHealthFeedback', reply => reply.destroyed
                    ? '血量已归零，已提交事件 2' : '血量已设置，未触发事件');
            },
            changeOutpostTeam() {
                this.outpostHealthFeedback = '';
                this.outpostControlFeedback = '';
                this.outpostStatusFeedback = '';
                this.outpostStatusForm.status = this.getOutpostStatus(this.outpostTeam);
            },
            setOutpostControl(control) {
                if (this.outpostHealthGeneration == null) {
                    return;
                }
                this.submitEvent({
                    command: control === null ? 'clear_outpost_control' : 'set_outpost_control',
                    team: this.outpostTeam, control,
                    expected_robot_id: this.currentRobotId,
                    expected_generation: this.outpostHealthGeneration
                }, 'outpostControlFeedback', control === null ? '已省略阵地状态' : '前哨阵地已设置，未触发事件');
            },
            setOutpostStatus(command, status) {
                this.submitEvent({ command, status, team: this.outpostTeam, expected_robot_id: this.currentRobotId },
                    'outpostStatusFeedback', reply => outpostResult[reply.outcome]);
            }
        },
        computed: {
            outpostHealthAvailable() {
                return this.connected && this.outpostHealthGeneration != null &&
                    this.globalUnitStatus.outpost_max_health > 0 && this.getOutpostHp(this.outpostTeam) != null;
            },
            baseHealthAvailable() {
                return this.globalUnitStatus.base_max_health > 0 && this.getBaseHp(this.baseTeam) != null;
            }
        },
        watch: {
            baseTeam(newTeam) {
                this.baseControlFeedback = '';
                this.baseArmorFeedback = '';
                this.baseAttackFeedback = '';
                syncShield(this, newTeam);
            },
            'globalUnitStatus': {
                handler() {
                    syncShield(this, this.baseTeam);
                },
                deep: true
            }
        }
    };
};
