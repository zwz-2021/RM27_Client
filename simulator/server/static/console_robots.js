// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleRobots = function () {
    // 场地数组保留服务端下标。血量、地图和雷达只使用每队 1、3、4、7 号。
    const redIds = [1, 3, 4, 5, 6, 7];
    const blueIds = [101, 103, 104, 105, 106, 107];
    const roster = [...redIds, ...blueIds];
    const previewHp = 600;
    const ratioPercent = (current, maximum) => maximum > 0
        ? Math.max(0, Math.min(100, current / maximum * 100)) : 0;

    function initialPosition(index) {
        const isRed = index < redIds.length;
        return {
            x: 2 + (index % redIds.length) * 2,
            y: isRed ? 2 : 10,
            angle: isRed ? 0 : 180
        };
    }

    function robotIndex(ids, robot, key, isList) {
        const id = Number(robot.robot_id ?? robot.robotId ?? robot.id ?? key);
        let index = ids.findIndex(value => Number(value) === id);
        if (index < 0 && Number.isInteger(Number(robot.index))) {
            index = Number(robot.index);
        }
        // 旧数组帧没有编号时才回退到原位置，字典键不作为数组下标。
        return index < 0 && isList ? Number(key) : index;
    }

    function readPosition(robot, previous) {
        const pose = robot.position && typeof robot.position === 'object'
            ? robot.position : robot.pose && typeof robot.pose === 'object' ? robot.pose : robot;
        const x = Number(pose.x ?? pose.position_x ?? pose.pos_x);
        const y = Number(pose.y ?? pose.position_y ?? pose.pos_y);
        if (!Number.isFinite(x) || !Number.isFinite(y)) {
            return null;
        }
        const angle = Number(pose.angle ?? pose.yaw ?? pose.heading);
        return { ...previous, x, y, z: pose.z, angle: Number.isFinite(angle) ? angle : Number(previous?.angle || 0) };
    }

    function updateHealth(status, index, robot) {
        const hp = Number(robot.hp ?? robot.health ?? robot.current_hp ?? robot.current_health);
        const limit = Number(robot.max_hp ?? robot.maximum_hp ?? robot.max_health);
        const hasHp = Number.isFinite(hp);
        const hasLimit = Number.isFinite(limit) && limit > 0;
        if (hasHp) {
            status.robot_health[index] = Math.max(0, hp);
        }
        if (hasLimit) {
            status.robot_max_hp[index] = limit;
        }
        return hasHp || hasLimit;
    }

    function healthCopy(values, count, value) {
        return Array.isArray(values) ? values.slice() : Array(count).fill(value);
    }

    return {
        data() {
            return {
                robotIds: roster.slice(),
                positions: roster.map((_, index) => initialPosition(index)),
                globalUnitStatus: {
                    robot_health: Array(roster.length).fill(previewHp),
                    robot_max_hp: Array(roster.length).fill(previewHp),
                    robot_bullets: Array(roster.length).fill(0),
                    robot_fire_rate: Array(roster.length).fill(0),
                    robot_level: Array(roster.length).fill(1),
                    robot_heat: Array(roster.length).fill(0),
                    robot_power: Array(roster.length).fill(0),
                    base_max_health: null,
                    red_base_health: null,
                    blue_base_health: null,
                    outpost_max_health: null,
                    red_outpost_health: null,
                    blue_outpost_health: null,
                    red_base_status: null,
                    blue_base_status: null,
                }
            };
        },
        methods: {
            applySimulationRobotFrame(source) {
                if (Array.isArray(source.positions)) {
                    this.positions = source.positions;
                }
                const robots = source.robots ?? source.robot_states ?? source.robotStates;
                if (!robots || typeof robots !== 'object') {
                    return;
                }
                const count = this.robotIds.length;
                const positions = this.positions.map(pose => ({ ...pose }));
                const health = {
                    robot_health: healthCopy(this.globalUnitStatus.robot_health, count, 0),
                    robot_max_hp: healthCopy(this.globalUnitStatus.robot_max_hp, count, previewHp)
                };
                let positionChanged = false;
                let healthChanged = false;
                for (const [key, robot] of Object.entries(robots)) {
                    if (!robot || typeof robot !== 'object') {
                        continue;
                    }
                    const index = robotIndex(this.robotIds, robot, key, Array.isArray(robots));
                    if (index < 0 || index >= count) {
                        continue;
                    }
                    const pose = readPosition(robot, positions[index]);
                    if (pose) {
                        positions[index] = pose;
                        positionChanged = true;
                    }
                    if (updateHealth(health, index, robot)) {
                        healthChanged = true;
                    }
                }
                if (positionChanged) {
                    this.positions = positions;
                }
                if (healthChanged) {
                    this.globalUnitStatus = { ...this.globalUnitStatus, ...health };
                }
            },
            isFieldRobot(id) {
                return [1, 3, 4, 7].includes(Number(id) % 100);
            },
            getTeamRobotIds(team) {
                return (team === 'blue' ? blueIds : redIds).filter(this.isFieldRobot);
            },
            getTeamRobotCards(team) {
                return this.getTeamRobotIds(team)
                    .map(robotId => ({ robotId, index: this.robotIds.indexOf(robotId) }))
                    .filter(card => card.index >= 0);
            },
            getRobotMaxHp(index) {
                return Number(this.globalUnitStatus.robot_max_hp?.[index] ?? previewHp);
            },
            robotHpPercent(index) {
                return ratioPercent(this.globalUnitStatus.robot_health[index] || 0, this.getRobotMaxHp(index));
            },
            buildTeamHpSummary(team) {
                const robots = this.getTeamRobotIds(team).map(id => {
                    const index = this.robotIds.findIndex(value => Number(value) === id);
                    const current = index >= 0 ? Number(this.globalUnitStatus.robot_health[index] ?? 0) : 0;
                    const maximum = index >= 0 ? Math.max(1, this.getRobotMaxHp(index)) : previewHp;
                    return {
                        id,
                        current: Math.max(0, Math.round(current)),
                        maximum: Math.round(maximum),
                        percent: ratioPercent(current, maximum)
                    };
                });
                const current = robots.reduce((sum, robot) => sum + robot.current, 0);
                const maximum = robots.reduce((sum, robot) => sum + robot.maximum, 0);
                return { robots, current, maximum, percent: ratioPercent(current, maximum) };
            }
        },
        computed: {
            redTeamHpSummary() {
                return this.buildTeamHpSummary('red');
            },
            blueTeamHpSummary() {
                return this.buildTeamHpSummary('blue');
            }
        }
    };
};
