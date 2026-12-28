// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleEvents = function (socket) {
    const eventTimeoutMs = 5000;

    // 同一连接中也可能换队、换席或重置表单，回执必须还属于提交时的面板。
    function matchesPanel(vm, feedback, packet) {
        const sameRobot = packet.expected_robot_id === vm.currentRobotId;
        const generation = packet.expected_generation;
        switch (feedback) {
            case 'runeFinishFeedback':
                return generation === vm.runeScenario.generation
                    && packet.team === vm.runeTeam && packet.rune_type === vm.runeType;
            case 'outpostStatusFeedback':
                return packet.team === vm.outpostTeam && sameRobot;
            case 'outpostHealthFeedback':
                return packet.team === vm.outpostTeam && generation === vm.outpostHealthGeneration;
            case 'outpostControlFeedback':
                return packet.team === vm.outpostTeam && sameRobot && generation === vm.outpostHealthGeneration;
            case 'baseControlFeedback':
            case 'baseArmorFeedback':
            case 'baseAttackFeedback':
                return packet.team === vm.baseTeam && sameRobot && generation === vm.baseAttackEventGeneration;
            case 'dartGateOpenedFeedback':
                return packet.team === vm.dartGateTeam && sameRobot && generation === vm.dartGateEventGeneration;
            case 'dartHitFeedback':
                return packet.team === vm.dartHitTeam && packet.target_id === vm.dartHitTarget
                    && sameRobot && generation === vm.dartHitEventGeneration;
            default:
                return true;
        }
    }

    function failureText(feedback, command, error, reply) {
        if (feedback === 'baseControlFeedback' || feedback === 'outpostControlFeedback') {
            return error ? '回执超时，请核对已保存的阵地状态' : reply?.error || '阵地设置失败';
        }
        if (feedback === 'runeFinishFeedback' && command !== 'finish_activate_rune') {
            return error ? '回执超时，请核对机关状态' : reply?.error || '机关状态未更新';
        }
        return error ? '回执超时，请先查看客户端是否收到事件' : reply?.error || '事件提交失败';
    }

    return {
        data() {
            return {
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
                controlEventBusy: false,
                controlEventFeedback: '',
                eliminationKiller: '',
                eliminationVictim: '',
                eliminationRobotIds: [],
                eventCommand: {
                    event_id: 14,
                    param: ''
                },
                isEditingEventCommand: false
            };
        },
        methods: {
            eventRobotLabel(id) {
                return id ? `${this.getRobotLabel(id)}（${id}）` : '未选择';
            },
            changeControlEvent() {
                // 事件切换后先选新参数表的第一项，不能沿用上一事件的值和反馈。
                this.controlEventParam = Object.keys(this.controlEventParameters.options)[0];
                this.controlEventFeedback = '';
            },
            sendControlEvent() {
                const eventId = this.controlEventId;
                if (eventId === 1 && (!this.eliminationVictim || !this.eliminationKiller)) {
                    this.controlEventFeedback = '请分别选择被淘汰方和淘汰方';
                    return;
                }
                const payload = { command: 'send_event', event_id: eventId };
                const submitted = `已提交第 ${this.gameStatus.current_round} 局事件 ${eventId}`;
                // 14 和 16 没有参数，不发送空字符串占位。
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
                if (!socket.connected || this.controlEventBusy) {
                    return;
                }
                const connection = socket.id;
                const packet = { ...payload, expected_round: this.gameStatus.current_round };
                if (feedback === 'runeFinishFeedback') {
                    packet.expected_generation = this.runeScenario.generation;
                }
                this.controlEventBusy = true;
                this[feedback] = '正在提交…';
                socket.volatile.timeout(eventTimeoutMs).emit('referee_command', packet, (error, reply) => {
                    if (socket.id !== connection) {
                        return;
                    }
                    // 断线由会话统一复位。换局或换队仍要先结束本连接的等待。
                    this.controlEventBusy = false;
                    if (this.gameStatus.current_round !== packet.expected_round || !matchesPanel(this, feedback, packet)) {
                        return;
                    }
                    if (error || !reply?.ok) {
                        this[feedback] = failureText(feedback, packet.command, error, reply);
                        return;
                    }
                    this[feedback] = typeof success === 'function' ? success(reply) : success;
                });
            },
            // 有专用入口的事件不能再通过旧通用表单发送。
            sendEvent(eventId = null, param = null) {
                const resolvedEventId = Number(eventId ?? this.eventCommand.event_id);
                if (Number.isInteger(resolvedEventId) && resolvedEventId >= 1 && resolvedEventId <= 16) {
                    return;
                }
                const resolvedParam = param === null ? this.eventCommand.param : param;
                this.eventCommand.event_id = resolvedEventId;
                this.eventCommand.param = String(resolvedParam ?? '');
                this.sendCommand('send_event', {
                    event_id: this.eventCommand.event_id,
                    param: this.eventCommand.param
                });
            }
        },
        computed: {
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
            }
        }
    };
};
