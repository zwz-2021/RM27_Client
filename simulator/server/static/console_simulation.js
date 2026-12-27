// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleSimulation = function (socket) {
    // 这里的秒数只用于服务端确认之前的预览，收到快照后用引擎时间。
    const durationSec = mode => mode === 'full' ? 420 : 90;
    const speedOf = speed => Number(speed) === 2 ? 2 : 1;
    const modeOf = mode => mode === 'full' ? 'full' : 'quick';
    const confirmed = ['idle', 'running', 'paused', 'completed'];
    const manualPause = ['manual_position', 'manual_drag', 'position_override'];
    const eventLimit = 10;
    const pending = {
        start: ['starting', '正在启动赛事演示…'],
        pause: ['pausing', '正在暂停赛事演示…'],
        resume: ['resuming', '正在继续赛事演示…'],
        stop: ['stopping', '正在停止并复位赛事演示…']
    };

    function resetClock(mode, speed) {
        const duration = durationSec(mode);
        return { mode, speed, elapsed: 0, remaining: duration, duration };
    }

    function readClock(source, previous, defaultMode) {
        const fallbackSec = durationSec(source.mode ?? defaultMode);
        const totalSec = Number(source.duration ?? source.duration_sec ?? source.total
            ?? source.total_sec ?? previous.duration ?? fallbackSec);
        const elapsedSec = Number(source.elapsed ?? source.elapsed_sec
            ?? source.elapsed_seconds ?? previous.elapsed ?? 0);
        const inferredSec = Number.isFinite(totalSec) && Number.isFinite(elapsedSec)
            ? totalSec - elapsedSec : previous.remaining ?? fallbackSec;
        const leftSec = Number(source.remaining ?? source.remaining_sec
            ?? source.remaining_seconds ?? source.time_left ?? inferredSec);
        return {
            duration: Number.isFinite(totalSec) && totalSec > 0 ? totalSec : fallbackSec,
            elapsed: Number.isFinite(elapsedSec) ? Math.max(0, elapsedSec) : 0,
            remaining: Number.isFinite(leftSec) ? Math.max(0, leftSec) : 0
        };
    }

    function updateConfig(config, source, status) {
        if (source.features && typeof source.features === 'object') {
            config.features = { ...config.features, ...source.features };
        }
        if (source.mode !== undefined || source.simulation_mode !== undefined) {
            config.mode = status.mode;
        }
        if (source.speed !== undefined || source.playback_speed !== undefined) {
            config.speed = status.speed;
        }
    }

    function updateOverride(vm, source) {
        const { state, elapsed } = vm.simulationStatus;
        if (confirmed.includes(state)) {
            vm.simulationUiMessage = '';
        }
        if (state === 'running' || (state === 'idle' && elapsed === 0)) {
            vm.simulationManualOverride = false;
        } else if (state === 'paused' && manualPause.includes(source.pause_reason ?? source.pauseReason)) {
            vm.simulationManualOverride = true;
        }
    }

    // 保留旧控制台识别的字符串别名和数值状态，显式暂停标志优先于运行标志。
    const stateNames = new Map();
    for (const [name, variants] of Object.entries({
        idle: ['stopped', 'reset', 'ready'],
        running: ['start', 'started', 'active', 'playing', 'run'],
        paused: ['pause'],
        completed: ['complete', 'finish', 'finished', 'ended']
    })) {
        for (const alias of [name, ...variants]) {
            stateNames.set(alias, name);
        }
    }
    for (const [state] of Object.values(pending)) {
        stateNames.set(state, state);
    }

    return {
        data() {
            return {
                simulationConfig: {
                    mode: 'quick',
                    speed: 1,
                    features: {
                        positions: true,
                        hp: true,
                        events: true
                    }
                },
                simulationStatus: {
                    state: 'idle',
                    ...resetClock('quick', 1),
                    message: '选择演示模式后即可一键启动',
                    recentEvents: [],
                    lastFrameAt: ''
                },
                simulationUiMessage: '',
                simulationManualOverride: false
            };
        },
        methods: {
            sendSimulationControl(action) {
                if (!this.connected) {
                    this.simulationUiMessage = '仿真服务未连接，无法发送赛事控制指令';
                    return;
                }
                const { mode, speed, features } = this.simulationConfig;
                const payload = {
                    action,
                    mode: modeOf(mode),
                    speed: speedOf(speed),
                    features: {
                        positions: Boolean(features.positions),
                        hp: Boolean(features.hp),
                        events: Boolean(features.events)
                    }
                };
                if (action === 'configure') {
                    this.simulationUiMessage = '赛事演示配置已更新';
                } else if (Object.prototype.hasOwnProperty.call(pending, action)) {
                    const [state, message] = pending[action];
                    this.simulationUiMessage = message;
                    if (action !== 'pause') {
                        this.simulationManualOverride = false;
                    }
                    const changes = action === 'start'
                        ? { ...resetClock(payload.mode, payload.speed), recentEvents: [] } : {};
                    this.simulationStatus = { ...this.simulationStatus, ...changes, state };
                }
                socket.emit('simulation_control', payload);
            },
            onSimulationConfigChanged() {
                const config = this.simulationConfig;
                config.speed = speedOf(config.speed);
                if (this.simulationIsActive) {
                    this.sendSimulationControl('configure');
                    return;
                }
                this.simulationStatus = { ...this.simulationStatus, ...resetClock(config.mode, config.speed) };
            },
            normalizeSimulationState(value, source = {}) {
                if (source.paused === true || source.is_paused === true) {
                    return 'paused';
                }
                if (source.running === true || source.is_running === true) {
                    return 'running';
                }
                if (Number.isInteger(value) && confirmed[value]) {
                    return confirmed[value];
                }
                const alias = String(value ?? '').trim().toLowerCase();
                return stateNames.get(alias) || this.simulationStatus.state || 'idle';
            },
            applySimulationPayload(payload, isFrame) {
                if (!payload || typeof payload !== 'object') {
                    return;
                }
                const config = this.simulationConfig;
                const previous = this.simulationStatus;
                const source = typeof payload.status === 'object' ? { ...payload, ...payload.status } : payload;
                const state = typeof payload.status === 'string'
                    ? payload.status : source.state ?? source.phase ?? source.engine_state ?? previous.state;
                const events = source.recent_events ?? source.recentEvents ?? source.events;
                this.simulationStatus = {
                    ...previous,
                    ...readClock(source, previous, config.mode),
                    state: this.normalizeSimulationState(state, source),
                    mode: modeOf(source.mode ?? source.simulation_mode ?? previous.mode ?? config.mode),
                    speed: speedOf(source.speed ?? source.playback_speed ?? previous.speed),
                    message: String((source.message ?? source.detail ?? source.reason ?? source.error) || ''),
                    recentEvents: Array.isArray(events)
                        ? events.slice(-eventLimit).map((event, index) => this.normalizeSimulationEvent(event, index))
                        : previous.recentEvents,
                    lastFrameAt: isFrame ? new Date().toISOString() : previous.lastFrameAt
                };
                updateConfig(config, source, this.simulationStatus);
                this.applySimulationRobotFrame(source);
                updateOverride(this, source);
                this.$nextTick(() => this.drawMinimap());
            },
            normalizeSimulationEvent(event, index) {
                if (typeof event === 'string' || typeof event === 'number') {
                    return {
                        key: `event-${index}-${String(event)}`,
                        message: String(event),
                        timeLabel: ''
                    };
                }

                const value = event && typeof event === 'object' ? event : {};
                const message = value.message
                    ?? value.text
                    ?? value.title
                    ?? value.label
                    ?? value.description
                    ?? value.name
                    ?? value.event
                    ?? (value.event_id !== undefined ? `Event ${value.event_id}` : '赛事状态更新');
                const seconds = Number(value.elapsed ?? value.elapsed_sec ?? value.at_sec ?? value.time_sec);
                const timestamp = value.timestamp ?? value.time;
                const time = Number.isFinite(seconds)
                    ? this.formatSimulationTime(seconds)
                    : timestamp ? this.formatSimulationTimestamp(timestamp) : '';
                const timeLabel = time ? `${time} ` : '';
                return {
                    key: String(value.id ?? value.key ?? value.event_id ?? `event-${index}-${message}`),
                    message: String(message),
                    timeLabel
                };
            },
            formatSimulationTime(value) {
                const seconds = Math.max(0, Math.round(Number(value) || 0));
                const minutes = Math.floor(seconds / 60);
                return `${String(minutes).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
            },
            formatSimulationTimestamp(value) {
                const date = new Date(value);
                return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString();
            }
        },
        computed: {
            simulationState() {
                return this.normalizeSimulationState(this.simulationStatus.state, this.simulationStatus);
            },
            simulationIsActive() {
                return ['starting', 'running', 'pausing', 'paused', 'resuming', 'stopping'].includes(this.simulationState);
            },
            simulationCanStop() {
                // 比赛演示完成后仍允许显式停止或重置，使操作者无需先启动下一局
                // 就能恢复初始位置和血量。
                return !['idle', 'stopping'].includes(this.simulationState);
            },
            simulationStateLabel() {
                if (!this.connected) {
                    return '服务未连接';
                }
                const labels = {
                    idle: '等待开始',
                    starting: '正在启动',
                    running: '赛事演示进行中',
                    pausing: '正在暂停',
                    paused: this.simulationManualOverride ? '手动接管 · 已暂停' : '赛事演示已暂停',
                    resuming: '正在继续',
                    stopping: '正在停止并复位',
                    completed: '赛事演示已完成'
                };
                return labels[this.simulationState] || '赛事引擎状态更新中';
            },
            simulationDuration() {
                const value = Number(this.simulationStatus.duration);
                if (Number.isFinite(value) && value > 0) {
                    return value;
                }
                return durationSec(this.simulationConfig.mode);
            },
            simulationRemaining() {
                const value = Number(this.simulationStatus.remaining);
                return Number.isFinite(value)
                    ? Math.max(0, Math.min(this.simulationDuration, value))
                    : Math.max(0, this.simulationDuration - Number(this.simulationStatus.elapsed || 0));
            },
            simulationProgressPercent() {
                const elapsed = Math.max(
                    Number(this.simulationStatus.elapsed) || 0,
                    this.simulationDuration - this.simulationRemaining
                );
                return Math.max(0, Math.min(100, elapsed / this.simulationDuration * 100));
            },
            simulationRecentEvents() {
                return Array.isArray(this.simulationStatus.recentEvents)
                    ? this.simulationStatus.recentEvents
                    : [];
            }
        }
    };
};
