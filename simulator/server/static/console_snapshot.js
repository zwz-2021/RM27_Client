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
            vm.robotModuleStatusDirty = false;
            vm.robotModuleFeedback = '';
            vm.outpostControlFeedback = '';
            vm.outpostStatusFeedback = '';
            vm.baseControlFeedback = '';
            vm.baseArmorFeedback = '';
            vm.statusRobotId = incomingRobotId;
        }
        vm.currentRobotId = incomingRobotId;
    }

    function syncEventGenerations(vm, data) {
        if (data.dartGateEventGeneration != null && data.dartGateEventGeneration !== vm.dartGateEventGeneration) {
            vm.dartGateEventGeneration = data.dartGateEventGeneration;
            vm.dartGateOpenedFeedback = '';
        }
        if (data.dartHitEventGeneration != null && data.dartHitEventGeneration !== vm.dartHitEventGeneration) {
            vm.dartHitEventGeneration = data.dartHitEventGeneration;
            vm.dartHitFeedback = '';
        }
        if (data.outpostHealthGeneration !== vm.outpostHealthGeneration) {
            vm.outpostControlFeedback = '';
            vm.outpostHealthGeneration = data.outpostHealthGeneration;
            vm.outpostHealthFeedback = '';
        }
        if (data.baseAttackEventGeneration !== vm.baseAttackEventGeneration) {
            vm.baseAttackEventGeneration = data.baseAttackEventGeneration ?? null;
            vm.baseAttackFeedback = '';
            vm.baseControlFeedback = '';
            vm.baseArmorFeedback = '';
        }
    }

    function syncMatch(vm, data) {
        const nextGameStatus = { ...vm.gameStatus, ...data.gameStatus };
        if (nextGameStatus.current_round !== vm.gameStatus.current_round) {
            vm.resetGameStatusEdits();
            vm.controlEventFeedback = '';
            vm.outpostHealthFeedback = '';
            vm.outpostControlFeedback = '';
            vm.outpostStatusFeedback = '';
            vm.baseControlFeedback = '';
            vm.baseArmorFeedback = '';
            vm.runeFinishFeedback = '';
            vm.isEditingRuneMetrics = false;
        }
        if (vm.settlementGeneration !== data.settlementGeneration) {
            vm.resetLogisticsDrafts();
            vm.settlementGeneration = data.settlementGeneration;
            vm.settlementEdits = {};
            vm.settlementError = '';
        }
        if (nextGameStatus.current_stage === 5 && vm.gameStatus.current_stage !== 5) {
            vm.settlementEdits = {};
            vm.manualMatchWinner = null;
        }
        vm.gameStatus = nextGameStatus;
        syncEventGenerations(vm, data);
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
        // 后勤同步优先，旧服务只把当前金币放在比赛状态中。
        vm.globalLogisticsStatus = {
            ...vm.globalLogisticsStatus,
            red_economy: vm.gameStatus.red_economy,
            blue_economy: vm.gameStatus.blue_economy,
            ...data.globalLogisticsStatus
        };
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
        if (!vm.isEditingRuneMetrics || vm.getRuneInfo(vm.runeTeam).rune_status !== 2) {
            vm.syncRuneMetricsDraft();
        }
        if (!vm.isEditingControlValues) {
            vm.controlValues.red_economy = vm.globalLogisticsStatus.red_economy ?? vm.controlValues.red_economy;
            vm.controlValues.blue_economy = vm.globalLogisticsStatus.blue_economy ?? vm.controlValues.blue_economy;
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
            vm.injuryFormGeneration = data.injuryFormGeneration;
            vm.robotInjuryDirty = false;
            vm.robotInjuryFeedback = '';
            vm.resetRespawnForm('');
        }
        vm.syncInjurySamples(data);
    }

    function syncRobot(vm, data) {
        vm.seatEditors.forEach(editor => editor.sync(data));
        if (data.robotStaticStatusGeneration !== vm.robotStaticStatusGeneration) {
            vm.resetRobotStaticStatusEdits();
            vm.robotStaticStatusGeneration = data.robotStaticStatusGeneration;
        }
        vm.robotStaticStatus = data.robotStaticStatus || {};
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

    function syncChannels(vm, data) {
        // 仅同步服务端已接收的记录，保留本次尚未提交的输入。
        vm.syncCustomByteBlock(data);
        vm.syncMapClick(data);
        vm.syncRadar(data);
        vm.syncPathSample(data);
        vm.syncBuff(data);
    }

    function syncDisplay(vm, data) {
        vm.lastGameResult = data.lastGameResult || vm.lastGameResult;
        vm.syncPositions(data);
        if (data.videos) {
            vm.videos = data.videos;
            if (!vm.selectedVideo && vm.videos.length > 0) {
                vm.selectedVideo = vm.videos[0];
            }
        }
        if (data.videoStatus) {
            vm.videoStatus = data.videoStatus;
        }
        vm.drawMinimap();
        if (Array.isArray(data.logs)) {
            vm.logs = [...data.logs].reverse();
        }
        vm.$nextTick(() => {
            vm.drawMinimap();
        });
    }

    return {
        methods: {
            applyConsoleSnapshot(data) {
                this.syncBench(data);
                syncSeat(this, data);
                syncMatch(this, data);
                syncLogistics(this, data);
                syncUnits(this, data);
                syncMechanism(this, data);
                syncInjuryAndRespawn(this, data);
                syncRobot(this, data);
                this.syncSentryPanel(data);
                this.dartClock = data.dartClock ?? null;
                syncChannels(this, data);
                syncDisplay(this, data);
            }
        }
    };
};
