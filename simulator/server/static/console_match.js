// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleMatch = function (socket) {
    const clockTimeoutMs = 5000;
    const stageNames = {
        0: '未开始比赛',
        1: '准备阶段',
        2: '十五秒裁判系统自检阶段',
        3: '五秒倒计时',
        4: '比赛中',
        5: '比赛结算中'
    };

    // 编辑期间还能收到周期快照。只清除与本次提交相同的值，保留后来输入。
    function clearSaved(vm, drafts, edits, saved) {
        for (const [key, value] of Object.entries(saved)) {
            if (drafts[key] === value) {
                vm.$delete(edits, key);
            }
        }
    }

    function generationMatches(vm, command, generation) {
        switch (command) {
            case 'set_base_game_status':
                return generation === vm.runeScenario.generation;
            case 'set_settlement_totals':
                return generation === vm.settlementGeneration;
            default:
                return true;
        }
    }

    return {
        data() {
            return {
                baseGameForm: { current_stage: 0, stage_countdown_sec: 300, stage_elapsed_sec: 0, is_paused: true },
                baseGameEdits: {},
                gameStatusReady: false,
                gameStatus: {
                    current_round: 1,
                    total_rounds: 3,
                    current_stage: 0,
                    stage_countdown_sec: 0,
                    red_score: 0,
                    blue_score: 0,
                    is_paused: false
                },
                matchForm: {
                    current_round: 1,
                    total_rounds: 3
                },
                isEditingMatchForm: false,
                lastGameResult: {
                    winner: 0,
                    winner_label: '未结算',
                    reason: '',
                    red_score: 0,
                    blue_score: 0
                },
                settlementFields: [
                    { key: 'total_CP_red', id: 'settlement-red-control', label: '红方累计控制度' },
                    { key: 'total_CP_blue', id: 'settlement-blue-control', label: '蓝方累计控制度' },
                    { key: 'total_damage_red', id: 'settlement-red-damage', label: '红方全队攻击伤害' },
                    { key: 'total_damage_blue', id: 'settlement-blue-damage', label: '蓝方全队攻击伤害' }
                ],
                settlementEdits: {},
                settlementGeneration: null,
                settlementError: ''
            };
        },
        methods: {
            applyBaseGameStatus() {
                const keys = Object.keys(this.baseGameEdits);
                if (!keys.length || !this.runeScenarioReady) {
                    return;
                }
                const saved = Object.fromEntries(keys.map(key => [key, this.baseGameForm[key]]));
                const fields = { ...saved, expected_generation: this.runeScenario.generation };
                this.sendGameStatusCommand('set_base_game_status', fields, () => {
                    clearSaved(this, this.baseGameForm, this.baseGameEdits, saved);
                    this.syncGameStatusEdits();
                });
            },
            syncGameStatusEdits() {
                for (const key of Object.keys(this.baseGameForm)) {
                    if (!this.baseGameEdits[key]) {
                        this.baseGameForm[key] = this.gameStatus[key];
                    }
                }
            },
            sendGameStatusCommand(command, fields = {}, onSaved = null, errorKey = 'baseInputError') {
                if (!this.gameStatusReady || !socket.connected) {
                    return;
                }
                const round = this.gameStatus.current_round;
                const connection = socket.id;
                const packet = { command, ...fields, expected_round: round };
                this[errorKey] = '';
                const receive = reply => {
                    if (socket.id !== connection || this.gameStatus.current_round !== round) {
                        return;
                    }
                    if (!generationMatches(this, command, packet.expected_generation)) {
                        return;
                    }
                    if (!reply?.ok) {
                        this[errorKey] = reply?.error || '比赛状态未应用';
                        return;
                    }
                    onSaved?.();
                };
                // 时间修改不能积压到重连之后。保留其他指令的原有应答方式。
                if (command === 'set_base_game_status') {
                    socket.volatile.timeout(clockTimeoutMs).emit('referee_command', packet, (error, reply) =>
                        receive(error ? { error: '未收到回执，请核对比赛时间' } : reply));
                    return;
                }
                socket.emit('referee_command', packet, receive);
            },
            getWinnerSummary() {
                const redScore = Number(this.gameStatus.red_score ?? 0);
                const blueScore = Number(this.gameStatus.blue_score ?? 0);
                if (redScore > blueScore) {
                    return '红方领先';
                }
                if (blueScore > redScore) {
                    return '蓝方领先';
                }
                const winner = Number(this.lastGameResult.winner ?? 0);
                if (winner === 1) {
                    return '最近结算红方胜';
                }
                if (winner === 2) {
                    return '最近结算蓝方胜';
                }
                return '当前平局';
            },
            applySettlementTotals() {
                const payload = { ...this.settlementEdits };
                const fields = { ...payload, expected_generation: this.settlementGeneration };
                this.sendGameStatusCommand('set_settlement_totals', fields, () => {
                    clearSaved(this, this.settlementEdits, this.settlementEdits, payload);
                }, 'settlementError');
            },
            applyRoundConfig() {
                this.sendCommand('set_round_config', {
                    current_round: Number(this.matchForm.current_round),
                    total_rounds: Number(this.matchForm.total_rounds)
                });
            },
            setMatchStage(stage, countdownSec = null) {
                const payload = { stage: Number(stage) };
                if (countdownSec !== null) {
                    payload.countdown_sec = Number(countdownSec);
                }
                this.sendCommand('set_match_stage', payload);
            },
            applyScore(team) {
                const key = team === 'blue' ? 'blue_score' : 'red_score';
                this.sendCommand('set_score', { team, score: this.controlValues[key] });
            },
            adjustScore(team, delta) {
                this.sendCommand('adjust_score', { team, delta });
            },
            getStageName(stage) {
                return stageNames[stage] || '未知阶段';
            }
        }
    };
};
