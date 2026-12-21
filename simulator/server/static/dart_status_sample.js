window.dartStatusSampleEditor = function (socket) {
    'use strict';

    // §§2.2.29–30. Only the labels are shared with the manual demo.
    const targets = Object.freeze({
        1: '前哨站', 2: '基地固定目标', 3: '基地随机固定目标',
        4: '基地随机移动目标', 5: '基地末端移动目标'
    });
    const gates = Object.freeze({ 0: '关闭', 1: '开启中', 2: '已开启' });
    const spec = {
        id: 'dart',
        title: '飞镖目标与闸门同步样本',
        seats: [6, 106],
        command: 'set_dart_status_sample',
        sampleKey: 'dartStatusSample',
        generationKey: 'dartStatusGeneration',
        unsupported: '仅支持本机指挥席，请在顶部选择红方 6 号或蓝方 106 号。',
        fields: [
            { key: 'target_id', label: '目标', choices: targets },
            { key: 'open', label: '闸门', choices: gates }
        ]
    };
    return {
        data() {
            return {
                dartTargets: targets,
                dartGates: gates,
                dartEditor: window.seatSampleEditor(this, socket, spec)
            };
        }
    };
};
