// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleLegacyRoles = function () {
    // 旧控制台兼容入口。正式同步样本由 tech_core_motion_state_sample.js 独立管理。
    const teamKey = team => team === 'blue' ? 'blue' : 'red';
    const defaultDurationSec = 30;
    const airFallbacks = {
        status: 0,
        left_time: 0,
        default_time: defaultDurationSec,
        cost_coins: 0,
        is_being_targeted: 0,
        shooter_status: 1
    };

    function initialSupport() {
        const state = {};
        for (const team of ['red', 'blue']) {
            for (const [key, value] of Object.entries(airFallbacks)) {
                // 初始时长给出示例，载入真实空缺读数时剩余时间回退到零。
                state[team + '_' + key] = key === 'left_time' ? defaultDurationSec : value;
            }
        }
        return state;
    }

    function supportValue(state, team, key) {
        return Number(state[teamKey(team) + '_' + key] ?? airFallbacks[key]);
    }

    const initialCore = {
        maximum_difficulty_level: 1,
        basic_state: 1,
        status: 1,
        putin_state: 0,
        move_state: 0,
        rotate_state: 0,
        enemy_core_status: 0,
        remain_time_all: 0,
        remain_time_step: 0
    };
    const presets = { idle: { basic_state: 1 }, moving: { basic_state: 2 }, arrived: { basic_state: 3 }, reset: initialCore };
    const deployment = value => Number(value) === 1 ? 1 : 0;

    function submitCore(vm, patch) {
        vm.techCoreMotionStateDraft = { ...vm.techCoreMotionStateDraft, ...patch };
        vm.techCoreMotionStateDirty = true;
        vm.sendTechCoreMotionState();
    }

    return {
        data() {
            return {
                airSupport: { ...initialSupport(), active_team: '' },
                airSupportDraft: initialSupport(),
                techCoreMotionState: { ...initialCore },
                techCoreMotionStateDraft: { ...initialCore },
                techCoreMotionStateDirty: false,
                deployModeStatus: 0,
                deployStatusByTeam: { red: 0, blue: 0 }
            };
        },
        methods: {
            startAirSupport(team, mode = 'free') {
                const durationSec = supportValue(this.airSupportDraft, team, 'default_time');
                this.sendCommand('start_air_support', { team, mode, duration_sec: durationSec });
            },
            stopAirSupport(team) {
                this.sendCommand('stop_air_support', { team });
            },
            resetAirSupportCost(team) {
                this.sendCommand('reset_air_support_cost', { team });
            },
            setAirSupportStatusSync(team) {
                const read = key => supportValue(this.airSupportDraft, team, key);
                this.sendCommand('set_air_support_status_sync', {
                    team: teamKey(team),
                    airsupport_status: read('status'),
                    left_time: read('left_time'),
                    cost_coins: read('cost_coins'),
                    is_being_targeted: read('is_being_targeted'),
                    shooter_status: read('shooter_status')
                });
            },
            syncAirSupportDraft(team) {
                for (const key of Object.keys(airFallbacks)) {
                    this.airSupportDraft[teamKey(team) + '_' + key] = supportValue(this.airSupport, team, key);
                }
            },
            triggerAirSupportCountered(team) {
                const countered = supportValue(this.airSupport, team, 'shooter_status') === 2;
                this.sendCommand('trigger_air_support_countered', { team });
                this.airSupport[teamKey(team) + '_shooter_status'] = countered ? 1 : 2;
                this.airSupport[teamKey(team) + '_is_being_targeted'] = countered ? 0 : 1;
            },
            getAirSupportStatusName(status) {
                return ['未启动', '支援中', '被锁定'][Number(status)] || '未知';
            },
            setAirSupportDuration(team) {
                const durationSec = supportValue(this.airSupportDraft, team, 'default_time');
                this.sendCommand('set_air_support_duration', { team: teamKey(team), duration_sec: durationSec });
            },
            sendTechCoreMotionState() {
                const draft = this.techCoreMotionStateDraft;
                // 旧面板同时保留 status 和 basic_state，命令只接受约定字段。
                const state = draft.basic_state ?? draft.status ?? initialCore.basic_state;
                this.techCoreMotionState = { ...draft, basic_state: state, status: state };
                this.techCoreMotionStateDraft = { ...this.techCoreMotionState };
                this.techCoreMotionStateDirty = false;
                const values = Object.keys(initialCore).map(key => [key, this.techCoreMotionState[key]]);
                this.sendCommand('set_tech_core_motion_state', Object.fromEntries(values));
            },
            applyTechCorePreset(presetName) {
                const patch = presets[presetName];
                if (patch) {
                    submitCore(this, patch);
                }
            },
            toggleTechCoreState(stateKey) {
                const current = this.techCoreMotionStateDraft[stateKey];
                submitCore(this, { [stateKey]: current === 1 ? 0 : 1 });
            },
            toggleTechCoreBasicState(targetState) {
                const current = this.techCoreMotionStateDraft.basic_state;
                submitCore(this, { basic_state: current === targetState ? initialCore.basic_state : targetState });
            },
            getDeployModeStatusName(status) {
                return deployment(status) ? '已部署' : '未部署';
            },
            sendDeployModeStatus(status) {
                this.deployModeStatus = deployment(status);
                const team = Number(this.currentRobotId) >= 100 ? 'blue' : 'red';
                this.sendCommand('set_deploy_mode_status', { status: this.deployModeStatus, team });
            },
            toggleHeroDeploy(team, status) {
                const selected = deployment(status);
                this.deployStatusByTeam = { ...this.deployStatusByTeam, [team]: selected };
                this.sendCommand('set_deploy_mode_status', { team, status: selected });
            }
        }
    };
};
