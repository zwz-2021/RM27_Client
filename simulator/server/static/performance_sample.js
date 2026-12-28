window.performanceSampleEditor = function (socket) {
    'use strict';

    const infantry = [3, 4, 5, 103, 104, 105];
    const commanders = [6, 106];
    const spec = {
        id: 'performance',
        title: robot => commanders.includes(robot) ? '哨兵控制方式同步样本' : '步兵性能同步样本',
        seats: [...infantry, ...commanders],
        command: 'set_performance_sample',
        sampleKey: 'performanceSample',
        generationKey: 'performanceGeneration',
        unsupported: '请选择步兵 3、4、5、103、104、105 或指挥席 6、106。',
        fields: [
            { key: 'shooter', seats: infantry, label: '发射机构', choices: { 1: '冷却优先', 2: '爆发优先' } },
            { key: 'chassis', seats: infantry, label: '底盘性能', choices: { 1: '血量优先', 2: '功率优先' } },
            { key: 'sentry_control', label: '哨兵控制', choices: { 0: '自动', 1: '半自动' } }
        ]
    };
    return {
        data() {
            return { performanceEditor: window.seatSampleEditor(this, socket, spec) };
        }
    };
};
