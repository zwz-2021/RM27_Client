// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleRune = function (socket) {
    const battleStage = 4;
    const battleDurationSec = 420;
    const largeRuneStartSec = 180;
    const largeRuneType = 2;
    const statusNames = { 1: '未激活', 2: '正在激活', 3: '已激活' };
    const saveTimeoutMs = 5000;
    const runeControls = '.rune-inputs, .rune-actions, .rune-type-selector, .team-selector, #rune-scenario-begin';

    function emptyInfo() {
        return { rune_status: 1, activated_arms: 0, average_rings: 0, last_rune_activation: '' };
    }

    function changeActivation(vm, command, success) {
        if (!vm.runeManualEnabled) {
            return;
        }
        vm.isEditingRuneMetrics = false;
        vm.runeEditRevision++;
        const request = { command, team: vm.runeTeam, rune_type: Number(vm.runeType) };
        vm.submitEvent(request, 'runeFinishFeedback', success);
    }

    function finishText(reply, large) {
        // 大机关成绩已上报时可单独补发激活通知，不再重复报成绩。
        if (large && !reply.submitted_events.includes(3)) {
            return '已按原成绩补发事件 4';
        }
        return `已完成激活并提交事件 ${reply.submitted_events.join('、')}`;
    }

    return {
        data() {
            return {
                runeTeam: 'red',
                runeType: 1,
                refereeInfo: emptyInfo(),
                refereeInfoByTeam: { red: emptyInfo(), blue: emptyInfo() },
                runeInputs: {
                    activated_arms: 0,
                    average_rings: 0
                },
                isEditingRuneMetrics: false,
                runeFinishFeedback: '',
                runeEditRevision: 0
            };
        },
        methods: {
            getRuneInfo(team) {
                const teamName = team === 'blue' ? 'blue' : 'red';
                return this.refereeInfoByTeam[teamName] || this.refereeInfo;
            },
            syncRuneMetricsDraft() {
                const selectedRuneInfo = this.getRuneInfo(this.runeTeam);
                this.isEditingRuneMetrics = false;
                this.runeInputs.activated_arms = selectedRuneInfo.activated_arms ?? 0;
                this.runeInputs.average_rings = selectedRuneInfo.average_rings_text ?? selectedRuneInfo.average_rings ?? 0;
            },
            changeRuneSelection() {
                this.runeFinishFeedback = '';
                this.syncRuneMetricsDraft();
            },
            activateRune() {
                changeActivation(this, 'activate_rune', '已开始模拟激活');
            },
            finishactivateRune() {
                if (!this.runeManualEnabled) {
                    return;
                }
                this.runeEditRevision++;
                const large = this.runeType === largeRuneType;
                const request = {
                    command: 'finish_activate_rune',
                    team: this.runeTeam,
                    rune_type: this.runeType,
                    ...(large ? this.runeInputs : {})
                };
                this.submitEvent(request, 'runeFinishFeedback', reply => finishText(reply, large));
            },
            resetactivateRune() {
                changeActivation(this, 'reset_activate_rune', '已重置模拟机关');
            },
            startEditRuneMetrics() {
                this.isEditingRuneMetrics = true;
                this.runeEditRevision++;
            },
            finishEditRuneMetrics(event, beginAfterSave = false) {
                // 完成激活会携带当前成绩，切焦点到操作按钮时不另发草稿。
                if (!this.runeManualEnabled || event?.relatedTarget?.closest(runeControls)) {
                    return;
                }
                if (!socket.connected || !this.isEditingRuneMetrics) {
                    return;
                }
                const revision = ++this.runeEditRevision;
                const connection = socket.id;
                const request = Object.freeze({
                    command: 'set_rune_metrics',
                    team: this.runeTeam,
                    expected_round: this.gameStatus.current_round,
                    expected_generation: this.runeScenario.generation,
                    ...this.runeInputs
                });
                if (beginAfterSave) {
                    this.runeScenarioPending = request;
                }
                socket.volatile.timeout(saveTimeoutMs).emit('referee_command', request, (error, reply) => {
                    if (this.runeScenarioPending === request) {
                        this.runeScenarioPending = null;
                    }
                    if (socket.id !== connection || this.gameStatus.current_round !== request.expected_round
                            || this.runeTeam !== request.team || !this.isEditingRuneMetrics || this.runeEditRevision !== revision) {
                        return;
                    }
                    if (error || !reply?.ok) {
                        this.runeFinishFeedback = error ? '草稿回执超时，请核对机关数据' : reply?.error || '机关草稿保存失败';
                        return;
                    }
                    this.isEditingRuneMetrics = false;
                    this.runeFinishFeedback = '机关草稿已保存';
                    if (beginAfterSave) {
                        this.sendRuneScenario('begin');
                    }
                });
            },
            getRuneStatusName(status) {
                return statusNames[status] || '未知状态';
            },
            getRunePhaseName() {
                if (Number(this.gameStatus.current_stage) !== battleStage) {
                    return '非战斗阶段';
                }
                const elapsedSec = this.gameStatus.stage_elapsed_sec;
                if (!Number.isInteger(elapsedSec) || elapsedSec < 0 || elapsedSec >= battleDurationSec) {
                    return '机关时段未知';
                }
                return elapsedSec < largeRuneStartSec ? '小能量机关阶段' : '大能量机关阶段';
            }
        }
    };
};
