// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
// 一条 update 是完整控制台快照。先认领席位和局次，再同步读数，避免旧草稿回填到新席位。
window.consoleSnapshot = function () {
    function syncSeat(vm, data) {
        if (data.currentRobotId == null) {
            return;
        }
        const incomingRobotId = Number(data.currentRobotId);
        if (incomingRobotId !== vm.statusRobotId) {
            vm.robotStaticStatusDirty = false;
            vm.robotModuleStatusDirty = false;
            vm.robotModuleFeedback = '';
            vm.outpostStatusFeedback = '';
            vm.baseArmorFeedback = '';
            vm.statusRobotId = incomingRobotId;
        }
        vm.currentRobotId = incomingRobotId;
    }

    function syncMatch(vm, data) {
        const nextGameStatus = { ...vm.gameStatus, ...data.gameStatus };
        if (nextGameStatus.current_round !== vm.gameStatus.current_round) {
            vm.baseGameEdits = {};
            vm.controlEventFeedback = '';
            vm.outpostHealthFeedback = '';
            vm.outpostStatusFeedback = '';
            vm.baseArmorFeedback = '';
            vm.runeFinishFeedback = '';
            vm.isEditingRuneMetrics = false;
        }
        vm.gameStatus = nextGameStatus;
        if (data.gameStatus) {
            vm.gameStatusReady = true;
            vm.syncGameStatusEdits();
        }
        if (!vm.isEditingMatchForm) {
            vm.matchForm.current_round = Number(vm.gameStatus.current_round ?? vm.matchForm.current_round);
            vm.matchForm.total_rounds = Number(vm.gameStatus.total_rounds ?? vm.matchForm.total_rounds);
        }
    }

    function syncLogistics(vm, data) {
        if (!vm.isEditingGlobalLogisticsStatus) {
            // 后勤同步优先，旧服务只把当前金币放在比赛状态中。
            vm.globalLogisticsStatus = {
                ...vm.globalLogisticsStatus,
                red_economy: vm.gameStatus.red_economy,
                blue_economy: vm.gameStatus.blue_economy,
                ...data.globalLogisticsStatus
            };
        }
    }

    function syncUnits(vm, data) {
        const previousOutpostStatus = vm.getOutpostStatus(vm.outpostTeam);
        vm.globalUnitStatus = vm.mergeGlobalUnitStatusPreservingEdits(data.globalUnitStatus || {});
        const currentStatus = vm.getOutpostStatus(vm.outpostTeam);
        if (!vm.isEditingOutpostStatusForm && currentStatus !== previousOutpostStatus) {
            vm.outpostStatusForm.status = currentStatus;
        }
        vm.refereeInfo = data.refereeInfo || vm.refereeInfo;
        vm.refereeInfoByTeam = data.refereeInfoByTeam || vm.refereeInfoByTeam;
        vm.syncRuneScenario(data);
        vm.airSupport = Object.assign({}, vm.airSupport, data.airSupport || {});
        if (!vm.isEditingRuneMetrics || vm.getRuneInfo(vm.runeTeam).rune_status !== 2) {
            vm.syncRuneMetricsDraft();
        }
        if (!vm.isEditingControlValues) {
            vm.controlValues.red_score = vm.gameStatus.red_score ?? vm.controlValues.red_score;
            vm.controlValues.blue_score = vm.gameStatus.blue_score ?? vm.controlValues.blue_score;
            vm.controlValues.red_economy = vm.globalLogisticsStatus.red_economy ?? vm.controlValues.red_economy;
            vm.controlValues.blue_economy = vm.globalLogisticsStatus.blue_economy ?? vm.controlValues.blue_economy;
        }
    }

    function syncLegacyPanels(vm, data) {
        const nextTechCoreMotionState = { ...vm.techCoreMotionState, ...data.techCoreMotionState };
        if (nextTechCoreMotionState.basic_state === undefined) {
            nextTechCoreMotionState.basic_state = nextTechCoreMotionState.status ?? 1;
        }
        nextTechCoreMotionState.status = nextTechCoreMotionState.basic_state;
        vm.techCoreMotionState = nextTechCoreMotionState;
        if (!vm.techCoreMotionStateDirty) {
            vm.techCoreMotionStateDraft = Object.assign({}, nextTechCoreMotionState);
        }
        // 旧版单值部署状态只在缺失分队数据时使用。
        if (data.deployModeStatusByTeam) {
            vm.deployStatusByTeam = Object.assign({}, vm.deployStatusByTeam, data.deployModeStatusByTeam);
        } else {
            const legacy = Number(data.deployModeStatus ?? vm.deployModeStatus);
            vm.deployModeStatus = legacy;
            vm.deployStatusByTeam = { red: legacy, blue: legacy };
        }
    }

    function syncMechanism(vm, data) {
        vm.robotIds = data.robotIds || vm.robotIds;
        vm.eliminationRobotIds = data.eliminationRobotIds || vm.eliminationRobotIds;
        if (data.mechanismFormGeneration != null) {
            if (vm.mechanismGeneration !== data.mechanismFormGeneration) {
                vm.resetMechanismForm(data.mechanismFormGeneration, '');
            }
            vm.globalSpecialMechanism = data.globalSpecialMechanism;
            vm.mechanismPublishing = data.globalSpecialMechanismPublishing;
            if (!vm.mechanismDirty) {
                vm.mechanismIds = vm.globalSpecialMechanism?.mechanism_id.join(', ') || '';
                vm.mechanismTimes = vm.globalSpecialMechanism?.mechanism_time_sec.join(', ') || '';
            }
        }
    }

    function syncInjuryAndRespawn(vm, data) {
        if (data.injuryFormGeneration !== vm.injuryFormGeneration) {
            // 即使切回原席位或局次，旧表单的版本也会失效。
            vm.resetStaticDraft();
            vm.injuryFormGeneration = data.injuryFormGeneration;
            vm.robotInjuryDirty = false;
            vm.robotInjuryFeedback = '';
            vm.resetRespawnForm('');
        }
        vm.robotInjuryPublishing = data.robotInjuryPublishing;
        vm.respawnPublishing = data.robotRespawnPublishing;
        if (!vm.respawnDirty) {
            const fixture = (data.robotRespawnStatuses || {})[vm.statusRobotId] || {};
            vm.respawnForm = Object.fromEntries(vm.respawnFields.map(({ key }) =>
                [key, fixture[key] == null ? '' : String(fixture[key])]));
        }
        if (!vm.robotInjuryDirty) {
            const fixture = (data.robotInjuryStats || {})[vm.statusRobotId] || {};
            vm.robotInjuryForm = Object.fromEntries(vm.robotInjuryFields.map(field =>
                [field.key, fixture[field.key] == null ? '' : String(fixture[field.key])]));
        }
    }

    function syncRobot(vm, data) {
        vm.seatEditors.forEach(editor => editor.sync(data));
        vm.robotStaticStatus = data.robotStaticStatus || vm.robotStaticStatus;
        if (!vm.robotStaticStatusDirty) {
            vm.syncRobotStaticStatusFormFromState(vm.robotStaticStatus);
        } else if (vm.isRobotStaticStatusFormEqual(vm.robotStaticStatus)) {
            vm.robotStaticStatusDirty = false;
        }
        if (vm.robotDynamicGeneration !== data.robotDynamicStatusGeneration) {
            vm.resetDynamicEdits();
            vm.robotDynamicGeneration = data.robotDynamicStatusGeneration;
        }
        vm.robotDynamicStatus = data.robotDynamicStatus || {};
        vm.robotModuleStatus = data.robotModuleStatus || vm.robotModuleStatus;
        vm.robotModulePublishing = data.robotModulePublishing !== false;
        if (!vm.robotModuleStatusDirty) {
            vm.syncRobotModuleStatusFormFromState(vm.robotModuleStatus);
        } else if (vm.isRobotModuleStatusFormEqual(vm.robotModuleStatus)) {
            vm.robotModuleStatusDirty = false;
        }
    }

    function syncSentry(vm, data) {
        vm.sentryStatusSync = data.sentryStatusSync || vm.sentryStatusSync;
        if (!vm.sentryStatusDirty || vm.sentryCtrlGeneration !== data.sentryCtrlGeneration) {
            vm.sentryStatusDirty = false;
            vm.sentryStatusForm.posture_id = Number(vm.sentryStatusSync.posture_id ?? vm.sentryStatusForm.posture_id);
            const sentryMode = vm.sentryStatusSync.is_powered ? 2 : (vm.sentryStatusSync.is_weakened ? 1 : 0);
            vm.sentryStatusForm.is_weakened = Number(sentryMode);
            vm.sentryStatusForm.is_powered = sentryMode === 2 ? 1 : 0;
        }
        // 请求只能等待同席位、同连接的结果，过期版本不沿用。
        if (vm.sentryCtrlGeneration !== data.sentryCtrlGeneration ||
                vm.sentryCtrlMqttGeneration !== data.mqttGeneration ||
                vm.sentryCtrlReady !== data.mqttConnected) {
            vm.resetSentryResult();
            vm.sentryCtrlGeneration = data.sentryCtrlGeneration;
            vm.sentryCtrlMqttGeneration = data.mqttGeneration;
            vm.sentryCtrlReady = data.mqttConnected === true;
        }
        vm.sentryCtrlWait = typeof data.sentryCtrlWait === 'string'
            ? data.sentryCtrlWait : '等待局次和身份确认。';
        vm.lastSentryCtrlResult = data.lastSentryCtrlResult || {};
    }

    function syncPath(vm, data) {
        vm.robotPathPlanInfo = data.robotPathPlanInfo || vm.robotPathPlanInfo;
        if (vm.robotPathPlanDirty && vm.isRobotPathPlanStateEqual(vm.robotPathPlanInfo)) {
            vm.robotPathPlanDirty = false;
        }
        if (!vm.robotPathPlanDirty && !vm.isEditingRobotPathPlanForm) {
            vm.syncRobotPathPlanEditorFromInfo(vm.robotPathPlanInfo);
        }
    }

    function syncEvents(vm, data) {
        vm.dartStatus = data.dartStatus || vm.dartStatus;
        vm.dartStatusByTeam = data.dartStatusByTeam || vm.dartStatusByTeam;
        if (!vm.isEditingEventCommand && data.lastEventCommand) {
            vm.eventCommand.event_id = Number(data.lastEventCommand.event_id ?? vm.eventCommand.event_id);
            vm.eventCommand.param = String(data.lastEventCommand.param ?? vm.eventCommand.param);
        }
    }

    function syncChannels(vm, data) {
        if (!vm.isEditingCustomByteBlockForm && data.customByteBlockForm) {
            vm.customByteBlockForm = { ...vm.customByteBlockForm, ...data.customByteBlockForm };
        }
        if (!vm.isEditingBuffCommand && data.lastBuffStatus) {
            vm.buffCommand = { ...vm.buffCommand, ...data.lastBuffStatus };
        }
        vm.customByteBlockHex = data.customByteBlockHex ?? vm.customByteBlockHex;
    }

    function syncDisplay(vm, data) {
        vm.lastGameResult = data.lastGameResult || vm.lastGameResult;
        vm.positions = vm.mergePositionsPreservingEdits(data.positions);
        if (data.videos) {
            vm.videos = data.videos;
            if (!vm.selectedVideo && vm.videos.length > 0) {
                vm.selectedVideo = vm.videos[0];
            }
            if (!vm.selectedIndustrialVideo && vm.videos.length > 0) {
                vm.selectedIndustrialVideo = vm.videos[0];
            }
        }
        if (data.videoStatus) {
            vm.videoStatus = data.videoStatus;
        }
        if (data.industrialCameraStatus) {
            vm.industrialCameraStatus = data.industrialCameraStatus;
        }
        vm.drawMinimap();
        if (Array.isArray(data.logs)) {
            vm.logs = [...data.logs].reverse();
        }
        vm.$nextTick(() => {
            vm.drawMinimap();
            vm.drawRobotPathPlanCanvas();
        });
    }

    return {
        methods: {
            applyConsoleSnapshot(data) {
                syncSeat(this, data);
                syncMatch(this, data);
                syncLogistics(this, data);
                syncUnits(this, data);
                syncLegacyPanels(this, data);
                syncMechanism(this, data);
                syncInjuryAndRespawn(this, data);
                syncRobot(this, data);
                syncSentry(this, data);
                syncPath(this, data);
                syncEvents(this, data);
                syncChannels(this, data);
                syncDisplay(this, data);
            }
        }
    };
};
