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
                baseAttackFeedback: '',
                baseAttackEventGeneration: null,
                baseArmorFeedback: '',
                outpostTeam: 'red',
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
                return compatibleValue(this.globalUnitStatus, team, 'base_health');
            },
            getBaseStatus(team) {
                return Number(compatibleValue(this.globalUnitStatus, team, 'base_status'));
            },
            getBaseShield(team) {
                return Number(compatibleValue(this.globalUnitStatus, team, 'base_shield'));
            },
            getOutpostHp(team) {
                return compatibleValue(this.globalUnitStatus, team, 'outpost_health');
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
            setBaseProtocolState(team, overrides = {}) {
                this.submitEvent({
                    command: 'set_base_protocol_state',
                    team,
                    expected_robot_id: this.currentRobotId,
                    ...overrides
                }, 'baseArmorFeedback', reply => armorResult[reply.outcome]);
            },
            submitOutpostHp(command, fields) {
                this.submitEvent({ command, team: this.outpostTeam, ...fields }, 'outpostHealthFeedback',
                    reply => reply.destroyed ? '血量已归零，已提交事件 2' : '血量已设置，未触发事件');
            },
            changeOutpostTeam() {
                this.outpostHealthFeedback = '';
                this.outpostStatusFeedback = '';
                this.outpostStatusForm.status = this.getOutpostStatus(this.outpostTeam);
            },
            setOutpostStatus(command, status) {
                this.submitEvent({ command, status, team: this.outpostTeam, expected_robot_id: this.currentRobotId },
                    'outpostStatusFeedback', reply => outpostResult[reply.outcome]);
            }
        },
        computed: {
            baseHealthAvailable() {
                return this.globalUnitStatus.base_max_health > 0 && this.getBaseHp(this.baseTeam) != null;
            }
        },
        watch: {
            baseTeam(newTeam) {
                this.baseAttackFeedback = '';
                this.baseArmorFeedback = '';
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
