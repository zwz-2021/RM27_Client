// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consolePathPreview = function () {
    // 四点拖动只用于网页预览。MQTT 的两列 49 项另行校验，不能从预览补齐。
    const previewOffsets = 3;
    const dmPerMeter = 10;
    const defaultSender = 7;
    const minOffsetDm = -128;
    const maxOffsetDm = 127;
    const listOrEmpty = values => Array.isArray(values) ? values : [];

    function boundedInteger(value, minimum, maximum) {
        const number = Math.trunc(Number(value) || 0);
        return Math.max(minimum, Math.min(maximum, number));
    }

    function previewPoints(vm, info) {
        const start = {
            x: vm.clampPathPlanDmX(info.start_pos_x),
            y: vm.clampPathPlanDmY(info.start_pos_y)
        };
        const dx = listOrEmpty(info.offset_x);
        const dy = listOrEmpty(info.offset_y);
        const points = [start];
        // 各偏移均相对同一个起点，不做逐段累加。
        for (let i = 0; i < previewOffsets; ++i) {
            points.push({
                x: start.x + vm.clampPathPlanOffset(dx[i] ?? 0),
                y: start.y + vm.clampPathPlanOffset(dy[i] ?? 0)
            });
        }
        return points;
    }

    function geometryFromPoints(vm, pointsDm) {
        const [start, ...rest] = pointsDm;
        return {
            start_pos_x: start.x,
            start_pos_y: start.y,
            offset_x: rest.map(point => vm.clampPathPlanOffset(point.x - start.x)),
            offset_y: rest.map(point => vm.clampPathPlanOffset(point.y - start.y))
        };
    }

    return {
        data() {
            return {
                robotPathPreview: {
                    intention: 1,
                    start_pos_x: 0,
                    start_pos_y: 0,
                    offset_x: [],
                    offset_y: [],
                    sender_id: 7
                },
                robotPathPlanForm: {
                    intention: 1,
                    start_pos_x: 0,
                    start_pos_y: 0,
                    offset_x: [40, 90, 127],
                    offset_y: [0, 25, 70],
                    sender_id: 7
                },
                isEditingRobotPathPlanForm: false,
                robotPathPlanDirty: false,
                isSyncingRobotPathPlanForm: false,
                robotPathPlanPointsDm: [],
                pathPlanWidth: 280,
                pathPlanHeight: 150,
                pathPlanPadding: 10
            };
        },
        computed: {
            pathPreviewError() {
                const { intention, sender_id } = this.robotPathPlanForm;
                if (![1, 2, 3].includes(intention)) {
                    return '预览意图只能填 1、2 或 3';
                }
                if (!Number.isInteger(sender_id) || sender_id < 1 || sender_id > 4294967295) {
                    return '预览发送者 ID 需要填写 1 到 4294967295 的整数';
                }
                return '';
            },
            robotPathPlanPoints() {
                return this.robotPathPlanPointsDm.map(point => this.pathPlanDmToCanvas(point.x, point.y));
            }
        },
        methods: {
            clampPathPlanIntention(value) {
                const normalized = Math.trunc(Number(value) || 1);
                return Math.max(1, Math.min(3, normalized));
            },
            clampPathPlanSenderId(value) {
                const normalized = Math.trunc(Number(value) || defaultSender);
                return normalized > 0 ? normalized : defaultSender;
            },
            clampPathPlanOffset(value) {
                return boundedInteger(value, minOffsetDm, maxOffsetDm);
            },
            clampPathPlanDmX(value) {
                return boundedInteger(value, 0, mapGeometry.fieldWidth * dmPerMeter);
            },
            clampPathPlanDmY(value) {
                return boundedInteger(value, 0, mapGeometry.fieldHeight * dmPerMeter);
            },
            pathPlanFieldRect() {
                return mapGeometry.fieldRect(this.pathPlanWidth, this.pathPlanHeight, this.pathPlanPadding);
            },
            pathPlanDmToCanvas(dmX, dmY) {
                return mapGeometry.fieldToCanvas(this.clampPathPlanDmX(dmX) / dmPerMeter, this.clampPathPlanDmY(dmY) / dmPerMeter,
                    this.pathPlanFieldRect(), this.blueMapView);
            },
            pathPlanCanvasToDm(canvasX, canvasY) {
                const field = mapGeometry.canvasToField(canvasX, canvasY, this.pathPlanFieldRect(), this.blueMapView);
                return {
                    x: this.clampPathPlanDmX(Math.round(field.x * dmPerMeter)),
                    y: this.clampPathPlanDmY(Math.round(field.y * dmPerMeter))
                };
            },
            hasRobotPathPlanGeometry(info = {}) {
                const startX = Number(info.start_pos_x || 0);
                const startY = Number(info.start_pos_y || 0);
                const offsetX = listOrEmpty(info.offset_x);
                const offsetY = listOrEmpty(info.offset_y);
                return startX !== 0
                    || startY !== 0
                    || offsetX.length !== 0
                    || offsetY.length !== 0;
            },
            buildRobotPathPlanPointsDm(info = {}) {
                if (this.hasRobotPathPlanGeometry(info)) {
                    return previewPoints(this, info);
                }
                return [
                    { x: 20, y: 20 },
                    { x: 60, y: 20 },
                    { x: 110, y: 45 },
                    { x: 147, y: 90 }
                ];
            },
            syncRobotPathPlanFormFromPoints() {
                this.robotPathPlanForm = {
                    ...this.robotPathPlanForm,
                    ...geometryFromPoints(this, this.robotPathPlanPointsDm)
                };
            },
            isRobotPathPlanStateEqual(info = {}) {
                const form = this.robotPathPlanForm;
                const scalarKeys = ['intention', 'sender_id', 'start_pos_x', 'start_pos_y'];
                return scalarKeys.every(key => info[key] === form[key])
                    && ['offset_x', 'offset_y'].every(key => Array.isArray(info[key])
                        && info[key].length === previewOffsets
                        && info[key].every((value, index) => value === form[key][index]));
            },
            syncRobotPathPlanEditorFromInfo(info = {}) {
                this.isSyncingRobotPathPlanForm = true;
                this.robotPathPlanForm = Object.assign({}, this.robotPathPlanForm, {
                    intention: this.clampPathPlanIntention(info.intention ?? 1),
                    sender_id: this.clampPathPlanSenderId(info.sender_id ?? 7)
                });
                this.robotPathPlanPointsDm = this.buildRobotPathPlanPointsDm(info);
                this.syncRobotPathPlanFormFromPoints();
                this.isSyncingRobotPathPlanForm = false;
                this.$nextTick(() => this.drawRobotPathPlanCanvas());
            }
        }
    };
};
