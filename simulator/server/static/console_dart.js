// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleDart = function () {
    return {
        data() {
            return {
                dartGateTeam: 'red',
                dartGateOpenedFeedback: '',
                dartGateEventGeneration: null,
                dartHitTeam: 'red',
                dartHitTarget: 1,
                dartHitFeedback: '',
                dartHitEventGeneration: null,
                dartClock: null
            };
        },
        methods: {
            // 事件 9 和 10 各有独立入口，目标或闸门编辑不代发通知。
            triggerDartGateOpened() {
                if (this.dartGateEventGeneration == null) {
                    return;
                }
                this.submitEvent({
                    command: 'trigger_dart_gate_opened',
                    team: this.dartGateTeam,
                    expected_robot_id: this.currentRobotId,
                    expected_generation: this.dartGateEventGeneration
                }, 'dartGateOpenedFeedback', reply => reply.outcome === 'own_team'
                    ? '己方飞镖闸门开启，本席无开启通知' : '已提交事件 10');
            },
            triggerDartHit(bindOpening = false) {
                if (this.dartHitEventGeneration == null) {
                    return;
                }
                const packet = {
                    command: 'trigger_dart_hit',
                    team: this.dartHitTeam,
                    target_id: this.dartHitTarget,
                    expected_robot_id: this.currentRobotId,
                    expected_generation: this.dartHitEventGeneration
                };
                if (bindOpening === true) {
                    packet.opened_at_seconds = this.dartClock?.openedAtSeconds;
                }
                this.submitEvent(packet, 'dartHitFeedback', '已提交飞镖命中通知（事件 9）');
            }
        }
    };
};
