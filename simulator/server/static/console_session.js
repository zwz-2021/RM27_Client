// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
// 每个控制台实例只登记自己的回调，销毁页面时不影响其他监听者。
window.consoleSession = function (socket) {
    const listeners = new Map();

    function resetSamples(vm) {
        vm.resetPathSample();
        vm.resetMapClick();
        vm.resetRadar();
        vm.resetBuffForm();
        vm.resetCustomByteBlock();
    }

    function resetSeatEditors(vm) {
        vm.seatEditors.forEach(editor => editor.reset());
        vm.sentryStatusDirty = false;
        vm.resetSentryResult();
    }

    function clearRobot(vm) {
        vm.robotStaticStatus = {};
        vm.robotDynamicStatus = {};
        vm.robotDynamicGeneration = null;
        vm.resetDynamicEdits('与模拟器断开，动态状态暂不可保存');
        vm.resetPositionEdits();
        vm.robotStaticStatusGeneration = null;
        vm.resetRobotStaticStatusEdits('与模拟器断开，静态状态暂不可保存');
        vm.robotModuleFeedback = '与模拟器断开，模块修改暂不可保存';
        vm.robotInjuryDirty = false;
        vm.injuryFormGeneration = null;
        vm.robotInjuryFeedback = '与模拟器断开，伤害统计暂不可保存';
        vm.resetRespawnForm('与模拟器断开，复活状态暂不可保存');
        vm.resetMechanismForm(null, '与模拟器断开，机制计时暂不可保存');
    }

    function clearStructuresAndEvents(vm) {
        Object.assign(vm.globalUnitStatus, {
            outpost_max_health: null,
            red_outpost_health: null,
            blue_outpost_health: null,
            red_outpost_control: null,
            blue_outpost_control: null,
            red_base_control: null,
            blue_base_control: null,
            red_base_status: null,
            blue_base_status: null,
            base_max_health: null,
            red_base_health: null,
            blue_base_health: null
        });
        vm.controlEventBusy = false;
        vm.outpostHealthGeneration = null;
        vm.outpostHealthFeedback = '与模拟器断开，暂不能修改前哨站血量';
        vm.outpostControlFeedback = '与模拟器断开，暂不能设置前哨阵地';
        vm.outpostStatusFeedback = '与模拟器断开，暂不能设置前哨站状态';
        vm.baseControlFeedback = '与模拟器断开，暂不能设置基地阵地';
        vm.baseArmorFeedback = '与模拟器断开，暂不能设置基地护甲状态';
        vm.baseAttackFeedback = '与模拟器断开，暂不能提交基地操作';
        vm.baseAttackEventGeneration = null;
        vm.dartGateOpenedFeedback = '与模拟器断开，暂不能提交飞镖闸门开启通知';
        vm.dartGateEventGeneration = null;
        vm.dartHitFeedback = '与模拟器断开，暂不能提交飞镖命中通知';
        vm.dartHitEventGeneration = null;
    }

    function onConnect(vm) {
        resetSamples(vm);
        vm.connected = true;
        vm.resetGameStatusEdits();
        vm.resetLogisticsDrafts();
        vm.controlEventFeedback = '';
        vm.outpostControlFeedback = '';
        vm.outpostStatusFeedback = '';
        vm.baseControlFeedback = '';
        vm.baseArmorFeedback = '';
        vm.baseAttackFeedback = '';
        vm.dartGateOpenedFeedback = '';
        vm.dartHitFeedback = '';
        vm.runeFinishFeedback = '';
        vm.simulationUiMessage = '';
        vm.initCanvas();
        vm.initPathPlanCanvas();
    }

    function onDisconnect(vm) {
        resetSeatEditors(vm);
        vm.syncRuneScenario(null);
        resetSamples(vm);
        vm.connected = false;
        vm.gameStatusReady = false;
        vm.resetGameStatusEdits();
        vm.settlementGeneration = null;
        vm.resetLogisticsDrafts('与模拟器断开，暂不能同步经济');
        clearRobot(vm);
        clearStructuresAndEvents(vm);
        vm.controlEventFeedback = '与模拟器断开，暂不能触发事件';
        vm.isEditingRuneMetrics = false;
        vm.runeFinishFeedback = vm.controlEventFeedback;
        vm.simulationUiMessage = '与仿真服务的连接已断开，赛事控制暂不可用';
    }

    return {
        methods: {
            onCurrentRobotChanged() {
                if (!this.connected || !socket.connected || this.simulationIsActive) {
                    return;
                }
                resetSeatEditors(this);
                resetSamples(this);
                this.resetPositionEdits();
                this.resetRobotStaticStatusEdits();
                this.resetDynamicEdits();
                // 只记住本机选择；实际席位由下一次服务端快照确认。
                localStorage.setItem('currentRobotId', String(this.currentRobotId));
                this.sendCommand('set_current_robot', { robot_id: this.currentRobotId });
            }
        },
        mounted() {
            // 缓存只作开屏选择，连接建立后等待服务器确认，不能覆盖其他页面的席位。
            const savedRobotId = localStorage.getItem('currentRobotId');
            const savedSeat = this.robotIds.find(id => String(id) === savedRobotId);
            if (savedSeat !== undefined) {
                this.currentRobotId = savedSeat;
            }
            this.syncRobotPathPlanEditorFromInfo(this.robotPathPreview);
            this.mapBackground = new Image();
            this.mapBackground.onload = () => {
                this.drawMinimap();
                this.drawRobotPathPlanCanvas();
            };
            this.mapBackground.src = '/minimap_bg.png';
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

            listeners.set('connect', () => onConnect(this));
            listeners.set('disconnect', () => onDisconnect(this));
            listeners.set('update', data => this.applyConsoleSnapshot(data));
            listeners.set('simulation_status', data => this.applySimulationPayload(data, false));
            listeners.set('simulation_frame', data => this.applySimulationPayload(data, true));
            listeners.forEach((handler, event) => socket.on(event, handler));
        },
        beforeDestroy() {
            if (this.mapBackground) {
                this.mapBackground.onload = null;
            }
            listeners.forEach((handler, event) => socket.off(event, handler));
            listeners.clear();
            if (this.windowResizeHandler) {
                window.removeEventListener('resize', this.windowResizeHandler);
            }
            if (this.fullscreenChangeHandler) {
                document.removeEventListener('fullscreenchange', this.fullscreenChangeHandler);
                document.removeEventListener('webkitfullscreenchange', this.fullscreenChangeHandler);
            }
        }
    };
};
