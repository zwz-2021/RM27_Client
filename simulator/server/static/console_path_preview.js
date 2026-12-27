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

    function previewSignature(vm, form) {
        const column = values => listOrEmpty(values).slice(0, previewOffsets)
            .map(value => vm.clampPathPlanOffset(value)).join(',');
        return [
            vm.clampPathPlanIntention(form.intention),
            vm.clampPathPlanSenderId(form.sender_id),
            vm.clampPathPlanDmX(form.start_pos_x),
            vm.clampPathPlanDmY(form.start_pos_y),
            column(form.offset_x),
            column(form.offset_y)
        ];
    }

    return {
        data() {
            return {
                robotPathPlanInfo: {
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
                    offset_x: [48, 92, 136],
                    offset_y: [0, 24, 58],
                    sender_id: 7
                },
                robotPathPlanPoints: [
                    { x: 56, y: 88 },
                    { x: 104, y: 88 },
                    { x: 148, y: 112 },
                    { x: 192, y: 146 }
                ],
                isEditingRobotPathPlanForm: false,
                robotPathPlanDirty: false,
                isSyncingRobotPathPlanForm: false,
                pathPlanWidth: 280,
                pathPlanHeight: 150,
                pathPlanPadding: 10
            };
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
            getPathPlanBoundsDm() {
                return {
                    width: Math.max(1, Math.round(Number(this.mapWidth || 28) * dmPerMeter)),
                    height: Math.max(1, Math.round(Number(this.mapHeight || 15) * dmPerMeter))
                };
            },
            normalizeCanvasCoordinate(value, maxValue) {
                const normalized = Math.trunc(Number(value) || 0);
                return Math.max(this.pathPlanPadding, Math.min(maxValue - this.pathPlanPadding, normalized));
            },
            clampPathPlanDmX(value) {
                const bounds = this.getPathPlanBoundsDm();
                return boundedInteger(value, 0, bounds.width);
            },
            clampPathPlanDmY(value) {
                const bounds = this.getPathPlanBoundsDm();
                return boundedInteger(value, 0, bounds.height);
            },
            pathPlanDmToCanvas(dmX, dmY) {
                const bounds = this.getPathPlanBoundsDm();
                const drawableWidth = this.pathPlanWidth - this.pathPlanPadding * 2;
                const drawableHeight = this.pathPlanHeight - this.pathPlanPadding * 2;
                return {
                    x: this.pathPlanPadding + (this.clampPathPlanDmX(dmX) / bounds.width) * drawableWidth,
                    y: this.pathPlanPadding + (1 - this.clampPathPlanDmY(dmY) / bounds.height) * drawableHeight
                };
            },
            pathPlanCanvasToDm(canvasX, canvasY) {
                const bounds = this.getPathPlanBoundsDm();
                const drawableWidth = this.pathPlanWidth - this.pathPlanPadding * 2;
                const drawableHeight = this.pathPlanHeight - this.pathPlanPadding * 2;
                const normalizedX = (this.normalizeCanvasCoordinate(canvasX, this.pathPlanWidth) - this.pathPlanPadding) / drawableWidth;
                const normalizedY = (this.normalizeCanvasCoordinate(canvasY, this.pathPlanHeight) - this.pathPlanPadding) / drawableHeight;
                return {
                    x: this.clampPathPlanDmX(Math.round(normalizedX * bounds.width)),
                    y: this.clampPathPlanDmY(Math.round((1 - normalizedY) * bounds.height))
                };
            },
            hasRobotPathPlanGeometry(info = {}) {
                const startX = Number(info.start_pos_x || 0);
                const startY = Number(info.start_pos_y || 0);
                const offsetX = listOrEmpty(info.offset_x);
                const offsetY = listOrEmpty(info.offset_y);
                return startX !== 0
                    || startY !== 0
                    || offsetX.some(value => Number(value || 0) !== 0)
                    || offsetY.some(value => Number(value || 0) !== 0);
            },
            getDefaultRobotPathPlanPoints() {
                const defaultPointsDm = [
                    { x: 20, y: 20 },
                    { x: 60, y: 20 },
                    { x: 110, y: 45 },
                    { x: 160, y: 90 }
                ];
                return defaultPointsDm.map(point => this.pathPlanDmToCanvas(point.x, point.y));
            },
            buildRobotPathPlanPoints(info = {}) {
                if (!this.hasRobotPathPlanGeometry(info)) {
                    return this.getDefaultRobotPathPlanPoints();
                }
                return previewPoints(this, info).map(point => this.pathPlanDmToCanvas(point.x, point.y));
            },
            syncRobotPathPlanFormFromPoints() {
                const points = listOrEmpty(this.robotPathPlanPoints).slice(0, previewOffsets + 1)
                    .map(point => ({
                        x: this.normalizeCanvasCoordinate(point.x, this.pathPlanWidth),
                        y: this.normalizeCanvasCoordinate(point.y, this.pathPlanHeight)
                    }));
                if (points.length < previewOffsets + 1) {
                    points.push(...this.getDefaultRobotPathPlanPoints().slice(points.length));
                }
                this.robotPathPlanPoints = points;
                const pointsDm = points.map(point => this.pathPlanCanvasToDm(point.x, point.y));
                const form = this.robotPathPlanForm;
                this.robotPathPlanForm = {
                    ...form,
                    intention: this.clampPathPlanIntention(form.intention),
                    sender_id: this.clampPathPlanSenderId(form.sender_id),
                    ...geometryFromPoints(this, pointsDm)
                };
            },
            isRobotPathPlanStateEqual(info = {}) {
                const current = previewSignature(this, this.robotPathPlanForm);
                return previewSignature(this, info).every((value, index) => value === current[index]);
            },
            syncRobotPathPlanEditorFromInfo(info = {}) {
                this.isSyncingRobotPathPlanForm = true;
                this.robotPathPlanForm = Object.assign({}, this.robotPathPlanForm, {
                    intention: this.clampPathPlanIntention(info.intention ?? 1),
                    sender_id: this.clampPathPlanSenderId(info.sender_id ?? 7)
                });
                this.robotPathPlanPoints = this.buildRobotPathPlanPoints(info);
                this.syncRobotPathPlanFormFromPoints();
                this.isSyncingRobotPathPlanForm = false;
                this.$nextTick(() => this.drawRobotPathPlanCanvas());
            }
        }
    };
};
