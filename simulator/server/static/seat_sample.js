// A server snapshot owns the saved value. A draft is valid only for that exact revision.
window.seatSampleEditor = function (vm, socket, spec) {
    'use strict';

    const { fields, seats, command, sampleKey, generationKey } = spec;
    const uint32 = n => Number.isInteger(n) && n >= 0 && n <= 4294967295;
    const valid = (field, value) => field.boolean ? typeof value === 'boolean' : uint32(value);
    const validInput = (field, raw) => field.boolean ? raw === 'true' || raw === 'false' :
        /^[0-9]+$/.test(raw) && uint32(Number(raw));
    const validSample = sample => sample === null || (sample && typeof sample === 'object' &&
        !Array.isArray(sample) && Object.keys(sample).every(key =>
            fields.some(field => field.key === key && valid(field, sample[key]))));
    const matches = (a, b) => a === b || (a !== null && b !== null &&
        fields.every(({ key }) => a[key] === b[key]));
    const text = (sample, key) => String(sample?.[key] ?? '');
    const draft = sample => Object.fromEntries(fields.map(({ key }) => [key, text(sample, key)]));
    function meaning(field, value) {
        if (field.boolean) return value ? '是' : '否';
        if (field.format) return field.format(value);
        return field.choices[value] ?? '未知值';
    }
    const initial = () => ({ context: null, draft: draft(null), pending: null, feedback: '', mqtt: null });
    const state = window.Vue.observable(initial());

    function reset() {
        Object.assign(state, initial());
    }

    function dirty() {
        return fields.some(({ key }) => state.draft[key] !== text(state.context?.sample, key));
    }

    function sync(snapshot) {
        const robot = snapshot.currentRobotId;
        const round = snapshot.gameStatus?.current_round;
        const generation = snapshot[generationKey];
        const sample = snapshot[sampleKey];
        if (!socket.connected || !vm.connected || !Number.isInteger(robot) ||
            !Number.isInteger(round) || round < 1 || typeof generation !== 'string' ||
            !generation || !validSample(sample)) {
            reset();
            return;
        }
        state.mqtt = typeof snapshot.mqttConnected === 'boolean' ? snapshot.mqttConnected : null;
        const before = state.context;
        const sameSeat = before && before.robot === robot && before.round === round;
        if (sameSeat && before.generation === generation && matches(before.sample, sample)) return;

        // An update can precede its acknowledgement. Never rebase a stale draft.
        const pending = state.pending;
        const changed = dirty();
        state.context = Object.freeze({ robot, round, generation, sample });
        state.draft = draft(sample);
        state.pending = null;
        state.feedback = '';
        if (sameSeat && pending && matches(pending.sample, sample)) {
            state.feedback = sample === null ? '样本已清除' : '样本已保存';
        } else if (sameSeat && (pending || changed)) {
            state.feedback = '样本已变化，已丢弃旧草稿，请核对最新值。';
        }
    }

    return Object.freeze({
        id: spec.id, title: spec.title, fields, reset, sync,
        get context() { return state.context; },
        get draft() { return state.draft; },
        get mqtt() { return state.mqtt; },
        get dirty() { return dirty(); },
        get supported() { return seats.includes(state.context?.robot); },
        get owner() {
            const context = state.context;
            if (!context) return vm.connected ? '等待席位和局次' : '控制台已断开';
            const side = context.robot < 100 ? '红方' : '蓝方';
            return side + ' ' + context.robot + ' 号 · 第 ' + context.round + ' 局';
        },
        get editable() {
            return vm.connected && this.supported && !state.pending &&
                vm.currentRobotId === state.context.robot && vm.gameStatus.current_round === state.context.round;
        },
        get link() {
            if (state.mqtt === null) return 'MQTT 状态待同步';
            if (state.mqtt) return 'MQTT 已连接';
            return this.supported ? 'MQTT 未连接，可保存，暂不下发' : 'MQTT 未连接';
        },
        get saved() {
            if (!state.context) return ['等待模拟器同步'];
            if (!this.supported) return [spec.unsupported];
            const sample = state.context.sample;
            if (sample === null) return ['未配置，暂停下发'];
            if (!Object.keys(sample).length) {
                const count = ({ 2: '两', 3: '三', 8: '八' })[fields.length] || fields.length;
                return ['已保存空包，' + count + '项均省略'];
            }
            return ['已保存', ...fields.map(field => {
                const value = sample[field.key];
                if (value === undefined) return field.label + ' 省略';
                const code = field.boolean || field.format ? '' : value + ' ';
                return field.label + ' ' + code + meaning(field, value);
            })];
        },
        get values() {
            const values = {};
            for (const field of fields) {
                const raw = state.draft[field.key];
                if (raw === '') continue;
                if (!validInput(field, raw)) return null;
                values[field.key] = field.boolean ? raw === 'true' : Number(raw);
            }
            return values;
        },
        get empty() {
            const values = this.values;
            return values !== null && Object.keys(values).length === 0;
        },
        get canSave() {
            const values = this.values;
            return this.editable && values !== null && !matches(values, state.context.sample);
        },
        get notice() {
            if (state.pending) return '正在保存，请稍候…';
            if (!this.editable) return '';
            if (this.values === null) return '请输入 0 到 4294967295 的十进制整数，或留空省略。';
            if (state.feedback) return state.feedback;
            if (dirty()) return this.canSave ? '草稿尚未保存' : '数值与已保存样本一致';
            return '';
        },
        hint(field) {
            const raw = state.draft[field.key];
            if (!raw) return '省略';
            if (!validInput(field, raw)) return '输入无效';
            return meaning(field, field.boolean ? raw === 'true' : Number(raw));
        },
        edit(key, raw) {
            if (!this.editable) return;
            state.feedback = '';
            state.draft[key] = raw;
        },
        revert() {
            if (!this.editable) return;
            state.draft = draft(state.context.sample);
            state.feedback = '';
        },
        save(clear) {
            if (!this.editable || !socket.connected) return;
            const context = state.context;
            if (clear ? context.sample === null : !this.canSave) return;
            const request = Object.freeze({
                command,
                sample: clear ? null : this.values,
                expected_robot_id: context.robot,
                expected_round: context.round,
                expected_generation: context.generation
            });
            const connection = socket.id;
            state.pending = request;
            state.feedback = '';
            socket.volatile.timeout(5000).emit('referee_command', request, (error, reply) => {
                if (state.pending !== request || connection !== socket.id) return;
                state.pending = null;
                if (error || !reply?.ok || !reply[generationKey]) {
                    state.feedback = error ? '未收到回执，请先核对已保存值。' :
                        reply?.error || '未确认保存结果，请核对已保存值。';
                    return;
                }
                // An ACK arriving first cannot supply the rest of the snapshot.
                reset();
            });
        }
    });
};
