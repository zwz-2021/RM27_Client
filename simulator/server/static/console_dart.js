// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleDart = function () {
    const defaultTarget = 2;
    const openGate = 2;
    const teamKey = team => team === 'blue' ? 'blue' : 'red';
    const initialStatus = () => ({ target_id: defaultTarget, open: 0 });

    function preview(vm, changes) {
        // 编辑时只预览所选队，后续快照仍以服务端为准。
        const team = teamKey(vm.dartGateTeam);
        const next = { ...vm.getDartStatus(team), ...changes };
        vm.dartStatusByTeam = { ...vm.dartStatusByTeam, [team]: next };
        return team;
    }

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
                dartClock: null,
                dartStatus: initialStatus(),
                dartStatusByTeam: { red: initialStatus(), blue: initialStatus() }
            };
        },
        methods: {
            getDartStatus(team) {
                return this.dartStatusByTeam[teamKey(team)] || this.dartStatus;
            },
            getDartTargetName(targetId) {
                const id = Number(targetId);
                return this.dartTargets[id] || `目标 ${id || 0}`;
            },
            setDartGateStatus(openState = openGate, targetId = defaultTarget) {
                const team = preview(this, { target_id: Number(targetId), open: Number(openState) });
                this.sendCommand('set_dart_gate_status', { team, target_id: targetId, open_state: openState });
            },
            setDartTarget(targetId) {
                const target = Number(targetId);
                const team = preview(this, { target_id: target });
                this.sendCommand('set_dart_target', { team, target_id: target });
            },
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
