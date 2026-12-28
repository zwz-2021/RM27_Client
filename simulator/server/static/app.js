// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
const mapGeometry = window.MapGeometry;
const radarSample = window.RadarSample;
const mapClickSample = window.MapClickSample;
const pathSample = window.PathSample;

// 顺序与 index.html 一致。编辑器共用一个网页连接，切换面板不重新连接。
const consoleEditors = [
    ['/console_bench.js', window.consoleBench],
    ['/map_click_sample.js', mapClickSample && mapClickSample.editor],
    ['/radar_sample.js', radarSample && radarSample.editor],
    ['/rune_scenario.js', window.runeScenarioEditor],
    ['/performance_sample.js', window.performanceSampleEditor],
    ['/sentry_status_sample.js', window.sentryStatusSampleEditor],
    ['/dart_status_sample.js', window.dartStatusSampleEditor],
    ['/tech_core_motion_state_sample.js', window.techCoreMotionStateSampleEditor],
    ['/path_sample.js', pathSample && pathSample.editor],
    ['/console_session.js', window.consoleSession],
    ['/console_snapshot.js', window.consoleSnapshot],
    ['/console_simulation.js', window.consoleSimulation],
    ['/console_robots.js', window.consoleRobots],
    ['/console_minimap.js', window.consoleMinimap],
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
        root.removeAttribute("v-cloak");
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
    const connection = window.io();
    // 所有编辑器使用同一个快照标识。切换对象时丢弃旧网页已排队的请求。
    const emit = connection.emit;
    connection.emit = function (event, packet, ...rest) {
        if ((event === 'referee_command' || event === 'simulation_control') && packet) {
            return emit.call(this, event, { ...packet, _selection: connection.selection }, ...rest);
        }
        return emit.call(this, event, packet, ...rest);
    };
    return connection;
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
        logs: [],
        logFilters: Object.fromEntries([...logTypes].map(type => [type, true]))
    },
    methods: {
        sendCommand(command, data = {}) {
            if (!socket.connected || !this.connected) {
                this.baseInputError = '控制台未连接，操作未提交';
                return;
            }
            const selection = socket.selection;
            this.baseInputError = '';
            socket.volatile.timeout(5000).emit('referee_command', { command, ...data }, (error, reply) => {
                if (selection !== socket.selection) {
                    return;
                }
                if (error) {
                    this.baseInputError = '操作未确认，请核对最新状态。不会自动重发。';
                    return;
                }
                if (reply?.ok === false) {
                    this.baseInputError = reply.error || '基础输入未应用';
                }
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
            const robotType = window.robotIdentity.typeForId(normalized);
            if (robotType === null) {
                return '未知';
            }
            const role = window.robotIdentity.names[robotType];
            if (normalized >= 100) {
                return `蓝${normalized - 100} ${role}`;
            }
            return `红${normalized} ${role}`;
        },
        formatTime(isoStr) {
            const date = new Date(isoStr);
            return date.toLocaleTimeString();
        }
    },
    watch: {
        blueMapView() {
            this.stopDrag();
            this.drawMinimap();
        }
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
