// RM27 测试入口。席位范围、发布计数、客户端订阅均使用服务端快照。
window.consoleBench = function (socket) {
    const reports = {
        GameStatus: ['比赛阶段与局次', 'match', 'match-control'],
        GlobalUnitStatus: ['全局单位与阵地', 'match', 'battlefield'],
        GlobalLogisticsStatus: ['经济与科技', 'match', 'economy'],
        GlobalSpecialMechanism: ['特殊机制计时', 'match', 'global-special-mechanism'],
        RobotStaticStatus: ['身份与性能上限', 'robot', 'static-status'],
        RobotDynamicStatus: ['血量、热量与许可', 'robot', 'dynamic-status'],
        RobotModuleStatus: ['模块状态', 'robot', 'robot-module-status'],
        RobotInjuryStat: ['单次存活伤害', 'robot', 'robot-injury-stat'],
        RobotRespawnStatus: ['复活资格与进度', 'robot', 'robot-respawn-status'],
        Event: ['比赛通知', 'events', 'outpost-control-event'],
        Buff: ['增益', 'events', 'buff-samples'],
        PenaltyInfo: ['判罚', 'events', 'penalty'],
        CustomByteBlock: ['自定义字节下行', 'video', 'custom-bytes'],
        RobotPosition: ['位置与朝向', 'field', 'positions'],
        RobotPathPlanInfo: ['完整路径', 'field', 'path-sample-editor'],
        MapClickInfo: ['地图标记', 'field', 'map-click-editor'],
        RadarInfoToClient: ['雷达八项', 'field', 'radar-editor'],
        RuneStatusSync: ['能量机关', 'events', 'rune-control'],
        RobotPerformanceSelectionSync: ['性能与控制方式', 'role', 'performance-sample'],
        TechCoreMotionStateSync: ['科技核心与装配', 'role', 'tech-core-sample'],
        SentryStatusSync: ['哨兵姿态', 'role', 'sentry-sample'],
        SentryCtrlResult: ['哨兵干预结果', 'role', 'sentry-ctrl-demo'],
        DartSelectTargetStatusSync: ['飞镖目标与闸门', 'role', 'dart-sample']
    };
    const requests = {
        CustomControl: '控制器字节',
        CommonCommand: '兑换、复活与远程补给',
        AssemblyCommand: '装配',
        MapClickCmd: '地图标记',
        RobotPerformanceSelectionCommand: '哨兵控制方式',
        SentryCtrlCommand: '哨兵干预',
        DartCommand: '飞镖'
    };
    const roles = { 1: '重装', 3: '步兵 1', 4: '步兵 2', 6: '指挥手' };
    const nav = [
        ['home', '联测总览'], ['match', '比赛与战场'], ['robot', '机器人状态'], ['role', '席位专项'],
        ['events', '事件与判罚'], ['field', '场地地图'], ['video', '图传与字节'], ['link', '收发与故障']
    ];
    const icons = [
        'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
        'M5 21V4l5-1 5 2 5-1v10l-5 1-5-2-5 1',
        'M12 3v4 M7 12h1 M16 12h1 M9 16h6 M5 7h14a1 1 0 011 1v11H4V8a1 1 0 011-1z M2 11v4 M22 11v4',
        'M12 3l9 5-9 5-9-5z M3 12l9 5 9-5 M3 16l9 5 9-5',
        'M7 17h10l3-1-2-4v-2a6 6 0 00-12 0v2l-2 4z M10 20h4 M12 2v2',
        'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16',
        'M3 5h13v14H3z M16 10l5-3v10l-5-3z',
        'M3 7h17l-4-4 M21 17H4l4 4'
    ];
    const emptyTraffic = () => ({ reports: [], requests: [], counts: {}, sent: {}, recent: [], paused: [] });
    const initialPenalty = () => ({ penalty_type: '1', penalty_effect_sec: '', total_penalty_num: '' });
    const samples = {
        performance: { shooter: 1, chassis: 1 },
        sentry: { posture_id: 3, is_weakened: false, is_powered: false },
        dart: { target_id: 1, open: 0 },
        'tech-core': { maximum_difficulty_level: 1, basic_state: 1, putin_state: 0, move_state: 0, rotate_state: 0 }
    };

    function resetEdits(vm) {
        vm.seatEditors.forEach(editor => editor.reset());
        vm.resetSentryResult();
        vm.resetGameStatusEdits();
        vm.resetLogisticsDrafts();
        vm.resetRobotStaticStatusEdits();
        vm.resetDynamicEdits();
        vm.resetPositionEdits();
        vm.resetPathSample();
        vm.resetMapClick();
        vm.resetRadar();
        vm.resetBuffForm();
        vm.resetCustomByteBlock();
        vm.robotInjuryDirty = false;
        vm.injuryFormGeneration = null;
        vm.mechanismGeneration = null;
        vm.robotModuleStatusDirty = false;
        vm.controlEventFeedback = '';
        vm.controlEventBusy = false;
        vm.teamHeatEdits = {};
        vm.teamFireRateEdits = {};
        vm.baseInputError = '';
        vm.penalty = initialPenalty();
        vm.penaltyFeedback = '';
        vm.poseDraft = null;
        vm.poseFeedback = '';
        vm.linkFeedback = '';
        vm.selectedVideo = '';
        vm.customVideoUrl = '';
        vm.isEditingControlValues = false;
        vm.isEditingMatchForm = false;
        vm.manualMatchWinner = null;
    }

    return {
        data() {
            return {
                nav, icons, reports, requests,
                page: 'home',
                traffic: emptyTraffic(),
                clientIds: [],
                onlineClients: [],
                clientLink: null,
                brokerOnline: false,
                linkTopic: 'RobotDynamicStatus',
                linkFeedback: '',
                penalty: initialPenalty(),
                penaltyTypes: ['黄牌', '双方黄牌', '红牌', '超功率', '超热', '超射速'],
                penaltyFeedback: '',
                poseDraft: null,
                poseFeedback: '',
                team: 'red'
            };
        },
        computed: {
            isHeavy() { return this.statusRobotId % 100 === 1; },
            isCommander() { return this.statusRobotId % 100 === 6; },
            isInfantry() { return [3, 4].includes(this.statusRobotId % 100); },
            positionRobot() { return this.isCommander ? this.statusRobotId + 1 : this.statusRobotId; },
            positionIndex() { return this.robotIds.indexOf(this.positionRobot); },
            currentPose() { return this.positions[this.positionIndex] || {}; },
            roleName() { return roles[this.statusRobotId % 100]; },
            sectionTitle() { return this.nav.find(([key]) => key === this.page)?.[1]; },
            reportCount() { return this.traffic.reports.filter(topic => this.traffic.sent[topic]).length; },
            requestCount() { return Object.values(this.traffic.counts).reduce((sum, value) => sum + value, 0); },
            selectedReports() { return this.seatEditors.filter(editor => editor.supported); },
            hasFault() {
                return this.traffic.observe || this.traffic.mismatch || this.traffic.paused.length
                    || this.clientLink?.offline || this.clientLink?.rejected;
            },
            faultText() {
                const faults = this.traffic.paused.map(name => '已停发 ' + reports[name][0]);
                if (this.traffic.observe) faults.push('只记录上行');
                if (this.traffic.mismatch) faults.push('下发错号');
                if (this.clientLink?.offline) faults.push('持续断线');
                if (this.clientLink?.rejected) faults.push('拒订 ' + this.clientLink.rejected);
                return faults.join('　·　');
            },
            mqttText() {
                return !this.connected ? 'MQTT 未知' : this.brokerOnline ? 'MQTT 在线' : 'MQTT 离线';
            }
        },
        methods: {
            clientLabel(id) {
                return (id >= 100 ? '蓝方' : '红方') + ' · ' + roles[id % 100] + '  /  ' + id;
            },
            clearBench() {
                this.brokerOnline = false;
                this.clientLink = null;
                this.onlineClients = [];
                this.traffic = emptyTraffic();
                socket.selection = null;
            },
            syncBench(data) {
                const changed = socket.selection !== data.selection;
                if (changed) {
                    resetEdits(this);
                    this.team = data.currentRobotId >= 100 ? 'blue' : 'red';
                    this.dartHitTeam = this.team;
                    this.dartGateTeam = this.team === 'red' ? 'blue' : 'red';
                    this.linkTopic = 'RobotDynamicStatus';
                    this.applySimulationPayload(data.simulationStatus, false);
                } else if (this.traffic.generation !== data.traffic.generation) {
                    this.penaltyFeedback = this.linkFeedback = this.poseFeedback = '';
                    this.poseDraft = null;
                }
                socket.selection = data.selection;
                this.clientIds = data.clients;
                this.clientLink = data.clientLink;
                this.onlineClients = data.onlineClients;
                this.traffic = data.traffic;
                this.brokerOnline = data.mqttConnected;
                if (changed) {
                    this.$nextTick(() => this.openHash());
                }
            },
            navigate(page, target = '') {
                this.page = page;
                const hash = '#' + (target || page);
                if (location.hash !== hash) {
                    history.pushState(null, '', hash);
                }
                this.$nextTick(() => {
                    if (page === 'field') {
                        this.resizeMinimapCanvas();
                    }
                    const node = target && document.getElementById(target);
                    if (node && node.offsetParent !== null) {
                        node.scrollIntoView({ block: 'start' });
                    } else {
                        window.scrollTo(0, 0);
                    }
                });
            },
            openHash() {
                const id = location.hash.slice(1);
                const page = document.getElementById(id)?.closest('[data-page]')?.dataset.page;
                if (page) {
                    this.navigate(page, id);
                } else {
                    this.navigate(this.nav.some(([key]) => key === id) ? id : 'home');
                }
            },
            openTopic(topic) {
                const [, page, id] = reports[topic];
                this.navigate(page, id);
            },
            reportTime(time) {
                return time ? new Date(time * 1000).toLocaleTimeString('zh-CN', { hour12: false }) : '—';
            },
            topicState(topic) {
                if (this.traffic.paused.includes(topic)) return '已停发';
                if (this.clientLink?.rejected === topic) return '拒订';
                if (!this.brokerOnline) return '断开';
                if (this.traffic.sent[topic]) return this.traffic.sent[topic].count + ' 次';
                return '待触发';
            },
            explain(entry) {
                return Object.entries(entry.fields).map(([key, value]) =>
                    key + ' = ' + (value === '' ? '空字节' : String(value))).join('  ·  ') || '未提供字段';
            },
            benchCommand(command, fields, feedback, notice) {
                if (!socket.connected || !this.traffic.generation) return;
                const selection = socket.selection;
                const generation = this.traffic.generation;
                this[feedback] = '正在提交…';
                socket.volatile.timeout(5000).emit('referee_command',
                    { command, generation, ...fields }, (error, reply) => {
                        if (selection !== socket.selection || generation !== this.traffic.generation) return;
                        this[feedback] = error ? '提交超时，请核对服务端状态' :
                            reply?.ok ? notice : (reply?.error || '未提交');
                    });
            },
            testLink(action, enabled = true, topic = this.linkTopic) {
                this.benchCommand('link_test', { action, enabled, topic, faultRevision: this.clientLink?.faultRevision }, 'linkFeedback',
                    action === 'bad_packet' ? '已向本席提交一条截断包。请核对客户端的拒收记录。' : '已应用，请核对最新状态。');
            },
            sendPenalty() {
                const fields = {};
                for (const [key, value] of Object.entries(this.penalty)) {
                    const raw = String(value).trim();
                    if (!raw) continue;
                    if (!/^\d+$/.test(raw) || Number(raw) > 4294967295) {
                        this.penaltyFeedback = '请输入 0 到 4294967295 的整数，或留空。';
                        return;
                    }
                    fields[key] = Number(raw);
                }
                this.benchCommand('send_penalty', { fields }, 'penaltyFeedback', '已提交本席判罚，请核对客户端。');
            },
            editPose() {
                this.poseFeedback = '';
                this.poseDraft = Object.fromEntries(['x', 'y', 'z', 'angle'].map(key => [key, this.currentPose[key] ?? '']));
            },
            savePose() {
                const changes = {};
                for (const [key, raw] of Object.entries(this.poseDraft)) {
                    const value = String(raw).trim();
                    if (key === 'z' && !value) {
                        changes.z = null;
                    } else if (!value || !Number.isFinite(Number(value))) {
                        this.poseFeedback = '请输入有限坐标与朝向，高度可以留空。';
                        return;
                    } else {
                        changes[key] = Number(value);
                    }
                }
                this.submitPosition(this.positionIndex, changes, error => {
                    this.poseFeedback = error || '已保存，等待位置同步。';
                    if (!error) this.poseDraft = null;
                });
            },
            example(editor) {
                const sample = editor.id === 'performance' && this.isCommander
                    ? { sentry_control: 0 } : samples[editor.id];
                this.fillSeatDraft(editor, sample);
            },
            fillSeatDraft(editor, sample) {
                editor.fields.forEach(({ key }) => editor.edit(key, String(sample[key] ?? '')));
            },
            canRespond(entry) {
                return this.traffic.requests.includes(entry.topic) && entry.topic !== 'CustomControl'
                    && !entry.outcome.startsWith('拒绝');
            },
            respond(entry) {
                // 从实收生成可修改的裁判草稿。需明确提交，绝不从客户端请求推断成功。
                const fields = entry.fields;
                if (entry.topic === 'MapClickCmd') {
                    this.mapClickForm = Object.fromEntries(window.MapClickSample.fields.map(({ key }) =>
                        [key, String(fields[key] ?? '')]));
                    this.navigate('field', 'map-click-editor');
                } else if (entry.topic === 'RobotPerformanceSelectionCommand') {
                    this.fillSeatDraft(this.performanceEditor, fields);
                    this.navigate('role', 'performance-sample');
                } else if (entry.topic === 'SentryCtrlCommand') {
                    this.sentryCtrlCommand = fields.command_id;
                    this.sentryCtrlCode = '';
                    this.navigate('role', 'sentry-ctrl-demo');
                } else if (entry.topic === 'AssemblyCommand') {
                    this.controlEventId = 15;
                    this.changeControlEvent();
                    this.navigate('events', 'outpost-control-event');
                } else if (entry.topic === 'DartCommand') {
                    this.navigate('role', 'dart-sample');
                } else if (entry.topic === 'CommonCommand') {
                    this.navigate('robot', [3, 4].includes(fields.cmd_type) ? 'robot-respawn-status' : 'dynamic-status');
                }
            }
        },
        mounted() {
            window.addEventListener('hashchange', this.openHash);
        },
        beforeDestroy() {
            window.removeEventListener('hashchange', this.openHash);
        }
    };
};
