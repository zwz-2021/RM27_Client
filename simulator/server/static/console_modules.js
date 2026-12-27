// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleModules = function (socket) {
    const saveTimeoutMs = 5000;
    const groundRoles = [1, 3, 4, 5, 7];
    const deviceRoles = [1, 3, 4, 5, 6, 7, 8, 9];

    // 空白表示省略字段，零表示离线。两种情况不能合并。
    function displayValue(value) {
        return value == null ? '' : String(value);
    }

    function commandValue(value) {
        return value == null || value === '' ? null : Number(value);
    }

    function saveResult(error, reply, publishing) {
        if (error) {
            return '保存超时，请检查连接后重试';
        }
        if (reply?.ok !== true) {
            return reply?.error || '保存失败';
        }
        return publishing
            ? '已保存；按 1 Hz 周期发布，客户端应在下一周期更新'
            : '已保存；模块周期发布已暂停，其他消息继续';
    }

    return {
        data() {
            return {
                robotModuleStatus: {},
                robotModuleStatusForm: {},
                robotModuleFields: [
                    { key: 'power_manager', label: '电源管理', roles: deviceRoles },
                    { key: 'rfid', label: 'RFID / 场地交互', roles: groundRoles },
                    { key: 'light_strip', label: '灯条', roles: groundRoles },
                    { key: 'small_shooter', label: '17mm 测速', roles: [3, 4, 5, 7] },
                    { key: 'big_shooter', label: '42mm 测速', roles: [1] },
                    { key: 'uwb', label: '定位', roles: groundRoles },
                    { key: 'armor', label: '装甲（协议单项）', roles: groundRoles },
                    { key: 'video_transmission', label: '图传', roles: [1, 3, 4, 5, 6, 7] },
                    { key: 'capacitor', label: '电容', roles: groundRoles },
                    { key: 'main_controller', label: '主控', roles: deviceRoles },
                    { key: 'modular_42mm', label: '42mm 模块安装权限', roles: [1] }
                ],
                robotModulePublishing: true,
                robotModuleFeedback: '',
                robotModuleBusy: false,
                robotModuleStatusDirty: false,
                isSyncingRobotModuleStatusForm: false
            };
        },
        methods: {
            syncRobotModuleStatusFormFromState(state = {}) {
                this.isSyncingRobotModuleStatusForm = true;
                this.robotModuleStatusForm = Object.fromEntries(
                    this.robotModuleFields.map(({ key }) => [key, displayValue(state[key])])
                );
                // Vue 的深度监听延后执行，同步结束前不把服务端读数标成用户修改。
                this.$nextTick(() => {
                    this.isSyncingRobotModuleStatusForm = false;
                });
            },
            isRobotModuleStatusFormEqual(state = {}) {
                return this.robotModuleFields.every(({ key }) =>
                    displayValue(state[key]) === this.robotModuleStatusForm[key]);
            },
            isRobotModuleApplicable(field) {
                const role = Number(this.statusRobotId) % 100;
                return field.roles.includes(role);
            },
            sendRobotModuleStatus() {
                const fields = this.robotModuleFields.map(({ key }) =>
                    [key, commandValue(this.robotModuleStatusForm[key])]);
                this.sendModuleCommand('send_robot_module_status', {
                    ...Object.fromEntries(fields),
                    expected_robot_id: this.statusRobotId
                });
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
                socket.timeout(saveTimeoutMs).emit('referee_command', { command, ...payload }, (error, reply) => {
                    this.robotModuleBusy = false;
                    if (robotId !== this.statusRobotId) {
                        return;
                    }
                    const publishing = command === 'set_robot_module_publishing'
                        ? payload.enabled : this.robotModulePublishing;
                    this.robotModuleFeedback = saveResult(error, reply, publishing);
                });
            }
        },
        watch: {
            robotModuleStatusForm: {
                handler() {
                    if (!this.isSyncingRobotModuleStatusForm) {
                        this.robotModuleStatusDirty = true;
                    }
                },
                deep: true
            }
        }
    };
};
