// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
// 旧网页允许单独加载。未提供地图脚本时只保留指针缩放换算。
const mapGeometry = window.MapGeometry || {
    clientPointToCanvas(clientX, clientY, rect, canvasWidth, canvasHeight) {
        const cssWidth = Number(rect && rect.width) || 0;
        const cssHeight = Number(rect && rect.height) || 0;
        if (cssWidth <= 0 || cssHeight <= 0) {
            return { x: 0, y: 0 };
        }
        return {
            x: (clientX - rect.left) * canvasWidth / cssWidth,
            y: (clientY - rect.top) * canvasHeight / cssHeight
        };
    }
};

// 顺序与 index.html 一致。编辑器共用一个网页连接，切换面板不重新连接。
const consoleEditors = [
    ['/rune_scenario.js', window.runeScenarioEditor],
    ['/performance_sample.js', window.performanceSampleEditor],
    ['/sentry_status_sample.js', window.sentryStatusSampleEditor],
    ['/dart_status_sample.js', window.dartStatusSampleEditor],
    ['/tech_core_motion_state_sample.js', window.techCoreMotionStateSampleEditor]
];

function reportMissingScripts(paths) {
    console.error('Missing frontend dependencies', paths);
    window.addEventListener('DOMContentLoaded', () => {
        const root = document.getElementById('app');
        if (!root) {
            return;
        }
        const panel = document.createElement('section');
        panel.className = 'panel';
        const title = document.createElement('h3');
        title.textContent = '前端依赖加载失败';
        const detail = document.createElement('p');
        detail.textContent = '请检查以下脚本是否可访问。' + paths.join('、');
        panel.append(title, detail);
        root.replaceChildren(panel);
    });
}

function connectConsole() {
    const dependencies = [
        ['/vendor/socket.io.min.js', typeof window.io === 'function'],
        ['/vendor/vue.min.js', typeof window.Vue === 'function'],
        ['/seat_sample.js', window.seatSampleEditor],
        ...consoleEditors
    ];
    const missing = dependencies.filter(([, loaded]) => !loaded).map(([path]) => path);
    if (missing.length) {
        reportMissingScripts(missing);
        return null;
    }
    return window.io();
}

