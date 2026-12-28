// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleBuff = function () {
    function presetFields(type) {
        const durationSec = 30;
        return { buff_type: type, buff_level: 1, buff_max_time: durationSec, buff_left_time: durationSec };
    }

    return {
        data() {
            return {
                buffCommand: {
                    robot_id: 0,
                    buff_type: 1,
                    buff_level: 1,
                    buff_max_time: 30,
                    buff_left_time: 30
                },
                buffPresetOptions: [
                    { buff_type: 1, label: '攻击增益' },
                    { buff_type: 2, label: '防御/易伤增益' },
                    { buff_type: 3, label: '射击热量冷却增益' },
                    { buff_type: 4, label: '底盘功率增益' },
                    { buff_type: 5, label: '回血增益' },
                    { buff_type: 6, label: '可兑换允许发弹量' },
                    { buff_type: 7, label: '地形跨越增益' }
                ],
                buffContext: null,
                isEditingBuffCommand: false
            };
        },
        methods: {
            getBuffTypeName(buffType) {
                const option = this.buffPresetOptions.find((item) => Number(item.buff_type) === Number(buffType));
                return option ? option.label : `类型 ${Number(buffType) || 0}`;
            },
            sendBuff(overrides = {}) {
                const form = { ...this.buffCommand, ...overrides };
                // 防御负值表示易伤，增益值不能与时间字段一起截到零。
                const payload = {
                    ...form,
                    robot_id: Math.max(0, Number(form.robot_id ?? 1)),
                    buff_type: Math.max(0, Number(form.buff_type ?? 0)),
                    buff_level: Number(form.buff_level ?? 1),
                    buff_max_time: Math.max(0, Number(form.buff_max_time ?? 0)),
                    buff_left_time: Math.max(0, Number(form.buff_left_time ?? 0))
                };
                this.buffCommand = { ...payload };
                if (this.buffContext) {
                    this.sendCommand('send_buff', { ...payload, ...this.buffContext });
                }
            },
            sendBuffPreset(buffType) {
                this.sendBuff(presetFields(Number(buffType)));
            }
        }
    };
};
