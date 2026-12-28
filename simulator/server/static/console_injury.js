// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleInjury = function (socket) {
    const saveTimeoutMs = 5000;

    function fromSample(samples, robotId, fields) {
        const sample = samples?.[robotId] ?? {};
        return Object.fromEntries(fields.map(({ key }) =>
            [key, sample[key] == null ? '' : String(sample[key])]));
    }

    // 两张表共用席位和局次版本。空白不写入样本，false 和零都要发出。
    function parseSample(vm, fields, form) {
        const payload = { robot_id: vm.statusRobotId, expected_generation: vm.injuryFormGeneration };
        for (const { key, label, boolean } of fields) {
            const text = form[key];
            if (text == null || text === '') {
                continue;
            }
            if (boolean) {
                payload[key] = text === 'true';
            } else if (vm.validStatusUint32(text)) {
                payload[key] = Number(text);
            } else {
                return { error: label + '应为 0 到 4294967295 的整数，也可以留空' };
            }
        }
        return { payload };
    }

    function saveError(timeout, reply) {
        if (timeout) {
            return '保存超时，请检查连接后重试';
        }
        return reply?.ok ? '' : reply?.error || '保存失败';
    }

    function acceptRespawn(vm, command, payload) {
        if (command === 'set_robot_respawn_status') {
            vm.respawnDirty = false;
            vm.respawnFeedback = vm.respawnPublishing
                ? '已保存，有样本时按 1 Hz 发布' : '已保存，复活状态周期发布已暂停';
            return;
        }
        vm.respawnPublishing = payload.enabled;
        const status = payload.enabled ? '有样本时按 1 Hz 发布上次保存的内容' : '复活状态周期发布已暂停';
        vm.respawnFeedback = vm.respawnDirty ? '复活状态尚未保存，' + status : status;
    }

    return {
        data() {
            return {
                robotInjuryFields: [
                    { key: 'total_damage', label: '本次存活累计受伤' },
                    { key: 'collision_damage', label: '撞击伤害' },
                    { key: 'small_projectile_damage', label: '17mm 弹丸伤害' },
                    { key: 'large_projectile_damage', label: '42mm 弹丸伤害' },
                    { key: 'dart_splash_damage', label: '飞镖溅射伤害' },
                    { key: 'module_offline_damage', label: '模块离线扣血' },
                    { key: 'offline_damage', label: '异常离线扣血' },
                    { key: 'penalty_damage', label: '判罚扣血' },
                    { key: 'server_kill_damage', label: '服务器强制战亡扣血' },
                    { key: 'killer_id', label: '击杀者 ID（0 表示未检测到）' }
                ],
                robotInjuryForm: {},
                robotInjuryDirty: false,
                robotInjuryBusy: false,
                robotInjuryPublishing: true,
                injuryFormGeneration: null,
                heavyAmmoQuota: {},
                heavyFieldPoint: 'none',
                heavyFieldBusy: false,
                heavyFieldFeedback: '',
                heavyFieldRequestId: 0,
                robotInjuryFeedback: '',
                respawnFields: [
                    { key: 'is_pending_respawn', label: '待复活', boolean: true },
                    { key: 'total_respawn_progress', label: '所需总读条' },
                    { key: 'current_respawn_progress', label: '当前读条进度' },
                    { key: 'can_free_respawn', label: '可以免费复活', boolean: true },
                    { key: 'gold_cost_for_respawn', label: '所需金币' },
                    { key: 'can_pay_for_respawn', label: '允许花费金币复活', boolean: true }
                ],
                respawnForm: {},
                respawnDirty: false,
                respawnBusy: false,
                respawnRequestId: 0,
                respawnPublishing: true,
                respawnRequestedPublishing: null,
                respawnFeedback: ''
            };
        },
        methods: {
            resetRespawnForm(feedback) {
                this.heavyFieldRequestId++;
                this.heavyFieldBusy = false;
                this.heavyFieldFeedback = '';
                this.heavyAmmoQuota = {};
                this.heavyFieldPoint = 'none';
                this.respawnRequestId++;
                this.respawnBusy = false;
                this.respawnDirty = false;
                this.respawnForm = {};
                this.respawnRequestedPublishing = null;
                this.respawnFeedback = feedback;
            },
            editRespawnStatus() {
                this.respawnDirty = true;
                this.respawnFeedback = '复活状态尚未保存';
            },
            syncInjurySamples(data) {
                this.heavyAmmoQuota = data.heavyAmmoQuota ?? {};
                this.heavyFieldPoint = data.heavyFieldPoint ?? 'none';
                this.robotInjuryPublishing = data.robotInjuryPublishing;
                this.respawnPublishing = data.robotRespawnPublishing;
                if (!this.respawnDirty) {
                    this.respawnForm = fromSample(data.robotRespawnStatuses, this.statusRobotId, this.respawnFields);
                }
                if (!this.robotInjuryDirty) {
                    this.robotInjuryForm = fromSample(data.robotInjuryStats, this.statusRobotId, this.robotInjuryFields);
                }
            },
            setHeavyFieldPoint(event) {
                const point = event.target.value;
                // 显示服务端已提交的值，超时或切席时不能留下未确认的选择。
                event.target.value = this.heavyFieldPoint;
                if (!this.connected || this.heavyFieldBusy || this.injuryFormGeneration == null) {
                    return;
                }
                const requestId = ++this.heavyFieldRequestId;
                this.heavyFieldBusy = true;
                this.heavyFieldFeedback = '正在设置场地条件…';
                const payload = {
                    command: 'set_heavy_field_point',
                    robot_id: this.statusRobotId,
                    expected_generation: this.injuryFormGeneration,
                    point
                };
                socket.timeout(saveTimeoutMs).emit('referee_command', payload, (timeout, reply) => {
                    if (requestId !== this.heavyFieldRequestId) {
                        return;
                    }
                    this.heavyFieldBusy = false;
                    this.heavyFieldFeedback = saveError(timeout, reply) || '场地条件已保存';
                });
            },
            saveRespawnStatus() {
                const { payload, error } = parseSample(this, this.respawnFields, this.respawnForm);
                if (error) {
                    this.respawnFeedback = error;
                    return;
                }
                this.sendRespawnCommand('set_robot_respawn_status', payload);
            },
            sendRespawnCommand(command, payload) {
                if (!this.connected || this.respawnBusy || this.injuryFormGeneration == null) {
                    return;
                }
                this.respawnBusy = true;
                this.respawnFeedback = '正在保存…';
                if (command === 'set_robot_respawn_publishing') {
                    this.respawnRequestedPublishing = payload.enabled;
                }
                // 切换席位或重置时会使旧请求号失效，不能让它解除新请求的等待。
                const requestId = ++this.respawnRequestId;
                socket.timeout(saveTimeoutMs).emit('referee_command', { command, ...payload }, (timeout, reply) => {
                    if (requestId !== this.respawnRequestId) {
                        return;
                    }
                    this.respawnBusy = false;
                    this.respawnRequestedPublishing = null;
                    const error = saveError(timeout, reply);
                    if (error) {
                        this.respawnFeedback = error;
                        return;
                    }
                    acceptRespawn(this, command, payload);
                });
            },
            sendRobotInjuryStat() {
                const { payload, error } = parseSample(this, this.robotInjuryFields, this.robotInjuryForm);
                if (error) {
                    this.robotInjuryFeedback = error;
                    return;
                }
                this.sendInjuryCommand('set_robot_injury_stat', payload);
            },
            sendInjuryCommand(command, payload) {
                if (!this.connected || this.robotInjuryBusy) {
                    return;
                }
                this.robotInjuryBusy = true;
                this.robotInjuryFeedback = '正在保存…';
                const generation = this.injuryFormGeneration;
                socket.timeout(saveTimeoutMs).emit('referee_command', { command, ...payload }, (timeout, reply) => {
                    this.robotInjuryBusy = false;
                    if (generation !== this.injuryFormGeneration) {
                        return;
                    }
                    const error = saveError(timeout, reply);
                    if (error) {
                        this.robotInjuryFeedback = error;
                        return;
                    }
                    if (command === 'set_robot_injury_stat') {
                        this.robotInjuryDirty = false;
                    }
                    const enabled = command === 'set_robot_injury_publishing' ? payload.enabled : this.robotInjuryPublishing;
                    this.robotInjuryFeedback = enabled ? '已保存，有样本时按 1 Hz 发布' : '已保存，伤害统计周期发布已暂停';
                });
            }
        }
    };
};