const socket = connectConsole();
const consoleOptions = socket && {
    mixins: consoleEditors.map(([, createEditor]) => createEditor(socket)),
    el: '#app',
    data: {
        connected: false,
        baseInputError: '',
        baseGameForm: { current_stage: 0, stage_countdown_sec: 300, stage_elapsed_sec: 0, is_paused: true },
        baseGameEdits: {},
        gameStatusReady: false,
        currentRobotId: 1, // 当前登录机器人 ID
        statusRobotId: 1,
        baseTeam: 'red',
        baseArmorFeedback: '',
        outpostTeam: 'red',
        outpostHealthFeedback: '',
        outpostStatusFeedback: '',
        runeTeam: 'red',
        runeType: 1,
        dartGateTeam: 'red',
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
        },
        globalUnitStatus: {
            robot_health: Array(12).fill(600),
            robot_max_hp: Array(12).fill(600),
            robot_bullets: Array(12).fill(0),
            robot_fire_rate: Array(12).fill(0),
            robot_level: Array(12).fill(1),
            robot_heat: Array(12).fill(0),
            robot_power: Array(12).fill(0),
            base_health: 10000,
            base_max_health: 10000,
            outpost_max_health: 1000,
            outpost_health: 1000,
            base_status: 0,
            base_shield: 1000
        },
        refereeInfo: {
            rune_status: 1,
            activated_arms: 0,
            average_rings: 0,
            last_rune_activation: ''
        },
        refereeInfoByTeam: {
            red: {
                rune_status: 1,
                activated_arms: 0,
                average_rings: 0,
                last_rune_activation: ''
            },
            blue: {
                rune_status: 1,
                activated_arms: 0,
                average_rings: 0,
                last_rune_activation: ''
            }
        },
        airSupport: {
            red_status: 0,
            blue_status: 0,
            red_left_time: 30,
            blue_left_time: 30,
            red_default_time: 30,
            blue_default_time: 30,
            red_cost_coins: 0,
            blue_cost_coins: 0,
            red_is_being_targeted: 0,
            blue_is_being_targeted: 0,
            red_shooter_status: 1,
            blue_shooter_status: 1,
            active_team: ''
        },
        airSupportDraft: {
            red_status: 0,
            blue_status: 0,
            red_left_time: 30,
            blue_left_time: 30,
            red_default_time: 30,
            blue_default_time: 30,
            red_cost_coins: 0,
            blue_cost_coins: 0,
            red_is_being_targeted: 0,
            blue_is_being_targeted: 0,
            red_shooter_status: 1,
            blue_shooter_status: 1
        },
        runeInputs: {
            activated_arms: 0,
            average_rings: 0
        },
        isEditingRuneMetrics: false,
        controlValues: {
            red_score: 0,
            blue_score: 0,
            red_economy: 550,
            blue_economy: 550
        },
        isEditingControlValues: false,
        editingRobotDetailIndices: Array(8).fill(false),
        editingRobotPoseIndices: Array(8).fill(false),
        techCoreMotionState: {
            maximum_difficulty_level: 1,
            basic_state: 1,
            status: 1,
            putin_state: 0,
            move_state: 0,
            rotate_state: 0,
            enemy_core_status: 0,
            remain_time_all: 0,
            remain_time_step: 0
        },
        techCoreMotionStateDraft: {
            maximum_difficulty_level: 1,
            basic_state: 1,
            status: 1,
            putin_state: 0,
            move_state: 0,
            rotate_state: 0,
            enemy_core_status: 0,
            remain_time_all: 0,
            remain_time_step: 0
        },
        techCoreMotionStateDirty: false,
        deployModeStatus: 0,
        // 每队的英雄部署状态（0 未部署 / 1 已部署）
        deployStatusByTeam: { red: 0, blue: 0 },
        robotIds: [1, 3, 4, 5, 6, 7, 101, 103, 104, 105, 106, 107],
        globalSpecialMechanism: null,
        mechanismIds: '',
        mechanismTimes: '',
        mechanismGeneration: null,
        mechanismDirty: false,
        mechanismBusy: false,
        mechanismRequestId: 0,
        mechanismPublishing: true,
        mechanismRequestedPublishing: null,
        mechanismFeedback: '',
        controlEventNames: {
            1: '比赛淘汰通知',
            2: '前哨站被摧毁',
            4: '能量机关已激活',
            5: '红方前哨阵地',
            6: '蓝方前哨阵地',
            7: '红方基地阵地',
            8: '蓝方基地阵地',
            14: '重装战亡临时激活，进入强制退出缓冲期',
            15: '装配结果通知',
            16: '42 mm 已安装',
        },
        controlEventId: 5,
        controlEventParam: '1',
        eliminationRobotIds: [],
        eliminationVictim: '',
        eliminationKiller: '',
        controlEventBusy: false,
        controlEventFeedback: '',
        runeFinishFeedback: '',
        runeEditRevision: 0,
        robotInjuryFields: [
            { key: 'total_damage', label: '本次存活累计受伤' },
            { key: 'collision_damage', label: '撞击伤害' },
            { key: 'small_projectile_damage', label: '17mm 弹丸伤害' },
            { key: 'large_projectile_damage', label: '42mm 弹丸伤害' },
            { key: 'dart_splash_damage', label: '飞镖溅射伤害' },
            { key: 'module_offline_damage', label: '模块离线扣血' },
            { key: 'offline_damage', label: '异常离线扣血' },
            { key: 'penalty_damage', label: '判罚扣血' },
            { key: 'server_kill_damage', label: '服务器强制战亡扣血' },
            { key: 'killer_id', label: '击杀者 ID（0 表示未检测到）' }
        ],
        robotInjuryForm: {},
        robotInjuryDirty: false,
        robotInjuryBusy: false,
        robotInjuryPublishing: true,
        injuryFormGeneration: null,
        robotInjuryFeedback: '',
        respawnFields: [
            { key: 'is_pending_respawn', label: '待复活', boolean: true },
            { key: 'total_respawn_progress', label: '所需总读条' },
            { key: 'current_respawn_progress', label: '当前读条进度' },
            { key: 'can_free_respawn', label: '可以免费复活', boolean: true },
            { key: 'gold_cost_for_respawn', label: '所需金币' },
            { key: 'can_pay_for_respawn', label: '允许花费金币复活', boolean: true }
        ],
        respawnForm: {},
        respawnDirty: false,
        respawnBusy: false,
        respawnRequestId: 0,
        respawnPublishing: true,
        respawnRequestedPublishing: null,
        respawnFeedback: '',
        robotStaticStatus: {
            connection_state: 1,
            field_state: 0,
            alive_state: 1,
            robot_id: 1,
            robot_type: 1,
            performance_system_shooter: 1,
            performance_system_chassis: 1,
            level: 1
        },
        robotStaticStatusForm: {
            connection_state: 1,
            field_state: 0,
            alive_state: 1,
            robot_id: 1,
            robot_type: 1,
            performance_system_shooter: 1,
            performance_system_chassis: 1,
            level: 1
        },
        robotStaticStatusDirty: false,
        robotStaticLimits: [
            { key: 'max_health', label: '血量上限（点）', id: 'robot-static-max-health' },
            { key: 'max_heat', label: '热量上限', id: 'robot-static-max-heat' },
            { key: 'heat_cooldown_rate', label: '每秒冷却', id: 'robot-static-heat-cooldown-rate', float: true },
            { key: 'max_power', label: '最大功率（W）', id: 'robot-static-max-power' },
            { key: 'max_buffer_energy', label: '最大缓冲能量（J）', id: 'robot-static-max-buffer-energy' },
            { key: 'max_chassis_energy', label: '最大底盘能量', id: 'robot-static-max-chassis-energy' }
        ],
        robotLimitDrafts: {}, // An empty string explicitly omits the corresponding field.
        robotStaticFeedback: '',
        robotStaticBusy: false,
        isSyncingRobotStaticStatusForm: false,
        robotDynamicFields: [
            { key: 'current_health', label: '当前血量', optional: true },
            { key: 'current_heat', label: '当前热量', step: 'any' },
            { key: 'last_projectile_fire_rate', label: '上一次弹丸射速', optional: true, float: true },
            { key: 'current_buffer_energy', label: '当前缓冲能量（J）', optional: true },
            { key: 'current_experience', label: '当前经验值', optional: true },
            { key: 'experience_for_upgrade', label: '距下级仍需经验', optional: true },
            { key: 'total_projectiles_fired', label: '累计已发弹量', optional: true },
            { key: 'remaining_ammo', label: '剩余允许发弹量', optional: true },
            { key: 'is_out_of_combat', label: '是否处于脱战状态', boolean: true, optional: true },
            { key: 'out_of_combat_countdown', label: '脱战倒计时（秒）', optional: true },
            { key: 'can_remote_heal', label: '是否可以远程回血', boolean: true, optional: true },
            { key: 'can_remote_ammo', label: '是否可以远程补弹', boolean: true, optional: true }
        ],
        robotDynamicStatus: {},
        robotDynamicEdits: {},
        teamFireRateEdits: {},
        robotDynamicGeneration: null,
        robotDynamicBusy: false,
        robotDynamicFeedback: '',
        robotModuleStatus: {},
        robotModuleStatusForm: {},
        robotModuleFields: [
            { key: 'power_manager', label: '电源管理', roles: [1, 3, 4, 5, 6, 7, 8, 9] },
            { key: 'rfid', label: 'RFID / 场地交互', roles: [1, 3, 4, 5, 7] },
            { key: 'light_strip', label: '灯条', roles: [1, 3, 4, 5, 7] },
            { key: 'small_shooter', label: '17mm 测速', roles: [3, 4, 5, 7] },
            { key: 'big_shooter', label: '42mm 测速', roles: [1] },
            { key: 'uwb', label: '定位', roles: [1, 3, 4, 5, 7] },
            { key: 'armor', label: '装甲（协议单项）', roles: [1, 3, 4, 5, 7] },
            { key: 'video_transmission', label: '图传', roles: [1, 3, 4, 5, 6, 7] },
            { key: 'capacitor', label: '电容', roles: [1, 3, 4, 5, 7] },
            { key: 'main_controller', label: '主控', roles: [1, 3, 4, 5, 6, 7, 8, 9] },
            { key: 'modular_42mm', label: '42mm 模块安装权限', roles: [1] }
        ],
        robotModulePublishing: true,
        robotModuleFeedback: '',
        robotModuleBusy: false,
        robotModuleStatusDirty: false,
        isSyncingRobotModuleStatusForm: false,
        sentryStatusSync: {
            posture_id: 0,
            is_weakened: false,
            is_powered: false
        },
        sentryStatusForm: {
            posture_id: 0,
            is_weakened: 0,
            is_powered: 0
        },
        sentryStatusDirty: false,
        lastSentryCtrlResult: {},
        sentryCtrlCommand: '',
        sentryCtrlCode: '',
        sentryCtrlGeneration: null,
        sentryCtrlMqttGeneration: null,
        sentryCtrlReady: false,
        sentryCtrlWait: '',
        sentryCtrlBusy: false,
        sentryCtrlRequest: 0,
        sentryCtrlFeedback: '',
        robotPathPlanInfo: {
            intention: 1,
            start_pos_x: 0,
            start_pos_y: 0,
            offset_x: [],
            offset_y: [],
            sender_id: 7
        },
        robotPathPlanForm: {
            intention: 1,
            start_pos_x: 0,
            start_pos_y: 0,
            offset_x: [48, 92, 136],
            offset_y: [0, 24, 58],
            sender_id: 7
        },
        isEditingRobotPathPlanForm: false,
        robotPathPlanDirty: false,
        isSyncingRobotPathPlanForm: false,
        dartStatus: {
            target_id: 2,
            open: 0
        },
        dartStatusByTeam: {
            red: {
                target_id: 2,
                open: 0
            },
            blue: {
                target_id: 2,
                open: 0
            }
        },
        customByteBlockHex: '',
        customByteBlockForm: {
            encoding: 'hex',
            hex_data: '01 02 03 04',
            text_data: 'SIM'
        },
        isEditingCustomByteBlockForm: false,
        lastGameResult: {
            winner: 0,
            winner_label: '未结算',
            reason: '',
            red_score: 0,
            blue_score: 0
        },
        robotPathPlanForm: {
            intention: 1,
            start_pos_x: 0,
            start_pos_y: 0,
            offset_x: [48, 92, 136],
            offset_y: [0, 24, 58],
            sender_id: 7
        },
        customByteBlockForm: {
            encoding: 'hex',
            hex_data: '01 02 03 04',
            text_data: 'SIM'
        },
        eventCommand: {
            event_id: 14,
            param: ''
        },
        isEditingEventCommand: false,
        outpostStatusForm: {
            status: 1
        },
        isEditingOutpostStatusForm: false,
        baseShieldForm: {
            shield: 0
        },
        isEditingBaseShieldForm: false,
        buffCommand: {
            robot_id: 0,
            buff_type: 1,
            buff_level: 1,
            buff_max_time: 30,
            buff_left_time: 30
        },
        buffPresetOptions: [
            { buff_type: 1, label: '攻击增益' },
            { buff_type: 2, label: '防御/易伤增益' },
            { buff_type: 3, label: '射击热量冷却增益' },
            { buff_type: 4, label: '底盘功率增益' },
            { buff_type: 5, label: '回血增益' },
            { buff_type: 6, label: '可兑换允许发弹量' },
            { buff_type: 7, label: '地形跨越增益' }
        ],
        sentryPostureOptions: [
            { value: 1, label: '1: 进攻姿态' },
            { value: 2, label: '2: 防御姿态' },
            { value: 3, label: '3: 移动姿态' }
        ],
        sentryCommandOptions: [
            { value: 1, label: '1 · 补血点补弹' },
            { value: 3, label: '3 · 远程补弹' },
            { value: 4, label: '4 · 远程回血' },
            { value: 5, label: '5 · 确认复活' },
            { value: 6, label: '6 · 确认花费金币复活' },
            { value: 7, label: '7 · 进攻姿态' },
            { value: 8, label: '8 · 防御姿态' },
            { value: 9, label: '9 · 移动姿态' },
            { value: 10, label: '10 · 强化进攻姿态' },
            { value: 11, label: '11 · 强化防御姿态' },
            { value: 12, label: '12 · 强化移动姿态' }
        ],
        isEditingBuffCommand: false,
        positions: Array.from({length: 12}, (_, index) => ({
            x: 2 + (index % 6) * 2, y: index < 6 ? 2 : 10, angle: index < 6 ? 0 : 180
        })),
        simulationConfig: {
            mode: 'quick',
            speed: 1,
            features: {
                positions: true,
                hp: true,
                events: true
            }
        },
        simulationStatus: {
            state: 'idle',
            mode: 'quick',
            speed: 1,
            elapsed: 0,
            remaining: 90,
            duration: 90,
            message: '选择演示模式后即可一键启动',
            recentEvents: [],
            lastFrameAt: ''
        },
        simulationUiMessage: '',
        simulationManualOverride: false,
        isMapFullscreen: false,
        fullscreenChangeHandler: null,
        windowResizeHandler: null,
        logs: [],
        draggingRobot: -1,
        canvas: null,
        ctx: null,
        robotPathPlanPoints: [
            { x: 56, y: 88 },
            { x: 104, y: 88 },
            { x: 148, y: 112 },
            { x: 192, y: 146 }
        ],
        pathPlanCanvas: null,
        pathPlanCtx: null,
        draggingPathPlanPoint: -1,
        pathPlanWidth: 280,
        pathPlanHeight: 150,
        pathPlanPadding: 10,
        mapWidth: 28.0,
        mapHeight: 15.0,
        videos: [],
        selectedVideo: '',
        customVideoUrl: '',
        videoStatus: {
            is_streaming: false,
            error: '',
            paused: false,
            current_video: '',
            frame_id: 0
        },
        selectedIndustrialVideo: '',
        industrialCameraStatus: {
            is_streaming: false,
            paused: false,
            current_video: '',
            frame_id: 0
        },
        logFilters: {
            info: true,
            command: true,
            error: true,
            video: true
        },
        minimapLegend: [
            { team: 'red', role: '重装', robotId: 1, icon: 'R' },
            { team: 'red', role: 'Infantry', robotId: 3, icon: 'I' },
            { team: 'red', role: '空中', robotId: 6, icon: 'S' },
            { team: 'red', role: 'Sentry', robotId: 7, icon: 'T' },
            { team: 'blue', role: '重装', robotId: 101, icon: 'R' },
            { team: 'blue', role: 'Infantry', robotId: 103, icon: 'I' },
            { team: 'blue', role: '空中', robotId: 106, icon: 'S' },
            { team: 'blue', role: 'Sentry', robotId: 107, icon: 'T' }
        ]
    },
    mounted() {
        // 从 localStorage 读取当前机器人 ID
        const savedRobotId = localStorage.getItem('currentRobotId');
        const savedSeat = this.robotIds.find(id => String(id) === savedRobotId);
        if (savedSeat !== undefined) this.currentRobotId = savedSeat;
        this.syncRobotPathPlanEditorFromInfo(this.robotPathPlanInfo);
        this.$nextTick(() => {
            this.initCanvas();
            this.initPathPlanCanvas();
        });

        this.windowResizeHandler = () => this.resizeMinimapCanvas();
        this.fullscreenChangeHandler = () => {
            const stage = document.getElementById('simulationStage');
            const fullscreenElement = document.fullscreenElement || document.webkitFullscreenElement;
            this.isMapFullscreen = fullscreenElement === stage;
            this.$nextTick(() => window.requestAnimationFrame(() => this.resizeMinimapCanvas()));
        };
        window.addEventListener('resize', this.windowResizeHandler);
        document.addEventListener('fullscreenchange', this.fullscreenChangeHandler);
        document.addEventListener('webkitfullscreenchange', this.fullscreenChangeHandler);

        // 刷新或重连时，以服务端首次同步的席位为准，避免用本页缓存覆盖其他操作员的选择。
        socket.on('connect', () => {
            this.connected = true;
            this.controlEventFeedback = '';
            this.outpostStatusFeedback = '';
            this.baseArmorFeedback = '';
            this.runeFinishFeedback = '';
            this.simulationUiMessage = '';
            this.initCanvas();
            this.initPathPlanCanvas();
        });

        socket.on('disconnect', () => {
            this.seatEditors.forEach(editor => editor.reset());
            this.sentryStatusDirty = false;
            this.resetSentryResult();
            this.gameStatusReady = false;
            this.baseGameEdits = {};
            this.syncRuneScenario(null);
            this.connected = false;
            this.robotStaticStatus = {};
            this.robotDynamicStatus = {};
            this.robotDynamicGeneration = null;
            this.resetDynamicEdits('与模拟器断开，动态状态暂不可保存');
            this.resetStaticDraft('与模拟器断开，静态状态暂不可保存');
            this.robotModuleFeedback = '与模拟器断开，模块修改暂不可保存';
            this.robotInjuryDirty = false;
            this.injuryFormGeneration = null;
            this.robotInjuryFeedback = '与模拟器断开，伤害统计暂不可保存';
            this.resetRespawnForm('与模拟器断开，复活状态暂不可保存');
            this.resetMechanismForm(null, '与模拟器断开，机制计时暂不可保存');
            this.controlEventBusy = false;
            this.outpostHealthFeedback = '与模拟器断开，暂不能修改前哨站血量';
            this.outpostStatusFeedback = '与模拟器断开，暂不能设置前哨站状态';
            this.baseArmorFeedback = '与模拟器断开，暂不能设置基地护甲状态';
            this.controlEventFeedback = '与模拟器断开，暂不能触发事件';
            this.isEditingRuneMetrics = false;
            this.runeFinishFeedback = this.controlEventFeedback;
            this.simulationUiMessage = '与仿真服务的连接已断开，赛事控制暂不可用';
        });

        socket.on('update', (data) => {
            // 如果后端有 currentRobotId，同步过来
            if (data.currentRobotId !== undefined && data.currentRobotId !== null) {
                const incomingRobotId = Number(data.currentRobotId);
                if (incomingRobotId !== this.statusRobotId) {
                    // A different robot owns a different form; discard the old
                    // robot's drafts only when the server confirms the switch.
                    this.robotStaticStatusDirty = false;
                    this.robotModuleStatusDirty = false;
                    this.robotModuleFeedback = '';
                    this.outpostStatusFeedback = '';
                    this.baseArmorFeedback = '';
                    this.statusRobotId = incomingRobotId;
                }
                this.currentRobotId = incomingRobotId;
            }

            const nextGameStatus = Object.assign({}, this.gameStatus, data.gameStatus || {});
            if (nextGameStatus.current_round !== this.gameStatus.current_round) {
                this.baseGameEdits = {};
                this.controlEventFeedback = '';
                this.outpostHealthFeedback = '';
                this.outpostStatusFeedback = '';
                this.baseArmorFeedback = '';
                this.runeFinishFeedback = '';
                this.isEditingRuneMetrics = false;
            }
            this.gameStatus = nextGameStatus;
            if (data.gameStatus) {
                this.gameStatusReady = true;
                this.syncGameStatusEdits();
            }
            if (!this.isEditingMatchForm) {
                this.matchForm.current_round = Number(this.gameStatus.current_round ?? this.matchForm.current_round);
                this.matchForm.total_rounds = Number(this.gameStatus.total_rounds ?? this.matchForm.total_rounds);
            }

            const logisticsFallback = {
                red_economy: nextGameStatus.red_economy,
                blue_economy: nextGameStatus.blue_economy
            };
            if (!this.isEditingGlobalLogisticsStatus) {
                this.globalLogisticsStatus = Object.assign(
                    {},
                    this.globalLogisticsStatus,
                    logisticsFallback,
                    data.globalLogisticsStatus || {}
                );
            }

            const previousOutpostStatus = this.getOutpostStatus(this.outpostTeam);
            this.globalUnitStatus = this.mergeGlobalUnitStatusPreservingEdits(data.globalUnitStatus || {});
            if (!this.isEditingOutpostStatusForm && this.getOutpostStatus(this.outpostTeam) !== previousOutpostStatus) {
                this.outpostStatusForm.status = this.getOutpostStatus(this.outpostTeam);
            }
            this.refereeInfo = data.refereeInfo || this.refereeInfo;
            this.refereeInfoByTeam = data.refereeInfoByTeam || this.refereeInfoByTeam;
            this.syncRuneScenario(data);
            this.airSupport = Object.assign({}, this.airSupport, data.airSupport || {});
            if (!this.isEditingRuneMetrics || this.getRuneInfo(this.runeTeam).rune_status !== 2) {
                this.syncRuneMetricsDraft();
            }
            if (!this.isEditingControlValues) {
                this.controlValues.red_score = this.gameStatus.red_score ?? this.controlValues.red_score;
                this.controlValues.blue_score = this.gameStatus.blue_score ?? this.controlValues.blue_score;
                this.controlValues.red_economy = this.globalLogisticsStatus.red_economy ?? this.controlValues.red_economy;
                this.controlValues.blue_economy = this.globalLogisticsStatus.blue_economy ?? this.controlValues.blue_economy;
            }
            const nextTechCoreMotionState = Object.assign(
                {},
                this.techCoreMotionState,
                data.techCoreMotionState || {}
            );
            if (nextTechCoreMotionState.basic_state === undefined) {
                nextTechCoreMotionState.basic_state = nextTechCoreMotionState.status ?? 1;
            }
            nextTechCoreMotionState.status = nextTechCoreMotionState.basic_state;
            this.techCoreMotionState = nextTechCoreMotionState;
            if (!this.techCoreMotionStateDirty) {
                this.techCoreMotionStateDraft = Object.assign({}, nextTechCoreMotionState);
            }
            // 兼容：优先读取按队部署状态；回退到单一 deployModeStatus
            if (data.deployModeStatusByTeam) {
                this.deployStatusByTeam = Object.assign({}, this.deployStatusByTeam, data.deployModeStatusByTeam);
            } else {
                const legacy = Number(data.deployModeStatus ?? this.deployModeStatus);
                this.deployModeStatus = legacy;
                // 同步到按队状态（保持兼容）
                this.deployStatusByTeam = { red: legacy, blue: legacy };
            }
            this.robotIds = data.robotIds || this.robotIds;
            this.eliminationRobotIds = data.eliminationRobotIds || this.eliminationRobotIds;
            if (data.mechanismFormGeneration != null) {
                if (this.mechanismGeneration !== data.mechanismFormGeneration) {
                    this.resetMechanismForm(data.mechanismFormGeneration, '');
                }
                this.globalSpecialMechanism = data.globalSpecialMechanism;
                this.mechanismPublishing = data.globalSpecialMechanismPublishing;
                if (!this.mechanismDirty) {
                    this.mechanismIds = this.globalSpecialMechanism?.mechanism_id.join(', ') || '';
                    this.mechanismTimes = this.globalSpecialMechanism?.mechanism_time_sec.join(', ') || '';
                }
            }
            if (data.injuryFormGeneration !== this.injuryFormGeneration) {
                // This generation also changes when switching away and back to the same seat or round.
                this.resetStaticDraft();
                this.injuryFormGeneration = data.injuryFormGeneration;
                this.robotInjuryDirty = false;
                this.robotInjuryFeedback = '';
                this.resetRespawnForm('');
            }
            this.robotInjuryPublishing = data.robotInjuryPublishing;
            this.respawnPublishing = data.robotRespawnPublishing;
            if (!this.respawnDirty) {
                const fixture = (data.robotRespawnStatuses || {})[this.statusRobotId] || {};
                this.respawnForm = Object.fromEntries(this.respawnFields.map(({ key }) =>
                    [key, fixture[key] == null ? '' : String(fixture[key])]));
            }
            if (!this.robotInjuryDirty) {
                const fixture = (data.robotInjuryStats || {})[this.statusRobotId] || {};
                this.robotInjuryForm = Object.fromEntries(this.robotInjuryFields.map(field =>
                    [field.key, fixture[field.key] == null ? '' : String(fixture[field.key])]));
            }
            this.seatEditors.forEach(editor => editor.sync(data));
            this.robotStaticStatus = data.robotStaticStatus || this.robotStaticStatus;
            if (this.robotStaticStatusDirty) {
                if (this.isRobotStaticStatusFormEqual(this.robotStaticStatus)) {
                    this.robotStaticStatusDirty = false;
                }
            } else {
                this.syncRobotStaticStatusFormFromState(this.robotStaticStatus);
            }
            if (this.robotDynamicGeneration !== data.robotDynamicStatusGeneration) {
                this.resetDynamicEdits();
                this.robotDynamicGeneration = data.robotDynamicStatusGeneration;
            }
            this.robotDynamicStatus = data.robotDynamicStatus || {};
            this.robotModuleStatus = data.robotModuleStatus || this.robotModuleStatus;
            this.robotModulePublishing = data.robotModulePublishing !== false;
            if (this.robotModuleStatusDirty) {
                if (this.isRobotModuleStatusFormEqual(this.robotModuleStatus)) {
                    this.robotModuleStatusDirty = false;
                }
            } else {
                this.syncRobotModuleStatusFormFromState(this.robotModuleStatus);
            }
            this.sentryStatusSync = data.sentryStatusSync || this.sentryStatusSync;
            if (!this.sentryStatusDirty || this.sentryCtrlGeneration !== data.sentryCtrlGeneration) {
                this.sentryStatusDirty = false;
                this.sentryStatusForm.posture_id = Number(this.sentryStatusSync.posture_id ?? this.sentryStatusForm.posture_id);
                const sentryMode = this.sentryStatusSync.is_powered ? 2 : (this.sentryStatusSync.is_weakened ? 1 : 0);
                this.sentryStatusForm.is_weakened = Number(sentryMode);
                this.sentryStatusForm.is_powered = sentryMode === 2 ? 1 : 0;
            }
            // Keep the local draft separate from automatic results and other editors.
            if (this.sentryCtrlGeneration !== data.sentryCtrlGeneration ||
                    this.sentryCtrlMqttGeneration !== data.mqttGeneration ||
                    this.sentryCtrlReady !== data.mqttConnected) {
                this.resetSentryResult();
                this.sentryCtrlGeneration = data.sentryCtrlGeneration;
                this.sentryCtrlMqttGeneration = data.mqttGeneration;
                this.sentryCtrlReady = data.mqttConnected === true;
            }
            this.sentryCtrlWait = typeof data.sentryCtrlWait === 'string'
                ? data.sentryCtrlWait : '等待局次和身份确认。';
            this.lastSentryCtrlResult = data.lastSentryCtrlResult || {};
            this.robotPathPlanInfo = data.robotPathPlanInfo || this.robotPathPlanInfo;
            if (this.robotPathPlanDirty) {
                if (this.isRobotPathPlanStateEqual(this.robotPathPlanInfo)) {
                    this.robotPathPlanDirty = false;
                    if (!this.isEditingRobotPathPlanForm) {
                        this.syncRobotPathPlanEditorFromInfo(this.robotPathPlanInfo);
                    }
                }
            } else if (!this.isEditingRobotPathPlanForm) {
                this.syncRobotPathPlanEditorFromInfo(this.robotPathPlanInfo);
            }
            this.dartStatus = data.dartStatus || this.dartStatus;
            this.dartStatusByTeam = data.dartStatusByTeam || this.dartStatusByTeam;
            if (!this.isEditingEventCommand && data.lastEventCommand) {
                this.eventCommand.event_id = Number(data.lastEventCommand.event_id ?? this.eventCommand.event_id);
                this.eventCommand.param = String(data.lastEventCommand.param ?? this.eventCommand.param);
            }
            if (!this.isEditingCustomByteBlockForm && data.customByteBlockForm) {
                this.customByteBlockForm = Object.assign(
                    {},
                    this.customByteBlockForm,
                    data.customByteBlockForm
                );
            }
            if (!this.isEditingBuffCommand && data.lastBuffStatus) {
                this.buffCommand = Object.assign(
                    {},
                    this.buffCommand,
                    data.lastBuffStatus
                );
            }
            this.customByteBlockHex = data.customByteBlockHex ?? this.customByteBlockHex;
            this.lastGameResult = data.lastGameResult || this.lastGameResult;
            this.positions = this.mergePositionsPreservingEdits(data.positions);
            if (data.videos) {
                this.videos = data.videos;
                if (!this.selectedVideo && this.videos.length > 0) {
                    this.selectedVideo = this.videos[0];
                }
                if (!this.selectedIndustrialVideo && this.videos.length > 0) {
                    this.selectedIndustrialVideo = this.videos[0];
                }
            }
            if (data.videoStatus) {
                this.videoStatus = data.videoStatus;
            }
            if (data.industrialCameraStatus) {
                this.industrialCameraStatus = data.industrialCameraStatus;
            }
            this.drawMinimap();
            if (Array.isArray(data.logs)) {
                this.logs = [...data.logs].reverse();
            }
            this.$nextTick(() => {
                this.drawMinimap();
                this.drawRobotPathPlanCanvas();
            });
        });

        socket.on('simulation_status', (data) => {
            this.applySimulationPayload(data, false);
        });

        socket.on('simulation_frame', (data) => {
            this.applySimulationPayload(data, true);
        });
    },
    beforeDestroy() {
        if (this.windowResizeHandler) {
            window.removeEventListener('resize', this.windowResizeHandler);
        }
        if (this.fullscreenChangeHandler) {
            document.removeEventListener('fullscreenchange', this.fullscreenChangeHandler);
            document.removeEventListener('webkitfullscreenchange', this.fullscreenChangeHandler);
        }
    },
    methods: {
        // 当前机器人改变时触发
        onCurrentRobotChanged() {
            if (!this.connected || !socket.connected || this.simulationIsActive) return;
            this.seatEditors.forEach(editor => editor.reset());
            this.sentryStatusDirty = false;
            this.resetSentryResult();
            this.resetStaticDraft();
            this.resetDynamicEdits();
            // 保存到 localStorage
            localStorage.setItem('currentRobotId', this.currentRobotId.toString());
            // 发送给服务器
            this.sendCommand('set_current_robot', { robot_id: this.currentRobotId });
        },
        sendCommand(cmd, data = {}) {
            this.baseInputError = '';
            socket.emit('referee_command', { command: cmd, ...data }, (reply) => {
                if (reply && reply.ok === false) {
                    this.baseInputError = reply.error || '基础输入未应用';
                }
            });
        },
        sendSimulationControl(action) {
            if (!this.connected) {
                this.simulationUiMessage = '仿真服务未连接，无法发送赛事控制指令';
                return;
            }

            const normalizedSpeed = Number(this.simulationConfig.speed) === 2 ? 2 : 1;
            const payload = {
                action,
                mode: this.simulationConfig.mode === 'full' ? 'full' : 'quick',
                speed: normalizedSpeed,
                features: {
                    positions: Boolean(this.simulationConfig.features.positions),
                    hp: Boolean(this.simulationConfig.features.hp),
                    events: Boolean(this.simulationConfig.features.events)
                }
            };

            if (action === 'start') {
                const duration = payload.mode === 'full' ? 420 : 90;
                this.simulationManualOverride = false;
                this.simulationUiMessage = '正在启动赛事演示…';
                this.simulationStatus = Object.assign({}, this.simulationStatus, {
                    state: 'starting',
                    mode: payload.mode,
                    speed: payload.speed,
                    elapsed: 0,
                    remaining: duration,
                    duration,
                    recentEvents: []
                });
            } else if (action === 'pause') {
                this.simulationUiMessage = '正在暂停赛事演示…';
                this.simulationStatus = Object.assign({}, this.simulationStatus, { state: 'pausing' });
            } else if (action === 'resume') {
                this.simulationManualOverride = false;
                this.simulationUiMessage = '正在继续赛事演示…';
                this.simulationStatus = Object.assign({}, this.simulationStatus, { state: 'resuming' });
            } else if (action === 'stop') {
                this.simulationManualOverride = false;
                this.simulationUiMessage = '正在停止并复位赛事演示…';
                this.simulationStatus = Object.assign({}, this.simulationStatus, { state: 'stopping' });
            } else if (action === 'configure') {
                this.simulationUiMessage = '赛事演示配置已更新';
            }

            socket.emit('simulation_control', payload);
        },
        onSimulationConfigChanged() {
            this.simulationConfig.speed = Number(this.simulationConfig.speed) === 2 ? 2 : 1;
            if (this.simulationIsActive) {
                this.sendSimulationControl('configure');
                return;
            }

            const duration = this.simulationConfig.mode === 'full' ? 420 : 90;
            this.simulationStatus = Object.assign({}, this.simulationStatus, {
                mode: this.simulationConfig.mode,
                speed: this.simulationConfig.speed,
                elapsed: 0,
                remaining: duration,
                duration
            });
        },
        normalizeSimulationState(value, source = {}) {
            if (source.paused === true || source.is_paused === true) {
                return 'paused';
            }
            if ((source.running === true || source.is_running === true) && source.paused !== true) {
                return 'running';
            }

            const numericStates = {
                0: 'idle',
                1: 'running',
                2: 'paused',
                3: 'completed'
            };
            if (typeof value === 'number' && numericStates[value]) {
                return numericStates[value];
            }

            const normalized = String(value ?? '').trim().toLowerCase();
            const aliases = {
                idle: 'idle',
                stopped: 'idle',
                reset: 'idle',
                ready: 'idle',
                start: 'running',
                started: 'running',
                active: 'running',
                playing: 'running',
                run: 'running',
                running: 'running',
                pause: 'paused',
                paused: 'paused',
                complete: 'completed',
                completed: 'completed',
                finish: 'completed',
                finished: 'completed',
                ended: 'completed',
                starting: 'starting',
                pausing: 'pausing',
                resuming: 'resuming',
                stopping: 'stopping'
            };
            return aliases[normalized] || this.simulationStatus.state || 'idle';
        },
        applySimulationPayload(payload, isFrame) {
            if (!payload || typeof payload !== 'object') {
                return;
            }

            const nestedStatus = payload.status && typeof payload.status === 'object'
                ? payload.status
                : {};
            const source = Object.assign({}, payload, nestedStatus);
            const pick = (...values) => values.find(value => value !== undefined && value !== null);
            const fallbackDuration = (pick(source.mode, this.simulationConfig.mode) === 'full') ? 420 : 90;
            const duration = Number(pick(
                source.duration,
                source.duration_sec,
                source.total,
                source.total_sec,
                this.simulationStatus.duration,
                fallbackDuration
            ));
            const elapsed = Number(pick(
                source.elapsed,
                source.elapsed_sec,
                source.elapsed_seconds,
                this.simulationStatus.elapsed,
                0
            ));
            const remaining = Number(pick(
                source.remaining,
                source.remaining_sec,
                source.remaining_seconds,
                source.time_left,
                Number.isFinite(duration) && Number.isFinite(elapsed) ? duration - elapsed : undefined,
                this.simulationStatus.remaining,
                fallbackDuration
            ));
            const stateValue = typeof payload.status === 'string'
                ? payload.status
                : pick(source.state, source.phase, source.engine_state, this.simulationStatus.state);
            const state = this.normalizeSimulationState(stateValue, source);
            const mode = pick(source.mode, source.simulation_mode, this.simulationStatus.mode, this.simulationConfig.mode) === 'full'
                ? 'full'
                : 'quick';
            const speed = Number(pick(source.speed, source.playback_speed, this.simulationStatus.speed, 1)) === 2 ? 2 : 1;
            const message = String(pick(source.message, source.detail, source.reason, source.error, '') || '');
            const pauseReason = String(pick(source.pause_reason, source.pauseReason, '') || '');
            const rawEvents = pick(source.recent_events, source.recentEvents, source.events);
            const recentEvents = Array.isArray(rawEvents)
                ? rawEvents.slice(-10).map((event, index) => this.normalizeSimulationEvent(event, index))
                : this.simulationStatus.recentEvents;

            this.simulationStatus = Object.assign({}, this.simulationStatus, {
                state,
                mode,
                speed,
                elapsed: Number.isFinite(elapsed) ? Math.max(0, elapsed) : 0,
                remaining: Number.isFinite(remaining) ? Math.max(0, remaining) : 0,
                duration: Number.isFinite(duration) && duration > 0 ? duration : fallbackDuration,
                message,
                recentEvents,
                lastFrameAt: isFrame ? new Date().toISOString() : this.simulationStatus.lastFrameAt
            });

            if (source.features && typeof source.features === 'object') {
                this.simulationConfig.features = Object.assign({}, this.simulationConfig.features, source.features);
            }
            if (source.mode !== undefined || source.simulation_mode !== undefined) {
                this.simulationConfig.mode = mode;
            }
            if (source.speed !== undefined || source.playback_speed !== undefined) {
                this.simulationConfig.speed = speed;
            }

            this.applySimulationRobotFrame(source);
            if (state === 'running' || state === 'paused' || state === 'completed' || state === 'idle') {
                this.simulationUiMessage = '';
            }
            if (state === 'running') {
                this.simulationManualOverride = false;
            }
            if (state === 'paused' && ['manual_position', 'manual_drag', 'position_override'].includes(pauseReason)) {
                this.simulationManualOverride = true;
            }
            if (state === 'idle' && Number(this.simulationStatus.elapsed) === 0) {
                this.simulationManualOverride = false;
            }
            this.$nextTick(() => this.drawMinimap());
        },
        normalizeSimulationEvent(event, index) {
            if (typeof event === 'string' || typeof event === 'number') {
                return {
                    key: `event-${index}-${String(event)}`,
                    message: String(event),
                    timeLabel: ''
                };
            }

            const value = event && typeof event === 'object' ? event : {};
            const message = value.message
                ?? value.text
                ?? value.title
                ?? value.label
                ?? value.description
                ?? value.name
                ?? value.event
                ?? (value.event_id !== undefined ? `Event ${value.event_id}` : '赛事状态更新');
            const seconds = Number(value.elapsed ?? value.elapsed_sec ?? value.at_sec ?? value.time_sec);
            const timestamp = value.timestamp ?? value.time;
            let timeLabel = '';
            if (Number.isFinite(seconds)) {
                timeLabel = `${this.formatSimulationTime(seconds)} `;
            } else if (timestamp) {
                const date = new Date(timestamp);
                if (!Number.isNaN(date.getTime())) {
                    timeLabel = `${date.toLocaleTimeString()} `;
                }
            }
            return {
                key: String(value.id ?? value.key ?? value.event_id ?? `event-${index}-${message}`),
                message: String(message),
                timeLabel
            };
        },
        applySimulationRobotFrame(source) {
            if (Array.isArray(source.positions)) {
                this.positions = this.mergePositionsPreservingEdits(source.positions);
            }

            let robots = source.robots ?? source.robot_states ?? source.robotStates;
            if (!robots || (typeof robots !== 'object' && !Array.isArray(robots))) {
                return;
            }

            let entries;
            if (Array.isArray(robots)) {
                entries = robots.map((robot, index) => ({ key: index, robot }));
            } else {
                entries = Object.entries(robots).map(([key, robot]) => ({ key, robot }));
            }

            const nextPositions = this.positions.map(position => Object.assign({}, position));
            const nextHealth = Array.isArray(this.globalUnitStatus.robot_health)
                ? this.globalUnitStatus.robot_health.slice()
                : Array(this.robotIds.length).fill(0);
            const nextMaximum = Array.isArray(this.globalUnitStatus.robot_max_hp)
                ? this.globalUnitStatus.robot_max_hp.slice()
                : Array(this.robotIds.length).fill(600);
            let changedPosition = false;
            let changedHealth = false;

            entries.forEach(({ key, robot }, fallbackIndex) => {
                if (!robot || typeof robot !== 'object') {
                    return;
                }

                const rawRobotId = robot.robot_id ?? robot.robotId ?? robot.id ?? key;
                const robotId = Number(rawRobotId);
                let index = this.robotIds.findIndex(id => Number(id) === robotId);
                if (index < 0 && Number.isInteger(Number(robot.index))) {
                    index = Number(robot.index);
                }
                if (index < 0 && Array.isArray(robots)) {
                    index = fallbackIndex;
                }
                if (index < 0 || index >= this.robotIds.length) {
                    return;
                }

                const pose = robot.position && typeof robot.position === 'object'
                    ? robot.position
                    : (robot.pose && typeof robot.pose === 'object' ? robot.pose : robot);
                const x = Number(pose.x ?? pose.position_x ?? pose.pos_x);
                const y = Number(pose.y ?? pose.position_y ?? pose.pos_y);
                const angle = Number(pose.angle ?? pose.yaw ?? pose.heading);
                if (Number.isFinite(x) && Number.isFinite(y)) {
                    nextPositions[index] = Object.assign({}, nextPositions[index], {
                        x,
                        y,
                        angle: Number.isFinite(angle) ? angle : Number(nextPositions[index].angle || 0)
                    });
                    changedPosition = true;
                }

                const hp = Number(robot.hp ?? robot.health ?? robot.current_hp ?? robot.current_health);
                const maxHp = Number(robot.max_hp ?? robot.maximum_hp ?? robot.max_health);
                if (Number.isFinite(hp)) {
                    nextHealth[index] = Math.max(0, hp);
                    changedHealth = true;
                }
                if (Number.isFinite(maxHp) && maxHp > 0) {
                    nextMaximum[index] = maxHp;
                    changedHealth = true;
                }
            });

            if (changedPosition) {
                this.positions = nextPositions;
            }
            if (changedHealth) {
                this.globalUnitStatus = Object.assign({}, this.globalUnitStatus, {
                    robot_health: nextHealth,
                    robot_max_hp: nextMaximum
                });
            }
        },
        formatSimulationTime(value) {
            const seconds = Math.max(0, Math.round(Number(value) || 0));
            const minutes = Math.floor(seconds / 60);
            return `${String(minutes).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
        },
        formatSimulationTimestamp(value) {
            const date = new Date(value);
            return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString();
        },
        buildTeamHpSummary(team) {
            const robots = this.getTeamRobotIds(team).map((id) => {
                const index = this.robotIds.findIndex(robotId => Number(robotId) === Number(id));
                const current = index >= 0 ? Number(this.globalUnitStatus.robot_health[index] ?? 0) : 0;
                const maximum = index >= 0 ? Math.max(1, Number(this.globalUnitStatus.robot_max_hp[index] ?? 600)) : 600;
                return {
                    id,
                    current: Math.max(0, Math.round(current)),
                    maximum: Math.round(maximum),
                    percent: Math.max(0, Math.min(100, current / maximum * 100))
                };
            });
            const current = robots.reduce((sum, robot) => sum + robot.current, 0);
            const maximum = robots.reduce((sum, robot) => sum + robot.maximum, 0);
            return {
                robots,
                current,
                maximum,
                percent: maximum > 0 ? Math.max(0, Math.min(100, current / maximum * 100)) : 0
            };
        },
        async toggleMapFullscreen() {
            const stage = document.getElementById('simulationStage');
            if (!stage) {
                return;
            }

            try {
                const fullscreenElement = document.fullscreenElement || document.webkitFullscreenElement;
                if (fullscreenElement === stage) {
                    if (document.exitFullscreen) {
                        await document.exitFullscreen();
                    } else if (document.webkitExitFullscreen) {
                        document.webkitExitFullscreen();
                    }
                } else if (stage.requestFullscreen) {
                    await stage.requestFullscreen();
                } else if (stage.webkitRequestFullscreen) {
                    stage.webkitRequestFullscreen();
                } else {
                    this.simulationUiMessage = '当前浏览器不支持地图全屏功能';
                }
            } catch (error) {
                this.simulationUiMessage = `无法切换全屏：${error && error.message ? error.message : '浏览器拒绝了请求'}`;
            }
        },
        startEditRobotDetail(index) {
            this.$set(this.editingRobotDetailIndices, index, true);
        },
        finishEditRobotDetail(index) {
            this.$set(this.editingRobotDetailIndices, index, false);
        },
        startEditRobotPose(index) {
            this.$set(this.editingRobotPoseIndices, index, true);
        },
        finishEditRobotPose(index) {
            this.$set(this.editingRobotPoseIndices, index, false);
        },
        mergeGlobalUnitStatusPreservingEdits(incomingStatus = {}) {
            const merged = Object.assign({}, this.globalUnitStatus, incomingStatus);
            const detailKeys = ['robot_health', 'robot_bullets', 'robot_level', 'robot_heat', 'robot_power'];

            detailKeys.forEach((key) => {
                if (!Array.isArray(merged[key])) {
                    return;
                }
                merged[key] = merged[key].slice();
                this.editingRobotDetailIndices.forEach((isEditing, index) => {
                    if (isEditing && Array.isArray(this.globalUnitStatus[key])) {
                        merged[key][index] = this.globalUnitStatus[key][index];
                    }
                });
            });

            return merged;
        },
        mergePositionsPreservingEdits(incomingPositions) {
            if (!Array.isArray(incomingPositions)) {
                return this.positions;
            }

            return incomingPositions.map((incomingPose, index) => {
                const currentPose = this.positions[index] || { x: 0, y: 0, angle: 0 };
                if (this.editingRobotPoseIndices[index]) {
                    return Object.assign({}, incomingPose, {
                        angle: currentPose.angle
                    });
                }
                return incomingPose;
            });
        },
        parseNumberList(text) {
            return String(text || '')
                .split(',')
                .map(value => Number(String(value).trim()))
                .filter(value => Number.isFinite(value))
                .map(value => Math.trunc(value));
        },
        formatNumberList(values) {
            return Array.isArray(values) ? values.join(', ') : '';
        },
        eventRobotLabel(id) {
            return id ? `${this.getRobotLabel(id)}（${id}）` : '未选择';
        },
        getRobotLabel(robotId) {
            const normalized = Number(robotId);
            if (normalized >= 100) {
                return `蓝${normalized - 100} ${this.getRobotRole(normalized)}`;
            }
            return `红${normalized} ${this.getRobotRole(normalized)}`;
        },
        getRobotRole(robotId) {
            const roles = { 1: '重装', 2: '保留', 3: '步兵', 4: '步兵', 5: '步兵', 6: '空中', 7: '哨兵',
                8: '飞镖', 9: '雷达', 10: '基地', 11: '前哨' };
            return roles[Number(robotId) % 100] || '未迁移角色';
        },
        setBasicRobotField(index, key, input) {
            // Another console may have updated a different cell while this row had focus.
            if (!input.value || !input.reportValidity()) return;
            this.sendCommand('set_basic_robot_values', { robot_index: index, [key]: input.valueAsNumber });
        },
        applyBaseGameStatus() {
            const fields = Object.keys(this.baseGameEdits);
            if (!fields.length || !this.runeScenarioReady) return;
            const payload = Object.fromEntries(fields.map(key => [key, this.baseGameForm[key]]));
            payload.expected_generation = this.runeScenario.generation;
            this.sendGameStatusCommand('set_base_game_status', payload, () => {
                for (const key of fields) {
                    if (this.baseGameForm[key] === payload[key]) this.$delete(this.baseGameEdits, key);
                }
                this.syncGameStatusEdits();
            });
        },
        syncGameStatusEdits() {
            for (const key of Object.keys(this.baseGameForm)) {
                if (!this.baseGameEdits[key]) this.baseGameForm[key] = this.gameStatus[key];
            }
        },
        sendGameStatusCommand(command, fields = {}, onSaved = null, errorKey = 'baseInputError') {
            if (!this.gameStatusReady || !socket.connected) return;
            const expected_round = this.gameStatus.current_round;
            const connection = socket.id;
            this[errorKey] = '';
            const packet = { command, ...fields, expected_round };
            const handleReply = reply => {
                if (socket.id !== connection || this.gameStatus.current_round !== expected_round) return;
                if (command === 'set_base_game_status' && fields.expected_generation !== this.runeScenario.generation) return;
                if (!reply?.ok) {
                    this[errorKey] = reply?.error || '比赛状态未应用';
                    return;
                }
                onSaved?.();
            };
            if (command === 'set_base_game_status') {
                socket.volatile.timeout(5000).emit('referee_command', packet, (error, reply) =>
                    handleReply(error ? { error: '未收到回执，请核对比赛时间' } : reply));
            } else {
                socket.emit('referee_command', packet, handleReply);
            }
        },
        getTeamRobotIds(team) {
            return team === 'blue'
                ? [101, 103, 104, 105, 106, 107]
                : [1, 3, 4, 5, 6, 7];
        },
        getTeamRobotCards(team) {
            return this.getTeamRobotIds(team)
                .map((robotId) => ({
                    robotId,
                    index: this.robotIds.indexOf(robotId)
                }))
                .filter((card) => card.index >= 0);
        },
        getRobotMaxHp(index) {
            const values = this.globalUnitStatus.robot_max_hp || [];
            return Number(values[index] ?? 600);
        },
        robotHpPercent(index) {
            const maximum = this.getRobotMaxHp(index);
            const current = this.globalUnitStatus.robot_health[index] || 0;
            return maximum > 0 ? Math.min(100, Math.max(0, current / maximum * 100)) : 0;
        },
        getBaseHp(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            const key = `${teamName}_base_health`;
            return this.globalUnitStatus[key] ?? this.globalUnitStatus.base_health ?? 0;
        },
        getBaseStatus(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            const key = `${teamName}_base_status`;
            return Number(this.globalUnitStatus[key] ?? this.globalUnitStatus.base_status ?? 0);
        },
        getBaseShield(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            const key = `${teamName}_base_shield`;
            return Number(this.globalUnitStatus[key] ?? this.globalUnitStatus.base_shield ?? 0);
        },
        getOutpostHp(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            const key = `${teamName}_outpost_health`;
            return this.globalUnitStatus[key] ?? this.globalUnitStatus.outpost_health ?? 0;
        },
        getOutpostStatus(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            const key = `${teamName}_outpost_status`;
            return Number(this.globalUnitStatus[key] ?? this.globalUnitStatus.outpost_status ?? 0);
        },
        getRuneInfo(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            return this.refereeInfoByTeam[teamName] || this.refereeInfo;
        },
        getDartStatus(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            return this.dartStatusByTeam[teamName] || this.dartStatus;
        },
        getDartTargetName(targetId) {
            return this.dartTargets[Number(targetId)] || `目标 ${Number(targetId) || 0}`;
        },
        getBuffTypeName(buffType) {
            const option = this.buffPresetOptions.find((item) => Number(item.buff_type) === Number(buffType));
            return option ? option.label : `类型 ${Number(buffType) || 0}`;
        },
        getSentryPostureName(postureId) {
            const option = this.sentryPostureOptions.find((item) => Number(item.value) === Number(postureId));
            return option ? option.label.replace(/^\d+:\s*/, '') : `姿态 ${Number(postureId) || 0}`;
        },
        getSentryCommandName(commandId) {
            const option = this.sentryCommandOptions.find((item) => Number(item.value) === Number(commandId));
            return option ? option.label : `指令 ${Number(commandId) || 0}`;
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
        toNonNegativeInt(value) {
            const normalized = Number(value);
            if (!Number.isFinite(normalized)) {
                return 0;
            }
            return Math.max(0, Math.trunc(normalized));
        },
        toStatusFloat(value, fallback = 0) {
            const normalized = Number(value);
            if (!Number.isFinite(normalized)) {
                return Number(fallback) || 0;
            }
            return normalized;
        },
        syncRobotStaticStatusFormFromState(state = {}) {
            this.isSyncingRobotStaticStatusForm = true;
            this.robotStaticStatusForm = Object.assign({}, this.robotStaticStatusForm, {
                connection_state: Number(state.connection_state ?? 1),
                field_state: Number(state.field_state ?? 0),
                alive_state: Number(state.alive_state ?? 1),
                robot_id: Number(state.robot_id ?? this.currentRobotId ?? 1),
                robot_type: Number(state.robot_type ?? ((state.robot_id ?? this.currentRobotId ?? 1) % 100)),
                performance_system_shooter: Number(state.performance_system_shooter ?? 1),
                performance_system_chassis: Number(state.performance_system_chassis ?? 1),
                level: Number(state.level ?? 1)
            });
            // Vue's deep watcher runs on the next tick. Keep the guard set
            // until that watcher has observed this programmatic synchronization.
            this.$nextTick(() => { this.isSyncingRobotStaticStatusForm = false; });
        },
        resetDynamicEdits(feedback = '') {
            this.robotDynamicEdits = {};
            this.teamFireRateEdits = {};
            this.robotDynamicBusy = false;
            this.robotDynamicFeedback = feedback;
        },
        dynamicFieldId(key) {
            return 'robot-' + key.replaceAll('_', '-');
        },
        dynamicInput(key) {
            const saved = this.robotDynamicStatus[key];
            if (key === 'last_projectile_fire_rate') return this.robotDynamicEdits[key] ?? this.float32Value(saved) ?? '';
            return this.robotDynamicEdits[key] ?? (typeof saved === 'boolean' ? Number(saved) : saved) ?? '';
        },
        savedDynamicFlag(key) {
            const saved = this.robotDynamicStatus[key];
            return saved == null ? '—' : (saved ? '是' : '否');
        },
        editDynamicField(key, value) {
            this.$set(this.robotDynamicEdits, key, value);
            this.robotDynamicFeedback = '';
        },
        syncRobotModuleStatusFormFromState(state = {}) {
            this.isSyncingRobotModuleStatusForm = true;
            this.robotModuleStatusForm = Object.fromEntries(this.robotModuleFields.map(field =>
                [field.key, state[field.key] == null ? '' : String(state[field.key])]));
            // Vue's deep watcher runs on the next tick. Keep the guard set
            // until that watcher has observed this programmatic synchronization.
            this.$nextTick(() => { this.isSyncingRobotModuleStatusForm = false; });
        },
        isRobotStaticStatusFormEqual(state = {}) {
            return Number(state.connection_state ?? 1) === Number(this.robotStaticStatusForm.connection_state)
                && Number(state.field_state ?? 0) === Number(this.robotStaticStatusForm.field_state)
                && Number(state.alive_state ?? 1) === Number(this.robotStaticStatusForm.alive_state)
                && Number(state.robot_id ?? this.currentRobotId ?? 1) === Number(this.robotStaticStatusForm.robot_id)
                && Number(state.robot_type ?? ((state.robot_id ?? this.currentRobotId ?? 1) % 100)) === Number(this.robotStaticStatusForm.robot_type)
                && Number(state.performance_system_shooter ?? 1) === Number(this.robotStaticStatusForm.performance_system_shooter)
                && Number(state.performance_system_chassis ?? 1) === Number(this.robotStaticStatusForm.performance_system_chassis)
                && Number(state.level ?? 1) === Number(this.robotStaticStatusForm.level);
        },
        isRobotModuleStatusFormEqual(state = {}) {
            return this.robotModuleFields.every(field =>
                (state[field.key] == null ? '' : String(state[field.key])) === this.robotModuleStatusForm[field.key]);
        },
        isRobotModuleApplicable(field) {
            return field.roles.includes(Number(this.statusRobotId) % 100);
        },
        activateRune() {
            if (!this.runeManualEnabled) return;
            this.isEditingRuneMetrics = false;
            this.runeEditRevision++;
            this.submitEvent({ command: 'activate_rune', team: this.runeTeam, rune_type: Number(this.runeType) },
                'runeFinishFeedback', '已开始模拟激活');
        },
        finishactivateRune() {
            if (!this.runeManualEnabled) return;
            this.runeEditRevision++;
            const large = this.runeType === 2;
            this.submitEvent({ command: 'finish_activate_rune', team: this.runeTeam,
                rune_type: this.runeType, ...(large ? this.runeInputs : {}) },
                'runeFinishFeedback', reply => large && !reply.submitted_events.includes(3)
                    ? '已按原成绩补发事件 4'
                    : `已完成激活并提交事件 ${reply.submitted_events.join('、')}`);
        },
        resetactivateRune() {
            if (!this.runeManualEnabled) return;
            this.isEditingRuneMetrics = false;
            this.runeEditRevision++;
            this.submitEvent({ command: 'reset_activate_rune', team: this.runeTeam, rune_type: Number(this.runeType) },
                'runeFinishFeedback', '已重置模拟机关');
        },
        startAirSupport(team, mode = 'free') {
            const teamName = team === 'blue' ? 'blue' : 'red';
            this.sendCommand('start_air_support', {
                team,
                mode,
                duration_sec: Number(this.airSupportDraft[`${teamName}_default_time`] ?? 30)
            });
        },
        stopAirSupport(team) {
            this.sendCommand('stop_air_support', { team });
        },
        resetAirSupportCost(team) {
            this.sendCommand('reset_air_support_cost', { team });
        },
        setAirSupportStatusSync(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            this.sendCommand('set_air_support_status_sync', {
                team: teamName,
                airsupport_status: Number(this.airSupportDraft[`${teamName}_status`] ?? 0),
                left_time: Number(this.airSupportDraft[`${teamName}_left_time`] ?? 0),
                cost_coins: Number(this.airSupportDraft[`${teamName}_cost_coins`] ?? 0),
                is_being_targeted: Number(this.airSupportDraft[`${teamName}_is_being_targeted`] ?? 0),
                shooter_status: Number(this.airSupportDraft[`${teamName}_shooter_status`] ?? 1)
            });
        },
        syncAirSupportDraft(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            this.airSupportDraft[`${teamName}_status`] = Number(this.airSupport[`${teamName}_status`] ?? 0);
            this.airSupportDraft[`${teamName}_left_time`] = Number(this.airSupport[`${teamName}_left_time`] ?? 0);
            this.airSupportDraft[`${teamName}_default_time`] = Number(this.airSupport[`${teamName}_default_time`] ?? 30);
            this.airSupportDraft[`${teamName}_cost_coins`] = Number(this.airSupport[`${teamName}_cost_coins`] ?? 0);
            this.airSupportDraft[`${teamName}_is_being_targeted`] = Number(this.airSupport[`${teamName}_is_being_targeted`] ?? 0);
            this.airSupportDraft[`${teamName}_shooter_status`] = Number(this.airSupport[`${teamName}_shooter_status`] ?? 1);
        },
        triggerAirSupportCountered(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            const isCountered = Number(this.airSupport[`${teamName}_shooter_status`] ?? 1) === 2;
            this.sendCommand('trigger_air_support_countered', { team });
            this.airSupport[`${teamName}_shooter_status`] = isCountered ? 1 : 2;
            this.airSupport[`${teamName}_is_being_targeted`] = isCountered ? 0 : 1;
        },
        setDartGateStatus(openState = 2, targetId = 2) {
            // 先在本地保存对应队伍的状态，避免 UI 与 state 不一致
            const teamName = this.dartGateTeam === 'blue' ? 'blue' : 'red';
            const next = Object.assign({}, this.dartStatusByTeam[teamName] || this.dartStatus);
            next.target_id = Number(targetId);
            next.open = Number(openState);
            this.dartStatusByTeam = Object.assign({}, this.dartStatusByTeam, { [teamName]: next });
            // 始终发送到后端以保证 state_manager 能接收到并更新状态
            this.sendCommand('set_dart_gate_status', {
                team: teamName,
                target_id: targetId,
                open_state: openState
            });
        },
        setDartTarget(targetId) {
            // 先在本地保存对应队伍的目标选择
            const teamName = this.dartGateTeam === 'blue' ? 'blue' : 'red';
            const next = Object.assign({}, this.dartStatusByTeam[teamName] || this.dartStatus);
            next.target_id = Number(targetId);
            this.dartStatusByTeam = Object.assign({}, this.dartStatusByTeam, { [teamName]: next });
            // 始终向后端发送选择的目标以保持 state 的单一来源
            this.sendCommand('set_dart_target', {
                team: teamName,
                target_id: Number(targetId)
            });
        },
        resetMechanismForm(generation, feedback) {
            this.mechanismGeneration = generation;
            this.mechanismRequestId++;
            this.mechanismBusy = false;
            this.mechanismDirty = false;
            this.mechanismRequestedPublishing = null;
            this.globalSpecialMechanism = null;
            this.mechanismIds = '';
            this.mechanismTimes = '';
            this.mechanismFeedback = feedback;
        },
        saveMechanism() {
            const parseList = (text, min, max, label) => {
                if (!text.trim()) return [];
                return text.split(/[,，]/).map(token => {
                    const value = Number(token.trim());
                    if (!/^[+-]?\d+$/.test(token.trim()) || value < min || value > max) {
                        throw new Error(`${label}请填 ${min} 到 ${max} 的整数，多项用逗号分隔`);
                    }
                    return value;
                });
            };
            try {
                const ids = parseList(this.mechanismIds, 0, 4294967295, '机制编号');
                const times = parseList(this.mechanismTimes, -2147483648, 2147483647, '对应秒数');
                if (ids.length !== times.length) throw new Error('机制编号与对应秒数的个数必须相同');
                this.sendMechanismCommand('set_global_special_mechanism', { mechanism_id: ids, mechanism_time_sec: times });
            } catch (error) {
                this.mechanismFeedback = error.message;
            }
        },
        sendMechanismCommand(command, payload) {
            if (!this.connected || this.mechanismBusy || this.mechanismGeneration == null) return;
            this.mechanismBusy = true;
            this.mechanismFeedback = '正在保存…';
            if (command === 'set_global_special_mechanism_publishing') this.mechanismRequestedPublishing = payload.enabled;
            const requestId = ++this.mechanismRequestId;
            socket.timeout(5000).emit('referee_command',
                { command, ...payload, expected_generation: this.mechanismGeneration }, (error, reply) => {
                    if (requestId !== this.mechanismRequestId) return;
                    this.mechanismBusy = false;
                    this.mechanismRequestedPublishing = null;
                    if (error || !reply || !reply.ok) {
                        this.mechanismFeedback = error ? '保存超时，请检查连接后重试' : reply?.error || '保存失败';
                        return;
                    }
                    // A success ACK can arrive before the next console-state broadcast.
                    if (command === 'set_global_special_mechanism') {
                        this.globalSpecialMechanism = payload;
                        this.mechanismDirty = false;
                    } else {
                        this.mechanismPublishing = payload.enabled;
                    }
                    this.mechanismFeedback = this.mechanismPublishing ? '已保存，有样本时按 1 Hz 发布' : '已保存，机制计时周期发布已暂停';
                });
        },
        resetRespawnForm(feedback) {
            this.respawnRequestId++;
            this.respawnBusy = false;
            this.respawnDirty = false;
            this.respawnForm = {};
            this.respawnRequestedPublishing = null;
            this.respawnFeedback = feedback;
        },
        editRespawnStatus() {
            this.respawnDirty = true;
            this.respawnFeedback = '复活状态尚未保存';
        },
        saveRespawnStatus() {
            const payload = { robot_id: this.statusRobotId, expected_generation: this.injuryFormGeneration };
            for (const { key, label, boolean } of this.respawnFields) {
                const raw = this.respawnForm[key];
                if (raw == null || raw === '') continue;
                if (boolean) {
                    payload[key] = raw === 'true';
                } else {
                    if (!/^\d+$/.test(raw) || Number(raw) > 4294967295) {
                        this.respawnFeedback = label + '应为 0 到 4294967295 的整数，也可以留空';
                        return;
                    }
                    payload[key] = Number(raw);
                }
            }
            this.sendRespawnCommand('set_robot_respawn_status', payload);
        },
        sendRespawnCommand(command, payload) {
            if (!this.connected || this.respawnBusy || this.injuryFormGeneration == null) return;
            this.respawnBusy = true;
            this.respawnFeedback = '正在保存…';
            if (command === 'set_robot_respawn_publishing') this.respawnRequestedPublishing = payload.enabled;
            const requestId = ++this.respawnRequestId;
            socket.timeout(5000).emit('referee_command', { command, ...payload }, (error, reply) => {
                if (requestId !== this.respawnRequestId) return;
                this.respawnBusy = false;
                this.respawnRequestedPublishing = null;
                if (error || !reply || !reply.ok) {
                    this.respawnFeedback = error ? '保存超时，请检查连接后重试' : (reply && reply.error) || '保存失败';
                    return;
                }
                if (command === 'set_robot_respawn_status') {
                    this.respawnDirty = false;
                    this.respawnFeedback = this.respawnPublishing
                        ? '已保存，有样本时按 1 Hz 发布' : '已保存，复活状态周期发布已暂停';
                } else {
                    this.respawnPublishing = payload.enabled;
                    const status = payload.enabled ? '有样本时按 1 Hz 发布上次保存的内容' : '复活状态周期发布已暂停';
                    this.respawnFeedback = this.respawnDirty ? '复活状态尚未保存，' + status : status;
                }
            });
        },
        sendRobotInjuryStat() {
            const payload = { robot_id: this.statusRobotId, expected_generation: this.injuryFormGeneration };
            for (const { key, label } of this.robotInjuryFields) {
                const raw = this.robotInjuryForm[key];
                if (raw == null || raw === '') continue;
                if (!/^\d+$/.test(raw) || Number(raw) > 4294967295) {
                    this.robotInjuryFeedback = label + '应为 0 到 4294967295 的整数，也可以留空';
                    return;
                }
                payload[key] = Number(raw);
            }
            this.sendInjuryCommand('set_robot_injury_stat', payload);
        },
        sendInjuryCommand(command, payload) {
            if (!this.connected || this.robotInjuryBusy) return;
            this.robotInjuryBusy = true;
            this.robotInjuryFeedback = '正在保存…';
            const generation = this.injuryFormGeneration;
            socket.timeout(5000).emit('referee_command', { command, ...payload }, (error, reply) => {
                this.robotInjuryBusy = false;
                if (generation !== this.injuryFormGeneration) return;
                if (error || !reply || !reply.ok) {
                    this.robotInjuryFeedback = error ? '保存超时，请检查连接后重试' : (reply && reply.error) || '保存失败';
                    return;
                }
                if (command === 'set_robot_injury_stat') this.robotInjuryDirty = false;
                const enabled = command === 'set_robot_injury_publishing' ? payload.enabled : this.robotInjuryPublishing;
                this.robotInjuryFeedback = enabled ? '已保存，有样本时按 1 Hz 发布' : '已保存，伤害统计周期发布已暂停';
            });
        },
        clampPathPlanIntention(value) {
            const normalized = Math.trunc(Number(value) || 1);
            return Math.max(1, Math.min(3, normalized));
        },
        clampPathPlanSenderId(value) {
            const normalized = Math.trunc(Number(value) || 7);
            return normalized > 0 ? normalized : 7;
        },
        clampPathPlanOffset(value) {
            const normalized = Math.trunc(Number(value) || 0);
            return Math.max(-128, Math.min(127, normalized));
        },
        getPathPlanBoundsDm() {
            return {
                width: Math.max(1, Math.round(Number(this.mapWidth || 28) * 10)),
                height: Math.max(1, Math.round(Number(this.mapHeight || 15) * 10))
            };
        },
        normalizeCanvasCoordinate(value, maxValue) {
            const normalized = Math.trunc(Number(value) || 0);
            return Math.max(this.pathPlanPadding, Math.min(maxValue - this.pathPlanPadding, normalized));
        },
        clampPathPlanDmX(value) {
            const bounds = this.getPathPlanBoundsDm();
            const normalized = Math.trunc(Number(value) || 0);
            return Math.max(0, Math.min(bounds.width, normalized));
        },
        clampPathPlanDmY(value) {
            const bounds = this.getPathPlanBoundsDm();
            const normalized = Math.trunc(Number(value) || 0);
            return Math.max(0, Math.min(bounds.height, normalized));
        },
        pathPlanDmToCanvas(dmX, dmY) {
            const bounds = this.getPathPlanBoundsDm();
            const drawableWidth = this.pathPlanWidth - this.pathPlanPadding * 2;
            const drawableHeight = this.pathPlanHeight - this.pathPlanPadding * 2;
            return {
                x: this.pathPlanPadding + (this.clampPathPlanDmX(dmX) / bounds.width) * drawableWidth,
                y: this.pathPlanPadding + (1 - this.clampPathPlanDmY(dmY) / bounds.height) * drawableHeight
            };
        },
        pathPlanCanvasToDm(canvasX, canvasY) {
            const bounds = this.getPathPlanBoundsDm();
            const drawableWidth = this.pathPlanWidth - this.pathPlanPadding * 2;
            const drawableHeight = this.pathPlanHeight - this.pathPlanPadding * 2;
            const normalizedX = (this.normalizeCanvasCoordinate(canvasX, this.pathPlanWidth) - this.pathPlanPadding) / drawableWidth;
            const normalizedY = (this.normalizeCanvasCoordinate(canvasY, this.pathPlanHeight) - this.pathPlanPadding) / drawableHeight;
            return {
                x: this.clampPathPlanDmX(Math.round(normalizedX * bounds.width)),
                y: this.clampPathPlanDmY(Math.round((1 - normalizedY) * bounds.height))
            };
        },
        hasRobotPathPlanGeometry(info = {}) {
            const startX = Number(info.start_pos_x || 0);
            const startY = Number(info.start_pos_y || 0);
            const offsetX = Array.isArray(info.offset_x) ? info.offset_x : [];
            const offsetY = Array.isArray(info.offset_y) ? info.offset_y : [];
            return startX !== 0
                || startY !== 0
                || offsetX.some(value => Number(value || 0) !== 0)
                || offsetY.some(value => Number(value || 0) !== 0);
        },
        getDefaultRobotPathPlanPoints() {
            const defaultPointsDm = [
                { x: 20, y: 20 },
                { x: 60, y: 20 },
                { x: 110, y: 45 },
                { x: 160, y: 90 }
            ];
            return defaultPointsDm.map(point => this.pathPlanDmToCanvas(point.x, point.y));
        },
        buildRobotPathPlanPoints(info = {}) {
            if (!this.hasRobotPathPlanGeometry(info)) {
                return this.getDefaultRobotPathPlanPoints().map(point => Object.assign({}, point));
            }

            const startX = this.clampPathPlanDmX(info.start_pos_x);
            const startY = this.clampPathPlanDmY(info.start_pos_y);
            const offsetX = Array.isArray(info.offset_x) ? info.offset_x : [];
            const offsetY = Array.isArray(info.offset_y) ? info.offset_y : [];
            const points = [this.pathPlanDmToCanvas(startX, startY)];

            for (let i = 0; i < 3; i += 1) {
                const dx = this.clampPathPlanOffset(offsetX[i] ?? 0);
                const dy = this.clampPathPlanOffset(offsetY[i] ?? 0);
                points.push(this.pathPlanDmToCanvas(startX + dx, startY + dy));
            }

            return points;
        },
        syncRobotPathPlanFormFromPoints() {
            const points = (Array.isArray(this.robotPathPlanPoints) ? this.robotPathPlanPoints : [])
                .slice(0, 4)
                .map(point => ({
                    x: this.normalizeCanvasCoordinate(point.x, this.pathPlanWidth),
                    y: this.normalizeCanvasCoordinate(point.y, this.pathPlanHeight)
                }));
            while (points.length < 4) {
                const fallback = this.getDefaultRobotPathPlanPoints()[points.length];
                points.push(Object.assign({}, fallback));
            }

            this.robotPathPlanPoints = points;
            const startPoint = points[0];
            const startDm = this.pathPlanCanvasToDm(startPoint.x, startPoint.y);
            const offsetX = [];
            const offsetY = [];
            for (let i = 1; i < points.length; i += 1) {
                const pointDm = this.pathPlanCanvasToDm(points[i].x, points[i].y);
                offsetX.push(this.clampPathPlanOffset(pointDm.x - startDm.x));
                offsetY.push(this.clampPathPlanOffset(pointDm.y - startDm.y));
            }

            this.robotPathPlanForm = Object.assign({}, this.robotPathPlanForm, {
                intention: this.clampPathPlanIntention(this.robotPathPlanForm.intention),
                sender_id: this.clampPathPlanSenderId(this.robotPathPlanForm.sender_id),
                start_pos_x: startDm.x,
                start_pos_y: startDm.y,
                offset_x: offsetX,
                offset_y: offsetY
            });
        },
        syncRobotPathPlanEditorFromInfo(info = {}) {
            this.isSyncingRobotPathPlanForm = true;
            this.robotPathPlanForm = Object.assign({}, this.robotPathPlanForm, {
                intention: this.clampPathPlanIntention(info.intention ?? 1),
                sender_id: this.clampPathPlanSenderId(info.sender_id ?? 7)
            });
            this.robotPathPlanPoints = this.buildRobotPathPlanPoints(info);
            this.syncRobotPathPlanFormFromPoints();
            this.isSyncingRobotPathPlanForm = false;
            this.$nextTick(() => this.drawRobotPathPlanCanvas());
        },
        isRobotPathPlanStateEqual(info = {}) {
            const incomingOffsetX = Array.isArray(info.offset_x) ? info.offset_x : [];
            const incomingOffsetY = Array.isArray(info.offset_y) ? info.offset_y : [];
            const localOffsetX = Array.isArray(this.robotPathPlanForm.offset_x) ? this.robotPathPlanForm.offset_x : [];
            const localOffsetY = Array.isArray(this.robotPathPlanForm.offset_y) ? this.robotPathPlanForm.offset_y : [];

            return this.clampPathPlanIntention(info.intention ?? 1) === this.clampPathPlanIntention(this.robotPathPlanForm.intention)
                && this.clampPathPlanSenderId(info.sender_id ?? 7) === this.clampPathPlanSenderId(this.robotPathPlanForm.sender_id)
                && this.clampPathPlanDmX(info.start_pos_x ?? 0) === this.clampPathPlanDmX(this.robotPathPlanForm.start_pos_x)
                && this.clampPathPlanDmY(info.start_pos_y ?? 0) === this.clampPathPlanDmY(this.robotPathPlanForm.start_pos_y)
                && incomingOffsetX.slice(0, 3).map(value => this.clampPathPlanOffset(value)).join(',') === localOffsetX.slice(0, 3).map(value => this.clampPathPlanOffset(value)).join(',')
                && incomingOffsetY.slice(0, 3).map(value => this.clampPathPlanOffset(value)).join(',') === localOffsetY.slice(0, 3).map(value => this.clampPathPlanOffset(value)).join(',');
        },
        markRobotPathPlanDirty() {
            if (!this.isSyncingRobotPathPlanForm) {
                this.robotPathPlanDirty = true;
            }
        },
        sendRobotPathPlan() {
            this.syncRobotPathPlanFormFromPoints();
            this.robotPathPlanDirty = true;
            this.sendCommand('set_robot_path_plan', {
                intention: this.clampPathPlanIntention(this.robotPathPlanForm.intention),
                start_pos_x: Number(this.robotPathPlanForm.start_pos_x),
                start_pos_y: Number(this.robotPathPlanForm.start_pos_y),
                offset_x: [...this.robotPathPlanForm.offset_x],
                offset_y: [...this.robotPathPlanForm.offset_y],
                sender_id: this.clampPathPlanSenderId(this.robotPathPlanForm.sender_id)
            });
        },
        robotStaticValue(key) {
            const value = this.robotStaticStatus[key];
            return key === 'heat_cooldown_rate' ? this.float32Value(value) : value;
        },
        float32Value(value) {
            if (typeof value !== 'number') return value;
            // Show the shortest decimal that still gives the saved float32 sample.
            for (let digits = 1; digits <= 9; ++digits) {
                const rounded = Number(value.toPrecision(digits));
                if (Math.fround(rounded) === value) return rounded;
            }
            return value;
        },
        resetStaticDraft(feedback = '') {
            this.robotStaticStatusDirty = false;
            this.robotLimitDrafts = {};
            this.robotStaticBusy = false;
            this.robotStaticFeedback = feedback;
        },
        sendRobotStaticStatus() {
            if (!this.staticFormReady) return;
            const fields = {};
            for (const { key, label, float } of this.robotStaticLimits) {
                if (!(key in this.robotLimitDrafts)) continue;
                const draft = this.robotLimitDrafts[key];
                if (float) {
                    // Let the server validate the decimal before JSON can turn NaN/Infinity into null.
                    fields[key] = draft === '' ? null : draft;
                    continue;
                }
                if (draft !== '' && (!/^\d+$/.test(draft) || Number(draft) > 4294967295)) {
                    this.robotStaticFeedback = `${label}必须是 0～4294967295 的整数，或留空以省略`;
                    return;
                }
                fields[key] = draft === '' ? null : Number(draft);
            }
            if (this.robotStaticStatusDirty) {
                for (const [key, value] of Object.entries(this.robotStaticStatusForm)) {
                    if (value === this.robotStaticStatus[key]) continue;
                    fields[key] = this.toNonNegativeInt(value);
                }
            }
            if (!Object.keys(fields).length) return;
            const { robot_id, robot_type } = this.robotStaticStatus;
            const expected_round = this.gameStatus.current_round;
            const expected_generation = this.injuryFormGeneration;
            const connection = socket.id;
            this.robotStaticBusy = true;
            this.robotStaticFeedback = '正在保存…';
            socket.volatile.timeout(5000).emit('referee_command', {
                command: 'send_robot_static_status', ...fields, robot_id, robot_type, expected_round, expected_generation
            }, (error, reply) => {
                if (connection !== socket.id || robot_id !== this.currentRobotId
                        || expected_generation !== this.injuryFormGeneration) return;
                this.robotStaticBusy = false;
                if (error || !reply?.ok) {
                    this.robotStaticFeedback = error ? '保存超时，请检查连接后重试' : reply?.error || '静态状态未保存';
                    return;
                }
                this.robotLimitDrafts = {};
                this.robotStaticFeedback = '已保存，按 1 Hz 发布';
            });
        },
        sendRobotDynamicStatus() {
            if (!this.canSendRobotDynamicStatus) return;
            const edits = { ...this.robotDynamicEdits };
            const fields = {};
            for (const { key, label, optional, boolean, float, step } of this.robotDynamicFields) {
                if (!(key in edits)) continue;
                const text = edits[key];
                if (optional && text === '') {
                    fields[key] = null;
                } else if (float) {
                    if (key === 'last_projectile_fire_rate' && !this.validFireRate(text)) {
                        this.robotDynamicFeedback = label + '必须是 float32 范围内的非负数，或留空以省略';
                        return;
                    }
                    fields[key] = text;
                } else if (boolean) {
                    if (text !== '0' && text !== '1') {
                        this.robotDynamicFeedback = label + '选项无效，请重新选择';
                        return;
                    }
                    fields[key] = text === '1';
                } else if (optional) {
                    if (!/^\d+$/.test(text) || Number(text) > 4294967295) {
                        this.robotDynamicFeedback = label + '必须是 0～4294967295 的整数，或留空以省略';
                        return;
                    }
                    fields[key] = Number(text);
                } else {
                    fields[key] = step ? this.toStatusFloat(text, 0) : this.toNonNegativeInt(text);
                }
            }
            const robot_id = this.statusRobotId;
            const expected_generation = this.robotDynamicGeneration;
            const expected_round = this.gameStatus.current_round;
            const connection = socket.id;
            this.robotDynamicBusy = true;
            this.robotDynamicFeedback = '正在保存…';
            socket.volatile.timeout(5000).emit('referee_command', {
                command: 'send_robot_dynamic_status', robot_id, expected_round, expected_generation, ...fields
            }, (error, reply) => {
                if (connection !== socket.id || robot_id !== this.currentRobotId
                        || expected_generation !== this.robotDynamicGeneration) return;
                this.robotDynamicBusy = false;
                if (error || !reply?.ok) {
                    this.robotDynamicFeedback = error ? '保存超时，请检查连接后重试' : reply?.error || '动态状态未保存';
                    return;
                }
                for (const [key, value] of Object.entries(edits)) {
                    if (this.robotDynamicEdits[key] === value) this.$delete(this.robotDynamicEdits, key);
                }
                this.robotDynamicFeedback = '已保存，按 10 Hz 发布';
            });
        },
        sendRobotModuleStatus() {
            const payload = Object.fromEntries(this.robotModuleFields.map(field => {
                const value = this.robotModuleStatusForm[field.key];
                return [field.key, value == null || value === '' ? null : Number(value)];
            }));
            this.sendModuleCommand('send_robot_module_status', { ...payload, expected_robot_id: this.statusRobotId });
        },
        setRobotModulePublishing(enabled) {
            this.sendModuleCommand('set_robot_module_publishing', { enabled });
        },
        sendModuleCommand(command, payload) {
            if (!this.connected || this.robotModuleBusy) {
                this.robotModuleFeedback = this.connected ? '正在保存，请稍候' : '与模拟器断开，模块修改暂不可保存';
                return;
            }
            this.robotModuleBusy = true;
            this.robotModuleFeedback = '正在保存…';
            const robotId = this.statusRobotId;
            socket.timeout(5000).emit('referee_command', { command, ...payload }, (error, reply) => {
                this.robotModuleBusy = false;
                if (robotId !== this.statusRobotId) return;
                if (error || !reply || reply.ok !== true) {
                    this.robotModuleFeedback = error ? '保存超时，请检查连接后重试' : (reply && reply.error) || '保存失败';
                    return;
                }
                const publishing = command === 'set_robot_module_publishing' ? payload.enabled : this.robotModulePublishing;
                this.robotModuleFeedback = publishing ? '已保存；按 1 Hz 周期发布，客户端应在下一周期更新' : '已保存；模块周期发布已暂停，其他消息继续';
            });
        },
        sendSentryStatusSync() {
            if (!this.connected || !socket.connected) return;
            this.sentryStatusDirty = false;
            const sentryMode = Number(this.sentryStatusForm.is_weakened);
            this.sendCommand('set_sentry_status_sync', {
                posture_id: Number(this.sentryStatusForm.posture_id),
                is_weakened: sentryMode === 1,
                is_powered: sentryMode === 2
            });
        },
        resetSentryResult() {
            ++this.sentryCtrlRequest;
            this.sentryCtrlBusy = false;
            this.sentryCtrlReady = false;
            this.sentryCtrlWait = '';
            this.sentryCtrlGeneration = null;
            this.sentryCtrlMqttGeneration = null;
            this.sentryCtrlCommand = '';
            this.sentryCtrlCode = '';
            this.sentryCtrlFeedback = '';
            this.lastSentryCtrlResult = {};
        },
        sendSentryCtrlResult() {
            if (!this.canSubmitSentryResult || !socket.connected) return;
            const connection = socket.id;
            const request = ++this.sentryCtrlRequest;
            this.sentryCtrlBusy = true;
            this.sentryCtrlFeedback = '';
            socket.volatile.timeout(5000).emit('referee_command', {
                command: 'send_sentry_ctrl_result',
                command_id: this.sentryCtrlCommand,
                result_code: Number(this.sentryCtrlCode),
                expected_generation: this.sentryCtrlGeneration,
                expected_mqtt_generation: this.sentryCtrlMqttGeneration
            }, (error, reply) => {
                if (request !== this.sentryCtrlRequest || connection !== socket.id) return;
                this.sentryCtrlBusy = false;
                if (error) {
                    this.sentryCtrlFeedback = '提交超时，请核对收件记录。不会自动重发。';
                } else if (reply?.ok === true && reply.outcome === 'submitted') {
                    this.sentryCtrlFeedback = '已提交给本机 MQTT。请在订阅端核对收件。';
                } else {
                    this.sentryCtrlFeedback = reply?.error || '未确认提交，请核对收件记录。';
                }
            });
        },
        sendCustomByteBlock() {
            this.sendCommand('send_custom_byte_block', Object.assign({}, this.customByteBlockForm));
        },
        startEditRuneMetrics() {
            this.isEditingRuneMetrics = true;
            this.runeEditRevision++;
        },
        finishEditRuneMetrics(event, beginAfterSave = false) {
            if (!this.runeManualEnabled) return;
            // Completion carries both current fields. A simultaneous draft write is unnecessary.
            if (event?.relatedTarget?.closest('.rune-inputs, .rune-actions, .rune-type-selector, .team-selector, #rune-scenario-begin')) return;
            if (!socket.connected || !this.isEditingRuneMetrics) return;
            const revision = ++this.runeEditRevision;
            const connection = socket.id;
            const round = this.gameStatus.current_round;
            const team = this.runeTeam;
            const request = Object.freeze({ command: 'set_rune_metrics', team, expected_round: round,
                expected_generation: this.runeScenario.generation, ...this.runeInputs });
            if (beginAfterSave) this.runeScenarioPending = request;
            socket.volatile.timeout(5000).emit('referee_command', request, (error, reply) => {
                if (this.runeScenarioPending === request) this.runeScenarioPending = null;
                if (socket.id !== connection || this.gameStatus.current_round !== round || this.runeTeam !== team
                    || !this.isEditingRuneMetrics || this.runeEditRevision !== revision) return;
                if (error || !reply?.ok) {
                    this.runeFinishFeedback = error ? '草稿回执超时，请核对机关数据' : reply?.error || '机关草稿保存失败';
                    return;
                }
                this.isEditingRuneMetrics = false;
                this.runeFinishFeedback = '机关草稿已保存';
                if (beginAfterSave) this.sendRuneScenario('begin');
            });
        },
        getRuneStatusName(status) {
            const statusMap = {
                1: '未激活',
                2: '正在激活',
                3: '已激活'
            };
            return statusMap[status] || '未知状态';
        },
        getRunePhaseName() {
            if (Number(this.gameStatus.current_stage) !== 4) {
                return '非战斗阶段';
            }
            const elapsed = this.gameStatus.stage_elapsed_sec;
            if (!Number.isInteger(elapsed) || elapsed < 0 || elapsed >= 420) return '机关时段未知';
            return elapsed < 180 ? '小能量机关阶段' : '大能量机关阶段';
        },
        getAirSupportStatusName(status) {
            const statusMap = {
                0: '未启动',
                1: '支援中',
                2: '被锁定'
            };
            return statusMap[Number(status)] || '未知';
        },
        getDeployModeStatusName(status) {
            return Number(status) === 1 ? '已部署' : '未部署';
        },
        getWinnerSummary() {
            const redScore = Number(this.gameStatus.red_score ?? 0);
            const blueScore = Number(this.gameStatus.blue_score ?? 0);
            if (redScore > blueScore) return '红方领先';
            if (blueScore > redScore) return '蓝方领先';
            const winner = Number(this.lastGameResult.winner ?? 0);
            if (winner === 1) return '最近结算红方胜';
            if (winner === 2) return '最近结算蓝方胜';
            return '当前平局';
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
        setHp(index, hp) {
            this.sendCommand('set_hp', { robot_id: index, hp: hp });
        },
        submitBaseHealth(command, team, fields) {
            const messages = {
                published: '己方基地血量下降，已提交受击通知',
                cooldown: '血量已更新，5 秒内不重复提交受击通知',
                other_team: '对方基地血量已更新，本席无受击通知',
                updated: '基地血量已设置'
            };
            this.submitEvent({ command, team, expected_robot_id: this.currentRobotId, ...fields },
                'baseArmorFeedback', reply => messages[reply.outcome]);
        },
        setBaseHp(team, hp) {
            this.submitBaseHealth('set_base_hp', team, { hp });
        },
        changeBaseHp(team, delta) {
            this.submitBaseHealth('adjust_base_hp', team, { delta });
        },
        setBaseProtocolState(team, overrides = {}) {
            const feedback = {
                published: '对方基地护甲已展开，已提交事件 13',
                own_team: '己方基地护甲已展开，本席无展开通知',
                already_open: '护甲已处于展开状态，本次未触发事件',
                updated: '基地模拟状态已设置，未触发事件'
            };
            this.submitEvent(Object.assign({
                command: 'set_base_protocol_state', team,
                expected_robot_id: this.currentRobotId
            }, overrides), 'baseArmorFeedback', reply => feedback[reply.outcome]);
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
            const feedback = {
                published: '对方前哨站已停转，已提交事件 12',
                own_team: '己方前哨站已停转，本席无停转通知',
                already_stopped: '已处于停转状态，本次未触发事件',
                updated: '前哨站状态已设置'
            };
            this.submitEvent({ command, status, team: this.outpostTeam, expected_robot_id: this.currentRobotId },
                'outpostStatusFeedback', reply => feedback[reply.outcome]);
        },
        applyScore(team) {
            const key = team === 'blue' ? 'blue_score' : 'red_score';
            this.sendCommand('set_score', { team: team, score: this.controlValues[key] });
        },
        adjustScore(team, delta) {
            this.sendCommand('adjust_score', { team: team, delta: delta });
        },
        applyEconomy(team) {
            const key = team === 'blue' ? 'blue_economy' : 'red_economy';
            this.sendCommand('set_economy', { team, economy: Number(this.controlValues[key]) });
        },
        adjustEconomy(team, delta) {
            const key = team === 'blue' ? 'blue_economy' : 'red_economy';
            const current = Number(this.controlValues[key]);
            const next = Math.max(0, Math.min(4294967295, current + delta));
            this.sendCommand('adjust_economy', { team, delta: next - current });
        },
        setLogisticsProtocolState(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            this.sendCommand('set_logistics_protocol_state', {
                team: teamName,
                total_economy_obtained: String(this.globalLogisticsStatus[`${teamName}_total_economy_obtained`] ?? '0'),
                total_damage: Number(this.globalLogisticsStatus[`${teamName}_total_damage`] ?? 0),
                tech_level: Number(this.globalLogisticsStatus[`${teamName}_tech_level`] ?? 0),
                encryption_level: Number(this.globalLogisticsStatus[`${teamName}_encryption_level`] ?? 0)
            });
        },
        setAirSupportDuration(team) {
            const teamName = team === 'blue' ? 'blue' : 'red';
            this.sendCommand('set_air_support_duration', {
                team: teamName,
                duration_sec: Number(this.airSupportDraft[`${teamName}_default_time`] ?? 30)
            });
        },
        sendTechCoreMotionState() {
            const payload = Object.assign({}, this.techCoreMotionStateDraft);
            payload.basic_state = payload.basic_state ?? payload.status ?? 1;
            payload.status = payload.basic_state;
            this.techCoreMotionState = Object.assign({}, payload);
            this.techCoreMotionStateDraft = Object.assign({}, payload);
            this.techCoreMotionStateDirty = false;
            this.sendCommand('set_tech_core_motion_state', {
                maximum_difficulty_level: payload.maximum_difficulty_level,
                basic_state: payload.basic_state ?? payload.status,
                status: payload.status,
                putin_state: payload.putin_state,
                move_state: payload.move_state,
                rotate_state: payload.rotate_state,
                enemy_core_status: payload.enemy_core_status,
                remain_time_all: payload.remain_time_all,
                remain_time_step: payload.remain_time_step
            });
        },
        applyTechCorePreset(presetName) {
            const presets = {
                idle: { basic_state: 1 },
                moving: { basic_state: 2 },
                arrived: { basic_state: 3 },
                reset: {
                    maximum_difficulty_level: 1,
                    basic_state: 1,
                    putin_state: 0,
                    move_state: 0,
                    rotate_state: 0,
                    enemy_core_status: 0,
                    remain_time_all: 0,
                    remain_time_step: 0
                }
            };
            const patch = presets[presetName];
            if (!patch) return;
            this.techCoreMotionStateDraft = Object.assign({}, this.techCoreMotionStateDraft, patch);
            this.techCoreMotionStateDirty = true;
            this.sendTechCoreMotionState();
        },
        toggleTechCoreState(stateKey) {
            // 切换状态：0 <-> 1
            const currentValue = this.techCoreMotionStateDraft[stateKey];
            const newValue = currentValue === 1 ? 0 : 1;
            this.techCoreMotionStateDraft[stateKey] = newValue;
            this.techCoreMotionStateDirty = true;
            this.sendTechCoreMotionState();
        },
        toggleTechCoreBasicState(targetState) {
            // 切换基础状态：当前为targetState时恢复为1，否则设为targetState
            const currentValue = this.techCoreMotionStateDraft.basic_state;
            const newValue = currentValue === targetState ? 1 : targetState;
            this.techCoreMotionStateDraft.basic_state = newValue;
            this.techCoreMotionStateDirty = true;
            this.sendTechCoreMotionState();
        },
        sendDeployModeStatus(status) {
            const normalizedStatus = Number(status) === 1 ? 1 : 0;
            this.deployModeStatus = normalizedStatus;
            const team = Number(this.currentRobotId) >= 100 ? 'blue' : 'red';
            this.sendCommand('set_deploy_mode_status', {
                status: normalizedStatus,
                team
            });
        },
        // 切换指定队伍的英雄部署（仅当当前用户属于该队时才发送代表己方的 MQTT）
        toggleHeroDeploy(team, status) {
            const normalized = Number(status) === 1 ? 1 : 0;
            // 更新客户端显示状态
            this.deployStatusByTeam = Object.assign({}, this.deployStatusByTeam, { [team]: normalized });
            // 始终发送到后端以保证 state_manager 能接收到并更新状态
            this.sendCommand('set_deploy_mode_status', { team, status: normalized });
        },
        sendControlEvent() {
            const eventId = this.controlEventId;
            if (eventId === 1 && (!this.eliminationVictim || !this.eliminationKiller)) {
                this.controlEventFeedback = '请分别选择被淘汰方和淘汰方';
                return;
            }
            const payload = { command: 'send_event', event_id: eventId };
            const submitted = `已提交第 ${this.gameStatus.current_round} 局事件 ${eventId}`;
            if (eventId === 14 || eventId === 16) {
                const description = eventId === 14 ? '：重装战亡临时激活，进入强制退出缓冲期' : '';
                this.submitEvent(payload, 'controlEventFeedback', submitted + description);
                return;
            }
            payload.param = eventId === 1
                ? `${this.eliminationVictim},${this.eliminationKiller}` : this.controlEventParam;
            this.submitEvent(payload, 'controlEventFeedback', `${submitted}，参数 ${payload.param}`);
        },
        submitEvent(payload, feedback, success) {
            if (!socket.connected || this.controlEventBusy) return;
            const connection = socket.id;
            const round = this.gameStatus.current_round;
            const runeGeneration = this.runeScenario.generation;
            if (feedback === 'runeFinishFeedback') payload.expected_generation = runeGeneration;
            this.controlEventBusy = true;
            this[feedback] = '正在提交…';
            socket.volatile.timeout(5000).emit('referee_command',
                { ...payload, expected_round: round }, (error, reply) => {
                    if (socket.id !== connection) return;
                    this.controlEventBusy = false;
                    if (this.gameStatus.current_round !== round) return;
                    if (feedback === 'runeFinishFeedback' && runeGeneration !== this.runeScenario.generation) return;
                    if (feedback === 'outpostHealthFeedback' && payload.team !== this.outpostTeam) return;
                    if (feedback === 'outpostStatusFeedback' &&
                        (payload.team !== this.outpostTeam || payload.expected_robot_id !== this.currentRobotId)) return;
                    if (feedback === 'baseArmorFeedback' &&
                        (payload.team !== this.baseTeam || payload.expected_robot_id !== this.currentRobotId)) return;
                    if (feedback === 'runeFinishFeedback' &&
                        (payload.team !== this.runeTeam || payload.rune_type !== this.runeType)) return;
                    if (error || !reply?.ok) {
                        if (feedback === 'runeFinishFeedback' && payload.command !== 'finish_activate_rune') {
                            this[feedback] = error ? '回执超时，请核对机关状态' : reply?.error || '机关状态未更新';
                            return;
                        }
                        this[feedback] = error ? '回执超时，请先查看客户端是否收到事件' : reply?.error || '事件提交失败';
                        return;
                    }
                    this[feedback] = typeof success === 'function' ? success(reply) : success;
                });
        },
        sendEvent(eventId = null, param = null) {
            const resolvedEventId = eventId === null ? this.eventCommand.event_id : eventId;
            if ([1, 2, 3, 4, 5, 6, 7, 8, 12, 13, 14, 15, 16].includes(Number(resolvedEventId))) return;
            const resolvedParam = param === null ? this.eventCommand.param : param;
            this.eventCommand.event_id = Number(resolvedEventId);
            this.eventCommand.param = String(resolvedParam ?? '');
            this.sendCommand('send_event', {
                event_id: this.eventCommand.event_id,
                param: this.eventCommand.param
            });
        },
        sendBuff(overrides = {}) {
            const payload = Object.assign({}, this.buffCommand, overrides);
            payload.robot_id = Math.max(0, Number(payload.robot_id ?? 1));
            payload.buff_type = Math.max(0, Number(payload.buff_type ?? 0));
            payload.buff_level = Number(payload.buff_level ?? 1);
            payload.buff_max_time = Math.max(0, Number(payload.buff_max_time ?? 0));
            payload.buff_left_time = Math.max(0, Number(payload.buff_left_time ?? 0));
            this.buffCommand = Object.assign({}, payload);
            this.sendCommand('send_buff', payload);
        },
        sendBuffPreset(buffType) {
            this.sendBuff({
                buff_type: Number(buffType),
                buff_level: 1,
                buff_max_time: 30,
                buff_left_time: 30
            });
        },
        setVideo() {
            if (this.selectedVideo) {
                this.sendCommand('set_video', { filename: this.selectedVideo });
            }
        },
        setCustomVideo() {
            if (this.customVideoUrl) {
                this.sendCommand('set_custom_url', { url: this.customVideoUrl });
            }
        },
        // === 推流控制方法 ===
        startStreaming() {
            this.sendCommand('video_control', { action: 'start' });
        },
        stopStreaming() {
            this.sendCommand('video_control', { action: 'stop' });
        },
        pauseStreaming() {
            this.sendCommand('video_control', { action: 'pause' });
        },
        resumeStreaming() {
            this.sendCommand('video_control', { action: 'resume' });
        },
        // === 工业相机推流控制方法 (H.264 over MQTT) ===
        setIndustrialVideo() {
            if (this.selectedIndustrialVideo) {
                this.sendCommand('set_industrial_video', { filename: this.selectedIndustrialVideo });
            }
        },
        startIndustrialCamera() {
            this.sendCommand('industrial_camera_control', { action: 'start' });
        },
        stopIndustrialCamera() {
            this.sendCommand('industrial_camera_control', { action: 'stop' });
        },
        pauseIndustrialCamera() {
            this.sendCommand('industrial_camera_control', { action: 'pause' });
        },
        resumeIndustrialCamera() {
            this.sendCommand('industrial_camera_control', { action: 'resume' });
        },
        async uploadVideo() {
            const file = this.$refs.fileInput.files[0];
            if (!file) return;

            const formData = new FormData();
            formData.append('file', file);

            try {
                const response = await fetch('/upload', {
                    method: 'POST',
                    body: formData
                });
                const result = await response.json();
                if (result.error) {
                    alert('Upload failed: ' + result.error);
                } else {
                    alert('Upload successful!');
                    this.$refs.fileInput.value = ''; // 清空文件选择
                }
            } catch (error) {
                console.error('Error:', error);
                alert('Upload error');
            }
        },
        toProtocolRobotId(index) {
            const idx = Number(index);
            return Number(this.robotIds[idx] ?? 0);
        },
        applyPenalty(index, damage) {
            this.sendCommand('penalty', { robot_id: index, damage: damage });
        },
        adjustRobotHp(index, delta) {
            this.sendCommand('adjust_robot_hp', { robot_id: index, delta: delta });
        },
        issueWarning(index, level) {
            const robotId = this.toProtocolRobotId(index);
            if (!robotId) {
                return;
            }
            this.sendCommand('referee_warning', { robot_id: robotId, level: level });
        },
        issueDoubleYellow() {
            this.sendCommand('referee_warning', { level: 2, robot_id: 0 });
        },
        triggerOverheat(index) {
            this.sendCommand('set_robot_detail', {
                robot_id: index,
                level: Number(this.globalUnitStatus.robot_level[index] ?? 1),
                heat: 300,
                power: Number(this.globalUnitStatus.robot_power[index] ?? 0),
                bullets: Number(this.globalUnitStatus.robot_bullets[index] ?? 0)
            });
        },
        validFireRate(text) {
            // Check the original significand too, since Number('1e-999') is already zero.
            const decimal = /^([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.exec(text);
            if (!decimal) return false;
            const rate = Math.fround(Number(text));
            return Number.isFinite(rate) && (rate !== 0 || !/[1-9]/.test(decimal[1]));
        },
        triggerOverfire(index) {
            this.editTeamFireRate(index, '40');
            this.saveTeamFireRate(index);
        },
        editTeamFireRate(index, text) {
            this.$set(this.teamFireRateEdits, index, { text, pending: false, error: '' });
        },
        saveTeamFireRate(index) {
            const draft = this.teamFireRateEdits[index];
            if (!draft || draft.pending || !this.dynamicContextReady || !socket.connected) return;
            if (!this.validFireRate(draft.text)) {
                draft.error = draft.text === '' ? '请填写射速。要省略该项，请在动态状态中留空。'
                    : '射速必须是 float32 范围内的非负数';
                return;
            }
            draft.pending = true;
            draft.error = '';
            // A detail row also contains older readings for level, heat and power.
            // Submit only this cell and discard its reply after editing or switching seats.
            socket.volatile.timeout(5000).emit('referee_command', {
                command: 'set_basic_robot_values', robot_index: index, fire_rate: draft.text,
                expected_round: this.gameStatus.current_round, expected_generation: this.robotDynamicGeneration
            }, (error, reply) => {
                if (this.teamFireRateEdits[index] !== draft) return;
                draft.pending = false;
                if (error || !reply?.ok) {
                    draft.error = error ? '保存超时，请核对射速后重试' : reply?.error || '射速未保存';
                    return;
                }
                this.$delete(this.teamFireRateEdits, index);
            });
        },
        triggerOverpower(index) {
            this.sendCommand('set_robot_detail', {
                robot_id: index,
                level: Number(this.globalUnitStatus.robot_level[index] ?? 1),
                heat: Number(this.globalUnitStatus.robot_heat[index] ?? 0),
                power: 150,
                bullets: Number(this.globalUnitStatus.robot_bullets[index] ?? 0)
            });
        },
        usePathPlanSender(robotId) {
            this.markRobotPathPlanDirty();
            this.robotPathPlanForm.sender_id = this.clampPathPlanSenderId(robotId);
        },
        initPathPlanCanvas() {
            this.pathPlanCanvas = document.getElementById('pathPlanCanvas');
            if (!this.pathPlanCanvas) {
                return;
            }
            this.pathPlanCtx = this.pathPlanCanvas.getContext('2d');
            this.drawRobotPathPlanCanvas();
        },
        getPathPlanMousePos(evt) {
            const rect = this.pathPlanCanvas.getBoundingClientRect();
            const scaleX = this.pathPlanCanvas.width / rect.width;
            const scaleY = this.pathPlanCanvas.height / rect.height;
            return {
                x: (evt.clientX - rect.left) * scaleX,
                y: (evt.clientY - rect.top) * scaleY
            };
        },
        startPathPlanDrag(evt) {
            if (!this.pathPlanCanvas) {
                return;
            }
            const mouse = this.getPathPlanMousePos(evt);
            let hitIndex = -1;
            let bestDistance = Number.POSITIVE_INFINITY;
            this.robotPathPlanPoints.forEach((point, index) => {
                const dx = mouse.x - point.x;
                const dy = mouse.y - point.y;
                const distance = Math.sqrt(dx * dx + dy * dy);
                if (distance < 14 && distance < bestDistance) {
                    bestDistance = distance;
                    hitIndex = index;
                }
            });
            this.draggingPathPlanPoint = hitIndex;
            if (hitIndex !== -1) {
                this.markRobotPathPlanDirty();
                this.isEditingRobotPathPlanForm = true;
            }
        },
        onPathPlanDrag(evt) {
            if (this.draggingPathPlanPoint === -1 || !this.pathPlanCanvas) {
                return;
            }
            const mouse = this.getPathPlanMousePos(evt);
            const nextPoint = {
                x: this.normalizeCanvasCoordinate(mouse.x, this.pathPlanWidth),
                y: this.normalizeCanvasCoordinate(mouse.y, this.pathPlanHeight)
            };
            this.$set(this.robotPathPlanPoints, this.draggingPathPlanPoint, nextPoint);
            this.syncRobotPathPlanFormFromPoints();
            this.drawRobotPathPlanCanvas();
        },
        stopPathPlanDrag() {
            if (this.draggingPathPlanPoint !== -1) {
                this.syncRobotPathPlanFormFromPoints();
                this.drawRobotPathPlanCanvas();
            }
            this.draggingPathPlanPoint = -1;
            this.isEditingRobotPathPlanForm = false;
        },
        drawRobotPathPlanCanvas() {
            if (!this.pathPlanCtx || !this.pathPlanCanvas) {
                return;
            }

            const ctx = this.pathPlanCtx;
            const w = this.pathPlanCanvas.width;
            const h = this.pathPlanCanvas.height;
            const points = this.robotPathPlanPoints;
            const drawRoundedRect = (left, top, width, height, radius) => {
                const corner = Math.min(radius, width / 2, height / 2);
                ctx.beginPath();
                ctx.moveTo(left + corner, top);
                ctx.lineTo(left + width - corner, top);
                ctx.quadraticCurveTo(left + width, top, left + width, top + corner);
                ctx.lineTo(left + width, top + height - corner);
                ctx.quadraticCurveTo(left + width, top + height, left + width - corner, top + height);
                ctx.lineTo(left + corner, top + height);
                ctx.quadraticCurveTo(left, top + height, left, top + height - corner);
                ctx.lineTo(left, top + corner);
                ctx.quadraticCurveTo(left, top, left + corner, top);
                ctx.closePath();
            };

            ctx.clearRect(0, 0, w, h);
            ctx.save();
            ctx.fillStyle = 'rgba(5, 10, 18, 0.18)';
            ctx.fillRect(0, 0, w, h);
            ctx.strokeStyle = 'rgba(162, 184, 223, 0.12)';
            ctx.lineWidth = 1;
            for (let x = this.pathPlanPadding; x <= w - this.pathPlanPadding; x += 32) {
                ctx.beginPath();
                ctx.moveTo(x, this.pathPlanPadding);
                ctx.lineTo(x, h - this.pathPlanPadding);
                ctx.stroke();
            }
            for (let y = this.pathPlanPadding; y <= h - this.pathPlanPadding; y += 32) {
                ctx.beginPath();
                ctx.moveTo(this.pathPlanPadding, y);
                ctx.lineTo(w - this.pathPlanPadding, y);
                ctx.stroke();
            }

            ctx.strokeStyle = '#67b3ff';
            ctx.lineWidth = 3;
            ctx.beginPath();
            points.forEach((point, index) => {
                if (index === 0) {
                    ctx.moveTo(point.x, point.y);
                } else {
                    ctx.lineTo(point.x, point.y);
                }
            });
            ctx.stroke();

            points.forEach((point, index) => {
                const isStart = index === 0;
                const isActive = index === this.draggingPathPlanPoint;
                ctx.save();
                ctx.fillStyle = isStart ? '#ffb347' : '#2f7bff';
                ctx.strokeStyle = isActive ? '#ffe082' : '#ffffff';
                ctx.lineWidth = isActive ? 3 : 2;
                ctx.beginPath();
                ctx.arc(point.x, point.y, isStart ? 7 : 6, 0, Math.PI * 2);
                ctx.fill();
                ctx.stroke();

                const label = isStart ? '起点' : `P${index}`;
                const pillWidth = isStart ? 34 : 24;
                const pillX = point.x - pillWidth / 2;
                const pillY = point.y - 24;
                ctx.fillStyle = 'rgba(8, 13, 24, 0.92)';
                ctx.strokeStyle = isStart ? 'rgba(255, 179, 71, 0.9)' : 'rgba(103, 179, 255, 0.9)';
                ctx.lineWidth = 1;
                drawRoundedRect(pillX, pillY, pillWidth, 16, 8);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = '#ffffff';
                ctx.font = 'bold 10px "Segoe UI"';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(label, point.x, pillY + 8);
                ctx.restore();
            });
            ctx.restore();
        },
        setDetail(index, options = {}) {
            this.sendCommand('set_robot_detail', {
                robot_id: index,
                level: this.globalUnitStatus.robot_level[index],
                heat: this.globalUnitStatus.robot_heat[index],
                hold_heat: Boolean(options.holdHeat),
                power: this.globalUnitStatus.robot_power[index],
                bullets: this.globalUnitStatus.robot_bullets[index]
            });
        },
        syncRobotPose(index) {
            const pose = this.positions[index];
            if (!pose) return;

            this.sendCommand('set_position', {
                robot_id: index,
                x: Number(pose.x),
                y: Number(pose.y),
                angle: Number(pose.angle || 0)
            });
        },
        getMinimapRobotVisual(index) {
            const robotId = Number(this.robotIds[index] ?? 0);
            const isBlue = robotId >= 100;
            const isActive = index === this.draggingRobot;
            const roleMap = {
                1: { icon: 'R', label: '重装' },
                3: { icon: 'I', label: 'Infantry' },
                6: { icon: 'A', label: '空中' },
                7: { icon: 'T', label: 'Sentry' }
            };
            const role = roleMap[robotId % 100] || { icon: 'R', label: 'Robot' };
            return {
                fill: isBlue ? '#2f7bff' : '#ff4d4d',
                ring: isBlue ? 'rgba(115, 172, 255, 0.9)' : 'rgba(255, 166, 166, 0.9)',
                shadow: isBlue ? 'rgba(46, 123, 255, 0.38)' : 'rgba(255, 77, 77, 0.38)',
                labelBg: isBlue ? 'rgba(18, 49, 110, 0.92)' : 'rgba(96, 18, 18, 0.92)',
                activeStroke: isActive ? '#ffe082' : 'rgba(255,255,255,0.75)',
                icon: role.icon,
                label: role.label
            };
        },
        drawMinimapRobot(x, y, angle, visual, robotId) {
            const ctx = this.ctx;
            if (!ctx) return;

            const scale = Math.max(0.75, Math.min(this.canvas.width / 800, this.canvas.height / 450));
            const radius = 11 * scale;
            const drawRoundedRect = (left, top, width, height, cornerRadius) => {
                const r = Math.min(cornerRadius, width / 2, height / 2);
                ctx.beginPath();
                ctx.moveTo(left + r, top);
                ctx.lineTo(left + width - r, top);
                ctx.quadraticCurveTo(left + width, top, left + width, top + r);
                ctx.lineTo(left + width, top + height - r);
                ctx.quadraticCurveTo(left + width, top + height, left + width - r, top + height);
                ctx.lineTo(left + r, top + height);
                ctx.quadraticCurveTo(left, top + height, left, top + height - r);
                ctx.lineTo(left, top + r);
                ctx.quadraticCurveTo(left, top, left + r, top);
                ctx.closePath();
            };
            ctx.save();
            ctx.shadowColor = visual.shadow;
            ctx.shadowBlur = 14 * scale;
            ctx.fillStyle = visual.fill;
            ctx.beginPath();
            ctx.arc(x, y, radius, 0, Math.PI * 2);
            ctx.fill();

            ctx.shadowBlur = 0;
            ctx.lineWidth = 2.5 * scale;
            ctx.strokeStyle = visual.ring;
            ctx.beginPath();
            ctx.arc(x, y, radius + 3 * scale, 0, Math.PI * 2);
            ctx.stroke();

            const radians = (Number(angle || 0) - 90) * Math.PI / 180;
            const noseX = x + Math.cos(radians) * 18 * scale;
            const noseY = y + Math.sin(radians) * 18 * scale;
            ctx.strokeStyle = visual.activeStroke;
            ctx.lineWidth = 3 * scale;
            ctx.beginPath();
            ctx.moveTo(x, y);
            ctx.lineTo(noseX, noseY);
            ctx.stroke();

            ctx.fillStyle = '#ffffff';
            ctx.font = `bold ${10 * scale}px "Segoe UI"`;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(visual.icon, x, y + 0.5);

            const idText = String(robotId || 0);
            const pillWidth = Math.max(26, idText.length * 8 + 10) * scale;
            const pillX = x - pillWidth / 2;
            const pillY = y - 29 * scale;
            ctx.fillStyle = visual.labelBg;
            drawRoundedRect(pillX, pillY, pillWidth, 16 * scale, 8 * scale);
            ctx.fill();
            ctx.strokeStyle = visual.activeStroke;
            ctx.lineWidth = 1 * scale;
            ctx.stroke();

            ctx.fillStyle = '#ffffff';
            ctx.font = `bold ${11 * scale}px "Segoe UI"`;
            ctx.fillText(idText, x, pillY + 8 * scale);
            ctx.restore();
        },

        // 小地图逻辑
        initCanvas() {
            this.canvas = document.getElementById('minimapCanvas');
            if (!this.canvas) {
                return;
            }
            this.ctx = this.canvas.getContext('2d');
            this.resizeMinimapCanvas();
        },
        resizeMinimapCanvas() {
            if (!this.canvas || !this.ctx) {
                return;
            }

            const rect = this.canvas.getBoundingClientRect();
            if (rect.width <= 0 || rect.height <= 0) {
                return;
            }
            const pixelRatio = Math.max(1, Math.min(2, Number(window.devicePixelRatio) || 1));
            const targetWidth = Math.max(800, Math.round(rect.width * pixelRatio));
            const targetHeight = Math.max(450, Math.round(rect.height * pixelRatio));
            if (this.canvas.width !== targetWidth || this.canvas.height !== targetHeight) {
                this.canvas.width = targetWidth;
                this.canvas.height = targetHeight;
            }
            this.drawMinimap();
        },
        drawMinimap() {
            if (!this.ctx) return;
            const w = this.canvas.width;
            const h = this.canvas.height;
            const ctx = this.ctx;

            // 背景图由 CSS canvas background-image 提供，这里只清空前景绘制层
            ctx.clearRect(0, 0, w, h);

            ctx.save();
            ctx.fillStyle = 'rgba(5, 10, 18, 0.18)';
            ctx.fillRect(0, 0, w, h);
            ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
            const drawingScale = Math.max(0.75, Math.min(w / 800, h / 450));
            ctx.lineWidth = drawingScale;
            for (let i = 0; i <= 7; i++) {
                const gridX = (i / 7) * w;
                ctx.beginPath();
                ctx.moveTo(gridX, 0);
                ctx.lineTo(gridX, h);
                ctx.stroke();
            }
            for (let i = 0; i <= 5; i++) {
                const gridY = (i / 5) * h;
                ctx.beginPath();
                ctx.moveTo(0, gridY);
                ctx.lineTo(w, gridY);
                ctx.stroke();
            }
            ctx.restore();

            this.positions.forEach((pos, index) => {
                const x = (pos.x / this.mapWidth) * w;
                // 地图数据以左下角为原点，渲染到 canvas 时需要翻转 Y。
                const y = (1 - pos.y / this.mapHeight) * h;
                const robotId = Number(this.robotIds[index] ?? index + 1);
                const visual = this.getMinimapRobotVisual(index);
                this.drawMinimapRobot(x, y, Number(pos.angle || 0), visual, robotId);
            });
        },
        getMousePos(evt) {
            const rect = this.canvas.getBoundingClientRect();
            return mapGeometry.clientPointToCanvas(
                evt.clientX,
                evt.clientY,
                rect,
                this.canvas.width,
                this.canvas.height
            );
        },
        startDrag(evt) {
            const pos = this.getMousePos(evt);
            const w = this.canvas.width;
            const h = this.canvas.height;
            const drawingScale = Math.max(0.75, Math.min(w / 800, h / 450));

            // 查找点击位置命中的机器人
            this.draggingRobot = -1;
            this.positions.forEach((p, index) => {
                let px = (p.x / this.mapWidth) * w;
                let py = (1 - p.y / this.mapHeight) * h;
                let dist = Math.sqrt((pos.x - px) ** 2 + (pos.y - py) ** 2);
                if (dist < 18 * drawingScale) {
                    this.draggingRobot = index;
                }
            });
            if (this.draggingRobot !== -1 && this.simulationState === 'running') {
                this.simulationManualOverride = true;
            }
        },
        onDrag(evt) {
            if (this.draggingRobot !== -1) {
                const pos = this.getMousePos(evt);
                const w = this.canvas.width;
                const h = this.canvas.height;

                let mapX = (pos.x / w) * this.mapWidth;
                let mapY = (1 - pos.y / h) * this.mapHeight;

                // 限制到地图有效范围
                mapX = Math.max(0, Math.min(this.mapWidth, mapX));
                mapY = Math.max(0, Math.min(this.mapHeight, mapY));

                // 先更新本地位置，保证拖拽流畅
                this.positions[this.draggingRobot].x = mapX;
                this.positions[this.draggingRobot].y = mapY;
                this.drawMinimap();

                // 同步到服务端
                this.sendCommand('set_position', {
                    robot_id: this.draggingRobot,
                    x: mapX,
                    y: mapY,
                    angle: Number(this.positions[this.draggingRobot].angle || 0)
                });
            }
        },
        stopDrag() {
            this.draggingRobot = -1;
        },
        getStageName(stage) {
            const stages = {
                0: '未开始比赛',
                1: '准备阶段',
                2: '十五秒裁判系统自检阶段',
                3: '五秒倒计时',
                4: '比赛中',
                5: '比赛结算中'
            };
            return stages[stage] || '未知阶段';
        },
        formatTime(isoStr) {
            const date = new Date(isoStr);
            return date.toLocaleTimeString();
        }
    },
    watch: {
        // 监听baseTeam变化，同步更新baseShieldForm
        baseTeam(newTeam) {
            this.baseArmorFeedback = '';
            if (!this.isEditingBaseShieldForm) {
                this.baseShieldForm.shield = this.getBaseShield(newTeam);
            }
        },
        // 监听globalUnitStatus变化，同步更新baseShieldForm（编辑时除外）
        'globalUnitStatus': {
            handler() {
                if (!this.isEditingBaseShieldForm) {
                    this.baseShieldForm.shield = this.getBaseShield(this.baseTeam);
                }
            },
            deep: true
        },
        'robotPathPlanForm.intention': function() {
            this.markRobotPathPlanDirty();
        },
        'robotPathPlanForm.sender_id': function() {
            this.markRobotPathPlanDirty();
        },
        robotStaticStatusForm: {
            handler() {
                if (!this.isSyncingRobotStaticStatusForm) {
                    this.robotStaticStatusDirty = true;
                }
            },
            deep: true
        },
        robotModuleStatusForm: {
            handler() {
                if (!this.isSyncingRobotModuleStatusForm) {
                    this.robotModuleStatusDirty = true;
                }
            },
            deep: true
        }
    },
    computed: {
        seatEditors() {
            return [this.performanceEditor, this.sentryEditor, this.dartEditor, this.techCoreEditor];
        },
        sentryCtrlCodeValid() {
            return /^[0-9]+$/.test(this.sentryCtrlCode) && Number(this.sentryCtrlCode) <= 4294967295;
        },
        canSubmitSentryResult() {
            return this.connected && this.sentryCtrlReady && !this.sentryCtrlWait && !this.sentryCtrlBusy &&
                this.statusRobotId === this.currentRobotId && this.sentryCtrlGeneration != null &&
                Number.isInteger(this.sentryCtrlMqttGeneration) && this.sentryCtrlCodeValid &&
                this.sentryCommandOptions.some(option => option.value === this.sentryCtrlCommand);
        },
        sentryCtrlHint() {
            if (!this.connected || !this.sentryCtrlReady) return '未连接到控制台或 MQTT，不能提交演示结果。';
            if (this.sentryCtrlBusy) return '正在提交演示结果…';
            if (this.sentryCtrlWait) return this.sentryCtrlWait;
            if (this.sentryCtrlCode && !this.sentryCtrlCodeValid) return '请输入 0 到 4294967295 的十进制整数。';
            return this.sentryCtrlFeedback || '0 表示成功，其他值表示失败。仅供本地演示。';
        },
        dynamicContextReady() {
            return this.connected && this.robotDynamicGeneration != null && this.statusRobotId === this.currentRobotId;
        },
        canSendRobotDynamicStatus() {
            return this.dynamicContextReady && !this.robotDynamicBusy && Object.keys(this.robotDynamicEdits).length > 0;
        },
        staticFormReady() {
            return this.connected && !this.robotStaticBusy && this.injuryFormGeneration != null
                && this.robotStaticStatus.robot_id === this.currentRobotId;
        },
        controlEventParameters() {
            switch (this.controlEventId) {
                case 2:
                    return { label: '被摧毁的前哨站', options: { 11: '红方前哨站', 111: '蓝方前哨站' } };
                case 4:
                    return { label: '机关大小', options: { 1: '小能量机关', 2: '大能量机关' } };
                case 7:
                    return { label: '变更后的控制状态', options: { 1: '红方完全控制', 2: '蓝方临时控制' } };
                case 8:
                    return { label: '变更后的控制状态', options: { 1: '蓝方完全控制', 2: '红方临时控制' } };
                case 14:
                case 16:
                    return { label: '无需参数', options: { '': '无需参数' } };
                case 15:
                    return { label: '装配结果', options: {
                        0: '成功', 1: '拔出', 2: '超时', 3: '离开装配区过久', 4: '重装战亡',
                        5: '四级难度未满足完成协作时限', 6: '主动退出',
                        7: '完成装配但结算时未检测到有能量单元', 8: '缓冲期到期，装配流程强制结束'
                    } };
                default:
                    return { label: '变更后的控制状态', options: {
                        1: '红方临时控制', 2: '红方完全控制', 3: '蓝方临时控制', 4: '蓝方完全控制'
                    } };
            }
        },
        simulationState() {
            return this.normalizeSimulationState(this.simulationStatus.state, this.simulationStatus);
        },
        simulationIsActive() {
            return ['starting', 'running', 'pausing', 'paused', 'resuming', 'stopping'].includes(this.simulationState);
        },
        simulationCanStop() {
            // 比赛演示完成后仍允许显式停止或重置，使操作者无需先启动下一局
            // 就能恢复初始位置和血量。
            return !['idle', 'stopping'].includes(this.simulationState);
        },
        simulationStateLabel() {
            if (!this.connected) {
                return '服务未连接';
            }
            const labels = {
                idle: '等待开始',
                starting: '正在启动',
                running: '赛事演示进行中',
                pausing: '正在暂停',
                paused: this.simulationManualOverride ? '手动接管 · 已暂停' : '赛事演示已暂停',
                resuming: '正在继续',
                stopping: '正在停止并复位',
                completed: '赛事演示已完成'
            };
            return labels[this.simulationState] || '赛事引擎状态更新中';
        },
        simulationDuration() {
            const value = Number(this.simulationStatus.duration);
            if (Number.isFinite(value) && value > 0) {
                return value;
            }
            return this.simulationConfig.mode === 'full' ? 420 : 90;
        },
        simulationRemaining() {
            const value = Number(this.simulationStatus.remaining);
            return Number.isFinite(value)
                ? Math.max(0, Math.min(this.simulationDuration, value))
                : Math.max(0, this.simulationDuration - Number(this.simulationStatus.elapsed || 0));
        },
        simulationProgressPercent() {
            const elapsed = Math.max(
                Number(this.simulationStatus.elapsed) || 0,
                this.simulationDuration - this.simulationRemaining
            );
            return Math.max(0, Math.min(100, elapsed / this.simulationDuration * 100));
        },
        simulationRecentEvents() {
            return Array.isArray(this.simulationStatus.recentEvents)
                ? this.simulationStatus.recentEvents
                : [];
        },
        redTeamHpSummary() {
            return this.buildTeamHpSummary('red');
        },
        blueTeamHpSummary() {
            return this.buildTeamHpSummary('blue');
        },
        filteredLogs() {
            return this.logs.filter(log => {
                if (log.type === 'info' && !this.logFilters.info) return false;
                if (log.type === 'command' && !this.logFilters.command) return false;
                if (log.type === 'error' && !this.logFilters.error) return false;
                if (log.type === 'video' && !this.logFilters.video) return false;
                return true;
            });
        }
    }
};

if (socket) {
    new window.Vue(consoleOptions);
}
