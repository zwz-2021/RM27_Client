// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleLogistics = function () {
    const maxEconomy = 0xffffffff;
    const teamKey = team => team === 'blue' ? 'blue' : 'red';

    function currentEconomy(vm, team) {
        return Number(vm.controlValues[teamKey(team) + '_economy']);
    }

    return {
        data() {
            return {
                isEditingGlobalLogisticsStatus: false,
                globalLogisticsStatus: {
                    red_economy: 550,
                    blue_economy: 550,
                    red_total_economy_obtained: '550',
                    blue_total_economy_obtained: '550',
                    red_total_damage: 0,
                    blue_total_damage: 0,
                    red_tech_level: 1,
                    blue_tech_level: 1,
                    red_encryption_level: 1,
                    blue_encryption_level: 1
                }
            };
        },
        methods: {
            applyEconomy(team) {
                this.sendCommand('set_economy', { team, economy: currentEconomy(this, team) });
            },
            adjustEconomy(team, delta) {
                const current = currentEconomy(this, team);
                // RM27 当前金币按 uint32 独立处理，不能用累计金币限制。
                const next = Math.max(0, Math.min(maxEconomy, current + delta));
                this.sendCommand('adjust_economy', { team, delta: next - current });
            },
            setLogisticsProtocolState(team) {
                const prefix = teamKey(team);
                const value = key => this.globalLogisticsStatus[prefix + '_' + key];
                this.sendCommand('set_logistics_protocol_state', {
                    team: prefix,
                    // 累计金币为 uint64，十进制字符串直达后端，避免 JavaScript 精度损失。
                    total_economy_obtained: String(value('total_economy_obtained') ?? '0'),
                    total_damage: Number(value('total_damage') ?? 0),
                    tech_level: Number(value('tech_level') ?? 0),
                    encryption_level: Number(value('encryption_level') ?? 0)
                });
            }
        }
    };
};
