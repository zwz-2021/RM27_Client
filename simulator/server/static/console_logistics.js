// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleLogistics = function (socket) {
    const maxEconomy = 0xffffffff;
    const teamKey = team => team === 'blue' ? 'blue' : 'red';

    function currentEconomy(vm, team) {
        return Number(vm.controlValues[teamKey(team) + '_economy']);
    }

    const saveTimeoutMs = 5000;

    return {
        data() {
            return {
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
                },
                logisticsDrafts: { red: {}, blue: {} },
                logisticsBusy: { red: false, blue: false },
                logisticsFeedback: { red: '', blue: '' }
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
            resetLogisticsDrafts(feedback = '') {
                this.logisticsDrafts = { red: {}, blue: {} };
                this.logisticsBusy = { red: false, blue: false };
                this.logisticsFeedback = { red: feedback, blue: feedback };
            },
            logisticsValue(team, field) {
                return this.logisticsDrafts[team][field] ?? this.globalLogisticsStatus[`${team}_${field}`];
            },
            editLogistics(team, field, value) {
                // 累计值用十进制原文，空伤害表示省略，不能被 Number 转为零。
                const keepText = field === 'total_economy_obtained' || field === 'total_damage';
                const number = keepText ? NaN : Number(value);
                const draft = Number.isFinite(number) ? number : value;
                this.$set(this.logisticsDrafts[team], field, draft);
                this.logisticsFeedback[team] = '';
            },
            setLogisticsProtocolState(team) {
                const draft = this.logisticsDrafts[team];
                if (!this.connected || this.logisticsBusy[team] || !Object.keys(draft).length) {
                    return;
                }
                this.logisticsBusy[team] = true;
                this.logisticsFeedback[team] = '正在保存…';
                socket.timeout(saveTimeoutMs).emit('referee_command', {
                    command: 'set_logistics_protocol_state',
                    team,
                    ...draft,
                    expected_round: this.gameStatus.current_round,
                    expected_generation: this.settlementGeneration
                }, (error, reply) => {
                    if (draft !== this.logisticsDrafts[team]) {
                        return;
                    }
                    this.logisticsBusy[team] = false;
                    if (error || !reply) {
                        this.logisticsFeedback[team] = '保存超时，请检查连接后重试';
                        return;
                    }
                    this.logisticsDrafts[team] = {};
                    this.logisticsFeedback[team] = reply.ok
                        ? '已保存，按 1 Hz 周期发布'
                        : reply.error || '协议字段保存失败';
                });
            }
        }
    };
};
