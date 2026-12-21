window.performanceSampleEditor = function (socket) {
    'use strict';

    const spec = {
        id: 'performance',
        title: '步兵性能同步样本',
        seats: [3, 4, 5, 103, 104, 105],
        command: 'set_performance_sample',
        sampleKey: 'performanceSample',
        generationKey: 'performanceGeneration',
        unsupported: '仅支持步兵，请在顶部选择 3、4、5、103、104 或 105 号。',
        fields: [
            { key: 'shooter', label: '发射机构', choices: { 1: '冷却优先', 2: '爆发优先' } },
            { key: 'chassis', label: '底盘性能', choices: { 1: '血量优先', 2: '功率优先' } },
            { key: 'sentry_control', label: '哨兵控制', choices: { 0: '自动', 1: '半自动' } }
        ]
    };
    return {
        data() {
            return { performanceEditor: window.seatSampleEditor(this, socket, spec) };
        }
    };
};
