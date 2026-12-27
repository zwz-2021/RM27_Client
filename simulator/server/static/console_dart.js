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
            }
        }
    };
};
