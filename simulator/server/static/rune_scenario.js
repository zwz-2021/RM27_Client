// Local console only. The server owns all balances, phase changes and deadlines.
window.runeScenarioEditor = function (socket) {
    'use strict';

    return {
        data() {
            return {
                runeScenario: { active: false },
                runeScenarioPending: null,
                runeScenarioError: ''
            };
        },
        computed: {
            runeScenarioReady() {
                return this.connected && Boolean(this.runeScenario.generation);
            },
            runeManualEnabled() {
                return this.runeScenarioReady && !this.runeScenario.active && !this.runeScenarioPending;
            },
            runeBeginBlocked() {
                if (!this.runeScenarioReady) return '等待模拟器同步';
                if (this.simulationIsActive) return '请先停止一键赛事演示';
                if (![0, 1, 2, 3].includes(this.gameStatus.current_stage)) return '仅赛前可开启，请在下一局开始前操作';
                if (Object.values(this.refereeInfoByTeam).some(info => info?.result_pending)) {
                    return '请先补发机关激活通知';
                }
                return '';
            },
            runeScenarioSides() {
                const scene = this.runeScenario;
                return ['red', 'blue'].map(team => {
                    const raw = scene.remaining?.[team];
                    const count = Number.isInteger(raw) && raw >= 0 && raw <= (scene.rune_type === 1 ? 2 : 3);
                    const known = this.runeScenarioReady && [1, 2].includes(scene.rune_type);
                    const status = known ? this.refereeInfoByTeam[team]?.rune_status : null;
                    return {
                        team, name: team === 'red' ? '红方' : '蓝方',
                        status: [1, 2, 3].includes(status) ? status : null,
                        remaining: known && count ? raw : null,
                        available: status === 1 && count && raw > 0
                    };
                });
            }
        },
        methods: {
            syncRuneScenario(data) {
                const scene = data?.runeScenario;
                const valid = typeof scene?.active === 'boolean' && typeof scene.generation === 'string'
                    && scene.generation && Number.isInteger(data.gameStatus?.current_round)
                    && data.gameStatus.current_round > 0 && data.refereeInfoByTeam;
                const previous = this.runeScenario;
                if (valid && scene.generation !== previous.generation) {
                    // A previous clock draft must not rewind or end the new battle.
                    this.baseGameEdits = {};
                    this.syncGameStatusEdits();
                }
                if (!valid || scene.generation !== previous.generation || scene.rune_type !== previous.rune_type) {
                    this.runeScenarioPending = null;
                    this.runeScenarioError = '';
                    this.runeEditRevision++;
                    this.isEditingRuneMetrics = false;
                    this.runeFinishFeedback = '';
                }
                // Keep the panel selected offline, with no actionable state.
                this.runeScenario = valid ? scene : { active: previous.active };
            },
            beginRuneScenario() {
                if (this.runeBeginBlocked || this.controlEventBusy || !this.runeManualEnabled) return;
                if (this.isEditingRuneMetrics) {
                    this.finishEditRuneMetrics(null, true);
                    return;
                }
                this.sendRuneScenario('begin');
            },
            sendRuneScenario(action, team) {
                const scene = this.runeScenario;
                if (!socket.connected || !this.runeScenarioReady || this.runeScenarioPending) return;
                if (action === 'begin' && (scene.active || this.runeBeginBlocked || this.controlEventBusy)) return;
                if (action !== 'begin' && !scene.active) return;
                const request = {
                    command: 'rune_scenario', action,
                    expected_round: this.gameStatus.current_round,
                    expected_generation: scene.generation
                };
                if (action === 'start') {
                    if (!this.runeScenarioSides.some(side => side.team === team && side.available)) return;
                    Object.assign(request, { team, rune_type: scene.rune_type });
                }
                const connection = socket.id;
                this.runeScenarioPending = Object.freeze(request);
                this.runeScenarioError = '';
                socket.volatile.timeout(5000).emit('referee_command', request, (error, reply) => {
                    if (this.runeScenarioPending !== request || socket.id !== connection) return;
                    this.runeScenarioPending = null;
                    if (this.gameStatus.current_round !== request.expected_round ||
                        this.runeScenario.generation !== request.expected_generation) return;
                    if (error || !reply?.ok) {
                        this.runeScenarioError = error ? '未收到回执，请先核对当前场景' : reply?.error || '机关场景操作失败';
                    }
                });
            }
        }
    };
};
