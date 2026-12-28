// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
const mapGeometry = window.MapGeometry;
const pathSample = window.PathSample;
const mapClickSample = window.MapClickSample;

const radarSample = window.RadarSample;

// 顺序与 index.html 一致。编辑器共用一个网页连接，切换面板不重新连接。
const consoleEditors = [
    ['/rune_scenario.js', window.runeScenarioEditor],
    ['/performance_sample.js', window.performanceSampleEditor],
    ['/sentry_status_sample.js', window.sentryStatusSampleEditor],
    ['/dart_status_sample.js', window.dartStatusSampleEditor],
    ['/tech_core_motion_state_sample.js', window.techCoreMotionStateSampleEditor],
    ['/map_click_sample.js', mapClickSample && mapClickSample.editor],
    ['/path_sample.js', pathSample && pathSample.editor],
    ['/radar_sample.js', radarSample && radarSample.editor],
    ['/console_session.js', window.consoleSession],
    ['/console_snapshot.js', window.consoleSnapshot],
    ['/console_simulation.js', window.consoleSimulation],
    ['/console_robots.js', window.consoleRobots],
    ['/console_minimap.js', window.consoleMinimap],
    ['/console_path_preview.js', window.consolePathPreview],
    ['/console_path_canvas.js', window.consolePathCanvas],
    ['/console_match.js', window.consoleMatch],
    ['/console_logistics.js', window.consoleLogistics],
    ['/console_structures.js', window.consoleStructures],
    ['/console_events.js', window.consoleEvents],
    ['/console_modules.js', window.consoleModules],
    ['/console_robot_static.js', window.consoleRobotStatic],
    ['/console_status_fields.js', window.consoleStatusFields],
    ['/console_robot_dynamic.js', window.consoleRobotDynamic],
    ['/console_injury.js', window.consoleInjury],
    ['/console_mechanism.js', window.consoleMechanism],
    ['/console_buff.js', window.consoleBuff],
    ['/console_bytes.js', window.consoleBytes],
    ['/console_rune.js', window.consoleRune],
    ['/console_sentry.js', window.consoleSentry],
    ['/console_dart.js', window.consoleDart],
    ['/console_legacy_roles.js', window.consoleLegacyRoles],
    ['/console_video.js', window.consoleVideo],
    ['/console_robot_details.js', window.consoleRobotDetails]
];

function reportMissingScripts(paths) {
    console.error('Missing frontend dependencies', paths);
    window.addEventListener('DOMContentLoaded', () => {
        const root = document.getElementById('app');
        if (!root) {
            return;
        }
        const panel = document.createElement('section');
        panel.className = 'panel';
        const title = document.createElement('h3');
        title.textContent = '前端依赖加载失败';
        const detail = document.createElement('p');
        detail.textContent = '请检查以下脚本是否可访问。' + paths.join('、');
        panel.append(title, detail);
        root.replaceChildren(panel);
    });
}

function connectConsole() {
    const dependencies = [
        ['/vendor/socket.io.min.js', typeof window.io === 'function'],
        ['/vendor/vue.min.js', typeof window.Vue === 'function'],
        ['/map_geometry.js', mapGeometry],
        ['/seat_sample.js', window.seatSampleEditor],
        ['/console_drawing.js', window.consoleDrawing],
        ...consoleEditors
    ];
    const missing = dependencies.filter(([, loaded]) => !loaded).map(([path]) => path);
    if (missing.length) {
        reportMissingScripts(missing);
        return null;
    }
    return window.io();
}

