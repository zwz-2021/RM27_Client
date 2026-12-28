// 样本由模拟器保存。编辑器只允许修改当前席位、当前局和同一版本的草稿。
window.seatSampleEditor = function (vm, socket, spec) {
    'use strict';

    const replyTimeoutMs = 5000;
    const maxUint32 = 0xffffffff;
    const { fields, seats, command, sampleKey, generationKey } = spec;
    const fieldsByKey = new Map(fields.map(field => [field.key, field]));
    const uint32 = value => Number.isInteger(value) && value >= 0 && value <= maxUint32;
    const text = (sample, key) => String(sample?.[key] ?? '');
    const draft = sample => Object.fromEntries(fields.map(({ key }) => [key, text(sample, key)]));
    const initial = () => ({ context: null, draft: draft(null), pending: null, feedback: '', mqtt: null });
    const state = window.Vue.observable(initial());

    function validSample(sample) {
        // null 是暂停下发，空对象表示已保存一个所有字段均省略的包。
        if (sample === null) {
            return true;
        }
        if (!sample || typeof sample !== 'object' || Array.isArray(sample)) {
            return false;
        }
        return Object.entries(sample).every(([key, value]) => {
            const field = fieldsByKey.get(key);
            return field && (field.boolean ? typeof value === 'boolean' : uint32(value));
        });
    }

    function matches(left, right) {
        if (left === null || right === null) {
            return left === right;
        }
        return fields.every(({ key }) => left[key] === right[key]);
    }

    function parseValue(field, raw) {
        if (field.boolean) {
            if (raw === 'true' || raw === 'false') {
                return raw === 'true';
            }
            return null;
        }
        const value = Number(raw);
        return /^[0-9]+$/.test(raw) && uint32(value) ? value : null;
    }

    function meaning(field, value) {
        if (field.boolean) {
            return value ? '是' : '否';
        }
        return field.format ? field.format(value) : field.choices[value] ?? '未知值';
    }

    function savedField(field, sample) {
        const value = sample[field.key];
        if (value === undefined) {
            return field.label + ' 省略';
        }
        const code = field.boolean || field.format ? '' : value + ' ';
        return field.label + ' ' + code + meaning(field, value);
    }

    function receive(request, connection, error, reply) {
        if (state.pending !== request || connection !== socket.id) {
            return;
        }
        state.pending = null;
        if (error || !reply?.ok || !reply[generationKey]) {
            state.feedback = error ? '未收到回执，请先核对已保存值。'
                : reply?.error || '未确认保存结果，请核对已保存值。';
            return;
        }
        // 回执先到时仍须等全量快照，不能据此恢复其他字段。
        reset();
    }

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
        if (sameSeat && before.generation === generation && matches(before.sample, sample)) {
            return;
        }

        // 快照先到时核对待保存内容，过期草稿不带入新版本。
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
        id: spec.id,
        get title() {
            return typeof spec.title === 'function' ? spec.title(state.context?.robot) : spec.title;
        },
        get fields() {
            // 共用一个下行主题的席位可以有不同字段，显示和组包都按当前席位筛选。
            return fields.filter(field => !field.seats || field.seats.includes(state.context?.robot));
        },
        reset,
        sync,
        get context() {
            return state.context;
        },
        get draft() {
            return state.draft;
        },
        get mqtt() {
            return state.mqtt;
        },
        get dirty() {
            return dirty();
        },
        get supported() {
            return seats.includes(state.context?.robot);
        },
        get owner() {
            const context = state.context;
            if (!context) {
                return vm.connected ? '等待席位和局次' : '控制台已断开';
            }
            const side = context.robot < 100 ? '红方' : '蓝方';
            return side + ' ' + context.robot + ' 号 · 第 ' + context.round + ' 局';
        },
        get editable() {
            return vm.connected && this.supported && !state.pending &&
                vm.currentRobotId === state.context.robot && vm.gameStatus.current_round === state.context.round;
        },
        get link() {
            if (state.mqtt === null) {
                return 'MQTT 状态待同步';
            }
            if (state.mqtt) {
                return 'MQTT 已连接';
            }
            return this.supported ? 'MQTT 未连接，可保存，暂不下发' : 'MQTT 未连接';
        },
        get saved() {
            if (!state.context) {
                return ['等待模拟器同步'];
            }
            if (!this.supported) {
                return [spec.unsupported];
            }
            const sample = state.context.sample;
            if (sample === null) {
                return ['未配置，暂停下发'];
            }
            if (!Object.keys(sample).length) {
                if (this.fields.length === 1) {
                    return ['已保存空包，' + this.fields[0].label + '省略'];
                }
                const count = ({ 2: '两', 3: '三', 8: '八' })[this.fields.length] || this.fields.length;
                return ['已保存空包，' + count + '项均省略'];
            }
            return ['已保存', ...this.fields.map(field => savedField(field, sample))];
        },
        get values() {
            const values = {};
            for (const field of this.fields) {
                const raw = state.draft[field.key];
                if (raw === '') {
                    continue;
                }
                const value = parseValue(field, raw);
                if (value === null) {
                    return null;
                }
                values[field.key] = value;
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
            if (state.pending) {
                return '正在保存，请稍候…';
            }
            if (!this.editable) {
                return '';
            }
            if (this.values === null) {
                return '请输入 0 到 4294967295 的十进制整数，或留空省略。';
            }
            if (state.feedback) {
                return state.feedback;
            }
            if (dirty()) {
                return this.canSave ? '草稿尚未保存' : '数值与已保存样本一致';
            }
            return '';
        },
        hint(field) {
            const raw = state.draft[field.key];
            if (!raw) {
                return '省略';
            }
            const value = parseValue(field, raw);
            return value === null ? '输入无效' : meaning(field, value);
        },
        edit(key, raw) {
            if (!this.editable || !this.fields.some(field => field.key === key)) {
                return;
            }
            state.feedback = '';
            state.draft[key] = raw;
        },
        revert() {
            if (!this.editable) {
                return;
            }
            state.draft = draft(state.context.sample);
            state.feedback = '';
        },
        save(clear) {
            if (!this.editable || !socket.connected) {
                return;
            }
            const context = state.context;
            if (clear ? context.sample === null : !this.canSave) {
                return;
            }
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
            socket.volatile.timeout(replyTimeoutMs).emit('referee_command', request,
                (error, reply) => receive(request, connection, error, reply));
        }
    });
};
