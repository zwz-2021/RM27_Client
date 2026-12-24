window.techCoreMotionStateSampleEditor = function (socket) {
    'use strict';

    // §2.2.22. Applicability depends on match information outside this report.
    const seconds = value => value + ' 秒';
    const spec = {
        id: 'tech-core',
        title: '科技核心运动状态样本',
        seats: [1, 101],
        command: 'set_tech_core_motion_state_sample',
        sampleKey: 'techCoreMotionStateSample',
        generationKey: 'techCoreMotionStateGeneration',
        unsupported: '仅支持本机重装，请在顶部选择红方 1 号或蓝方 101 号。',
        fields: [
            {
                key: 'maximum_difficulty_level', label: '最高可选难度',
                format: value => value >= 1 && value <= 4 ? value + ' 级' : value + ' 未知值',
                note: '只表示可选上限，实际选择的难度另行确认。'
            },
            { key: 'basic_state', label: '核心位置', choices: { 1: '初始位置', 2: '运动中', 3: '已到达对应位姿' } },
            { key: 'putin_state', label: '能量单元放入', choices: { 0: '未放入', 1: '已放入' } },
            { key: 'move_state', label: '能量单元平移', choices: { 0: '未平移', 1: '已平移' } },
            { key: 'rotate_state', label: '能量单元旋转', choices: { 0: '未旋转', 1: '已旋转' } },
            {
                key: 'enemy_core_status', label: '对方核心状态',
                choices: { 0: '当前未在装配', 1: '正在装配非四级', 2: '正在装配四级' },
                note: '仅己方四级装配可用时有效。'
            },
            {
                key: 'remain_time_all', label: '装配总剩余', format: seconds,
                note: '单位为秒。仅己方正在进行四级装配时有效。'
            },
            {
                key: 'remain_time_step', label: '步骤间隔剩余', format: seconds,
                note: '单位为秒。己方正在进行四级装配或处于战亡临时激活缓冲期时有效。'
            }
        ]
    };
    return {
        data() {
            return { techCoreEditor: window.seatSampleEditor(this, socket, spec) };
        }
    };
};