const logTypes = new Set(['info', 'command', 'error', 'video']);
const socket = connectConsole();
const consoleOptions = socket && {
    mixins: consoleEditors.map(([, createEditor]) => createEditor(socket)),
    el: '#app',
    data: {
        connected: false,
        baseInputError: '',
        currentRobotId: 1, // 网页选择
        statusRobotId: 1, // 最近快照确认的席位
        controlValues: {
            red_score: 0,
            blue_score: 0,
            red_economy: 550,
            blue_economy: 550
        },
        isEditingControlValues: false,
        editingRobotPoseIndices: Array(8).fill(false),
        logs: [],
        logFilters: Object.fromEntries([...logTypes].map(type => [type, true])),
        minimapLegend: [
            { team: 'red', role: '重装', robotId: 1, icon: 'R' },
            { team: 'red', role: 'Infantry', robotId: 3, icon: 'I' },
            { team: 'red', role: '空中', robotId: 6, icon: 'S' },
            { team: 'red', role: 'Sentry', robotId: 7, icon: 'T' },
            { team: 'blue', role: '重装', robotId: 101, icon: 'R' },
            { team: 'blue', role: 'Infantry', robotId: 103, icon: 'I' },
            { team: 'blue', role: '空中', robotId: 106, icon: 'S' },
            { team: 'blue', role: 'Sentry', robotId: 107, icon: 'T' }
        ]
    },
    methods: {
        sendCommand(command, data = {}) {
            this.baseInputError = '';
            socket.emit('referee_command', { command, ...data }, reply => {
                if (reply?.ok === false) {
                    this.baseInputError = reply.error || '基础输入未应用';
                }
            });
        },
        startEditRobotPose(index) {
            this.$set(this.editingRobotPoseIndices, index, true);
        },
        finishEditRobotPose(index) {
            this.$set(this.editingRobotPoseIndices, index, false);
        },
        mergePositionsPreservingEdits(incomingPositions) {
            if (!Array.isArray(incomingPositions)) {
                return this.positions;
            }

            return incomingPositions.map((incomingPose, index) => {
                const currentPose = this.positions[index] || { x: 0, y: 0, angle: 0 };
                if (this.editingRobotPoseIndices[index]) {
                    return Object.assign({}, incomingPose, {
                        angle: currentPose.angle
                    });
                }
                return incomingPose;
            });
        },
        parseNumberList(text) {
            return String(text || '')
                .split(',')
                .map(value => Number(String(value).trim()))
                .filter(value => Number.isFinite(value))
                .map(value => Math.trunc(value));
        },
        formatNumberList(values) {
            return Array.isArray(values) ? values.join(', ') : '';
        },
        getRobotLabel(robotId) {
            const normalized = Number(robotId);
            if (normalized >= 100) {
                return `蓝${normalized - 100} ${this.getRobotRole(normalized)}`;
            }
            return `红${normalized} ${this.getRobotRole(normalized)}`;
        },
        getRobotRole(robotId) {
            const roles = { 1: '重装', 2: '保留', 3: '步兵', 4: '步兵', 5: '步兵', 6: '空中', 7: '哨兵',
                8: '飞镖', 9: '雷达', 10: '基地', 11: '前哨' };
            return roles[Number(robotId) % 100] || '未迁移角色';
        },
        formatTime(isoStr) {
            const date = new Date(isoStr);
            return date.toLocaleTimeString();
        }
    },
    watch: {
        blueMapView() {
            this.stopDrag();
            this.stopPathPlanDrag();
            this.drawMinimap();
            this.drawRobotPathPlanCanvas();
        },
        'robotPathPlanForm.intention': 'markRobotPathPlanDirty',
        'robotPathPlanForm.sender_id': 'markRobotPathPlanDirty'
    },
    computed: {
        seatEditors() {
            return [this.performanceEditor, this.sentryEditor, this.dartEditor, this.techCoreEditor];
        },
        blueMapView() {
            return Number(this.currentRobotId) >= 100;
        },
        filteredLogs() {
            // 其余来源的日志没有开关，始终保留。
            return this.logs.filter(log => !logTypes.has(log.type) || this.logFilters[log.type]);
        }
    }
};

if (socket) {
    new window.Vue(consoleOptions);
}
