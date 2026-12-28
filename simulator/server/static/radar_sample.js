// 通信协议 §2.2.19 与 P-001。使用后端给出的编号顺序，切席后重新核对。
(function (root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    } else {
        root.RadarSample = api;
    }
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';

    const flags = ['无', '有', '有，定位离线'];
    const roles = { 1: '重装', 3: '步兵', 4: '步兵', 7: '哨兵' };

    function validOrder(ids, seat) {
        if (!Array.isArray(ids) || ids.length !== 8) {
            return false;
        }
        const firstBlue = seat == null ? ids[0] === 101 : seat < 100;
        const team = [1, 3, 4, 7];
        const blueTeam = team.map(id => id + 100);
        const order = firstBlue ? [...blueTeam, ...team] : [...team, ...blueTeam];
        return ids.every((id, index) => id === order[index]);
    }

    function validReceipt(rows, ids) {
        const uint32 = value => Number.isInteger(value) && value >= 0 && value <= 0xffffffff;
        return Array.isArray(rows) && rows.length === ids.length && ids.every((id, i) => {
            const row = rows[i];
            return row?.robot_id === id && uint32(row.target_pos_x) && uint32(row.target_pos_y)
                && [0, 1, 2].includes(row.is_high_light);
        });
    }

    function emptyDraft(ids) {
        return ids.map(robot_id => ({ robot_id, x: '', y: '', is_high_light: '0' }));
    }

    function exampleDraft(ids) {
        const rows = emptyDraft(ids);
        for (const row of rows) {
            if (row.robot_id === 101) {
                Object.assign(row, { x: '12.34', y: '5.67', is_high_light: '1' });
            }
            if (row.robot_id === 3) {
                Object.assign(row, { x: '4', y: '2', is_high_light: '2' });
            }
        }
        return rows;
    }

    function coordinate(raw) {
        const token = typeof raw === 'string' ? raw.trim() : '';
        if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(token)) {
            return null;
        }
        const metres = Number(token);
        if (metres === 0 && /[1-9]/.test(token.split(/[eE]/)[0])) {
            return null;
        }
        const scaled = metres * 100;
        if (!Number.isFinite(scaled)) {
            return null;
        }
        // 厘米预览与后端一致，恰好半厘米时向偶数舍入，再截去负数。
        const base = Math.floor(scaled);
        const half = scaled - base === 0.5;
        const rounded = half ? base + Math.abs(base % 2) : Math.round(scaled);
        if (rounded > 0xffffffff) {
            return null;
        }
        return { metres: metres || 0, cm: Math.max(0, rounded) };
    }

    function parseRow(row) {
        const id = row.robot_id;
        const error = (key, text) => ({ invalid: key + '-' + id, error: id + ' 号' + text, preview: '待更正' });
        if (typeof row.is_high_light !== 'string' || !['0', '1', '2'].includes(row.is_high_light)) {
            return error('flag', '请选择有效标识');
        }
        const flag = Number(row.is_high_light);
        if (row.x === '' && row.y === '') {
            if (flag) {
                return error('flag', '缺位时标识应为 0，请补齐坐标或取消标识');
            }
            return { value: { robot_id: id }, preview: '缺位' };
        }
        const x = coordinate(row.x);
        const y = coordinate(row.y);
        for (const [axis, point] of [['x', x], ['y', y]]) {
            if (!point) {
                return error(axis, '的 ' + axis.toUpperCase() + (row[axis] === ''
                    ? ' 坐标未填写' : ' 应为有效米值，换算后不得超过 4294967295 厘米'));
            }
        }
        return {
            value: { robot_id: id, x: x.metres, y: y.metres, is_high_light: flag },
            preview: x.cm + ' / ' + y.cm
        };
    }

    function parseDraft(rows, ids) {
        if (!validOrder(ids) || !Array.isArray(rows) || rows.length !== 8 ||
                ids.some((id, i) => rows[i]?.robot_id !== id)) {
            return { error: '请核对当前席位的八个编号', previews: [] };
        }
        const parsed = rows.map(parseRow);
        const previews = parsed.map(item => item.preview);
        const invalid = parsed.find(item => item.error);
        if (invalid) {
            return { ...invalid, previews };
        }
        return { sample: { robot_info: parsed.map(item => item.value) }, previews };
    }

    function editor(socket) {
        return {
            data: () => ({
                radarFlags: flags,
                radarRoles: roles,
                radarIds: [],
                radarRows: [],
                radarContext: null,
                radarOnline: false,
                radarReceipt: null,
                radarReceiptInvalid: false,
                radarRevision: 0,
                radarComposing: false,
                radarBusy: false,
                radarFeedback: null
            }),
            computed: {
                radarDraft() {
                    return parseDraft(this.radarRows, this.radarIds);
                },
                radarEmpty() {
                    return this.radarDraft.sample?.robot_info.every(row => row.x == null);
                },
                radarContextMissing() {
                    if (!this.connected) {
                        return '网页与模拟器已断开';
                    }
                    const context = this.radarContext;
                    if (!this.gameStatusReady || !context || this.statusRobotId !== this.currentRobotId ||
                            context.expected_robot_id !== this.currentRobotId ||
                            context.expected_round !== this.gameStatus.current_round) {
                        return '等待当前席位、局次和雷达名单';
                    }
                    return '';
                },
                radarUnavailable() {
                    return this.radarContextMissing || (this.radarOnline ? '' : 'MQTT 未连接，暂不能提交');
                },
                radarCanSubmit() {
                    return !this.radarBusy && !this.radarComposing && !this.radarUnavailable && !!this.radarDraft.sample;
                },
                radarNotice() {
                    if (this.radarUnavailable) {
                        return this.radarUnavailable;
                    }
                    if (this.radarBusy) {
                        return '等待本机 MQTT 确认';
                    }
                    return this.radarFeedback?.text || '';
                }
            },
            methods: {
                setRadarDraft(example = false) {
                    if (this.radarBusy) {
                        return;
                    }
                    // 重建输入框，避免上一局未提交的输入法内容写到新草稿。
                    this.radarRevision++;
                    this.radarComposing = false;
                    this.radarRows = example ? exampleDraft(this.radarIds) : emptyDraft(this.radarIds);
                    this.radarFeedback = null;
                },
                resetRadar(ids = []) {
                    this.radarContext = null;
                    this.radarOnline = false;
                    this.radarReceipt = null;
                    this.radarReceiptInvalid = false;
                    this.radarBusy = false;
                    this.radarIds = ids.slice();
                    this.setRadarDraft();
                },
                syncRadar(data) {
                    const next = {
                        expected_round: data.gameStatus?.current_round,
                        expected_robot_id: data.currentRobotId,
                        expected_generation: data.radarInfoGeneration,
                        expected_mqtt_generation: data.mqttGeneration
                    };
                    if (!Object.values(next).every(Number.isInteger) ||
                            !validOrder(data.radarRobotIds, next.expected_robot_id)) {
                        this.resetRadar();
                        return;
                    }
                    const online = data.mqttConnected === true;
                    if (!this.radarContext || this.radarOnline !== online ||
                            Object.keys(next).some(key => this.radarContext[key] !== next[key])) {
                        this.resetRadar(data.radarRobotIds);
                        this.radarContext = next;
                        this.radarOnline = online;
                    }
                    // 其他网页可能已发出新样本，最近确认记录只从服务器快照读取。
                    const rows = data.radarInfo?.robot_info;
                    this.radarReceiptInvalid = data.radarInfo != null && !validReceipt(rows, this.radarIds);
                    this.radarReceipt = this.radarReceiptInvalid ? null : (rows ?? null);
                },
                sendRadar() {
                    if (!socket.connected || !this.radarCanSubmit) {
                        return;
                    }
                    const context = this.radarContext;
                    const connection = socket.id;
                    const payload = { command: 'set_radar_info', ...context, ...this.radarDraft.sample };
                    this.radarBusy = true;
                    this.radarFeedback = null;
                    socket.volatile.timeout(5000).emit('referee_command', payload, (error, reply) => {
                        if (context !== this.radarContext || connection !== socket.id || this.radarUnavailable) {
                            return;
                        }
                        this.radarBusy = false;
                        if (error || !reply?.ok) {
                            this.radarFeedback = { error: true, text: error
                                ? '网页未收到答复，请核对最近确认和接收记录。不会自动重发'
                                : reply?.error || '雷达样本未获确认，请核对接收记录' };
                            return;
                        }
                        this.radarFeedback = { text: '本机 MQTT 已确认接收本次雷达样本' };
                    });
                }
            }
        };
    }

    return { emptyDraft, exampleDraft, parseDraft, editor };
}));
