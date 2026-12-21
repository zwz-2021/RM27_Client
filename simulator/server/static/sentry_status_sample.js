window.sentryStatusSampleEditor = function (socket) {
    'use strict';

    const spec = {
        id: 'sentry',
        title: '哨兵姿态同步样本',
        seats: [6, 106],
        command: 'set_sentry_status_sample',
        sampleKey: 'sentryStatusSample',
        generationKey: 'sentryStatusGeneration',
        unsupported: '仅支持本机指挥席，请在顶部选择红方 6 号或蓝方 106 号。',
        fields: [
            { key: 'posture_id', label: '姿态', choices: { 1: '进攻', 2: '防御', 3: '移动' } },
            { key: 'is_weakened', label: '弱化', boolean: true },
            { key: 'is_powered', label: '强化', boolean: true }
        ]
    };
    return {
        data() {
            return { sentryEditor: window.seatSampleEditor(this, socket, spec) };
        }
    };
};
