// The simulator saves whole per-seat reports. The 1 Hz worker alone sends them to MQTT.
window.performanceSampleEditor = function (socket) {
    'use strict';

    const seats = [3, 4, 5, 103, 104, 105];
    const fields = Object.freeze([
        { key: 'shooter', label: '发射机构', choices: { 1: '冷却优先', 2: '爆发优先' } },
        { key: 'chassis', label: '底盘性能', choices: { 1: '血量优先', 2: '功率优先' } },
        { key: 'sentry_control', label: '哨兵控制', choices: { 0: '自动', 1: '半自动' } }
    ]);
    const uint32 = n => Number.isInteger(n) && n >= 0 && n <= 4294967295;
    const validInput = raw => /^[0-9]+$/.test(raw) && uint32(Number(raw));
    const validSample = sample => sample === null || (sample && typeof sample === 'object' &&
        !Array.isArray(sample) && Object.keys(sample).every(key =>
            fields.some(field => field.key === key) && uint32(sample[key])));
    const matches = (a, b) => a === b || (a !== null && b !== null &&
        fields.every(({ key }) => a[key] === b[key]));
    const text = (sample, key) => String(sample?.[key] ?? '');
    const draft = sample => Object.fromEntries(fields.map(({ key }) => [key, text(sample, key)]));
    const meaning = (field, value) => field.choices[value] ?? '未知值';

    return {
        data() {
            return {
                performanceFields: fields,
                performanceContext: null,
                performanceDraft: draft(null),
                performancePending: null,
                performanceFeedback: '',
                performanceMqtt: null
            };
        },
        computed: {
            performanceOwner() {
                const context = this.performanceContext;
                if (!context) return this.connected ? '等待席位和局次' : '控制台已断开';
                const side = context.robot < 100 ? '红方' : '蓝方';
                return side + ' ' + context.robot + ' 号 · 第 ' + context.round + ' 局';
            },
            performanceInfantry() {
                return seats.includes(this.performanceContext?.robot);
            },
            performanceEditable() {
                return this.connected && this.performanceInfantry && !this.performancePending &&
                    this.currentRobotId === this.performanceContext.robot &&
                    this.gameStatus.current_round === this.performanceContext.round;
            },
            performanceLink() {
                if (this.performanceMqtt === null) return 'MQTT 状态待同步';
                if (this.performanceMqtt) return 'MQTT 已连接';
                return this.performanceInfantry ? 'MQTT 未连接，可保存，暂不下发' : 'MQTT 未连接';
            },
            performanceSaved() {
                if (!this.performanceContext) return ['等待模拟器同步'];
                if (!this.performanceInfantry) return ['仅支持步兵，请在顶部选择 3、4、5、103、104 或 105 号。'];
                const sample = this.performanceContext.sample;
                if (sample === null) return ['未配置，暂停下发'];
                if (!Object.keys(sample).length) return ['已保存空包，三项均省略'];
                return ['已保存', ...fields.map(field => {
                    const value = sample[field.key];
                    return field.label + ' ' + (value === undefined ? '省略' : value + ' ' + meaning(field, value));
                })];
            },
            performanceDirty() {
                return fields.some(({ key }) => this.performanceDraft[key] !== text(this.performanceContext?.sample, key));
            },
            performanceValues() {
                const values = {};
                for (const { key } of fields) {
                    const raw = this.performanceDraft[key];
                    if (raw === '') continue;
                    if (!validInput(raw)) return null;
                    values[key] = Number(raw);
                }
                return values;
            },
            performanceEmpty() {
                return this.performanceValues !== null && Object.keys(this.performanceValues).length === 0;
            },
            performanceCanSave() {
                return this.performanceEditable && this.performanceValues !== null &&
                    !matches(this.performanceValues, this.performanceContext.sample);
            },
            performanceNotice() {
                if (this.performancePending) return '正在保存，请稍候…';
                if (!this.performanceEditable) return '';
                if (this.performanceValues === null) return '请输入 0 到 4294967295 的十进制整数，或留空省略。';
                if (this.performanceFeedback) return this.performanceFeedback;
                if (this.performanceDirty) return this.performanceCanSave ? '草稿尚未保存' : '数值与已保存样本一致';
                return '';
            }
        },
        methods: {
            performanceHint(field) {
                const raw = this.performanceDraft[field.key];
                if (!raw) return '省略';
                return validInput(raw) ? meaning(field, Number(raw)) : '输入无效';
            },
            editPerformanceField(key, raw) {
                if (!this.performanceEditable) return;
                this.performanceFeedback = '';
                this.performanceDraft[key] = raw;
            },
            revertPerformanceDraft() {
                if (!this.performanceEditable) return;
                this.performanceDraft = draft(this.performanceContext.sample);
                this.performanceFeedback = '';
            },
            resetPerformanceEditor() {
                this.performanceContext = null;
                this.performanceDraft = draft(null);
                this.performancePending = null;
                this.performanceFeedback = '';
                this.performanceMqtt = null;
            },
            syncPerformanceSample(state) {
                const robot = state.currentRobotId;
                const round = state.gameStatus?.current_round;
                const generation = state.performanceGeneration;
                const sample = state.performanceSample;
                if (!socket.connected || !this.connected || !Number.isInteger(robot) ||
                    !Number.isInteger(round) || round < 1 || typeof generation !== 'string' ||
                    !generation || !validSample(sample)) {
                    this.resetPerformanceEditor();
                    return;
                }
                this.performanceMqtt = typeof state.mqttConnected === 'boolean' ? state.mqttConnected : null;
                const before = this.performanceContext;
                const sameSeat = before && before.robot === robot && before.round === round;
                if (sameSeat && before.generation === generation && matches(before.sample, sample)) return;

                // An update can precede its acknowledgement. Only the server snapshot
                // sets the saved values. Never rebase a draft on a different revision.
                const pending = this.performancePending;
                const changed = this.performanceDirty;
                this.performanceContext = Object.freeze({ robot, round, generation, sample });
                this.performanceDraft = draft(sample);
                this.performancePending = null;
                this.performanceFeedback = '';
                if (sameSeat && pending && matches(pending.sample, sample)) {
                    this.performanceFeedback = sample === null ? '样本已清除' : '样本已保存';
                } else if (sameSeat && (pending || changed)) {
                    this.performanceFeedback = '样本已变化，已丢弃旧草稿，请核对最新值。';
                }
            },
            savePerformanceSample(clear) {
                if (!this.performanceEditable || !socket.connected) return;
                const context = this.performanceContext;
                if (clear ? context.sample === null : !this.performanceCanSave) return;
                const request = Object.freeze({
                    command: 'set_performance_sample',
                    sample: clear ? null : this.performanceValues,
                    expected_robot_id: context.robot,
                    expected_round: context.round,
                    expected_generation: context.generation
                });
                const connection = socket.id;
                this.performancePending = request;
                this.performanceFeedback = '';
                socket.volatile.timeout(5000).emit('referee_command', request, (error, reply) => {
                    if (this.performancePending !== request || connection !== socket.id) return;
                    this.performancePending = null;
                    if (error || !reply?.ok || !reply.performanceGeneration) {
                        this.performanceFeedback = error ? '未收到回执，请先核对已保存值。' :
                            reply?.error || '未确认保存结果，请核对已保存值。';
                        return;
                    }
                    // If the ACK arrived first, wait for authoritative values. The
                    // next broadcast may already include another operator's edit.
                    this.resetPerformanceEditor();
                });
            }
        }
    };
};
