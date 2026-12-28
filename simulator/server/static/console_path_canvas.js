// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consolePathCanvas = function () {
    const { line, roundedRect } = window.consoleDrawing;
    const hitRadiusPx = 14;
    const gridStepPx = 32;

    function nearestPoint(points, pointer) {
        let chosen = -1;
        let distancePx = hitRadiusPx;
        points.forEach((point, index) => {
            const distance = Math.hypot(pointer.x - point.x, pointer.y - point.y);
            if (distance < distancePx) {
                distancePx = distance;
                chosen = index;
            }
        });
        return chosen;
    }

    function drawGrid(ctx, canvas, field) {
        ctx.fillStyle = 'rgba(5, 10, 18, 0.18)';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.strokeStyle = 'rgba(162, 184, 223, 0.12)';
        ctx.lineWidth = 1;
        for (let x = field.x; x <= field.x + field.width; x += gridStepPx) {
            line(ctx, x, field.y, x, field.y + field.height);
        }
        for (let y = field.y; y <= field.y + field.height; y += gridStepPx) {
            line(ctx, field.x, y, field.x + field.width, y);
        }
    }

    function drawRoute(ctx, points) {
        ctx.strokeStyle = '#67b3ff';
        ctx.lineWidth = 3;
        ctx.beginPath();
        points.forEach((point, index) => {
            if (index === 0) {
                ctx.moveTo(point.x, point.y);
            } else {
                ctx.lineTo(point.x, point.y);
            }
        });
        ctx.stroke();
    }

    function drawWaypoint(ctx, point, index, isActive) {
        const isStart = index === 0;
        ctx.save();
        ctx.fillStyle = isStart ? '#ffb347' : '#2f7bff';
        ctx.strokeStyle = isActive ? '#ffe082' : '#ffffff';
        ctx.lineWidth = isActive ? 3 : 2;
        ctx.beginPath();
        ctx.arc(point.x, point.y, isStart ? 7 : 6, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        const label = isStart ? '起点' : `P${index}`;
        const pillWidth = isStart ? 34 : 24;
        const pillX = point.x - pillWidth / 2;
        const pillY = point.y - 24;
        ctx.fillStyle = 'rgba(8, 13, 24, 0.92)';
        ctx.strokeStyle = isStart ? 'rgba(255, 179, 71, 0.9)' : 'rgba(103, 179, 255, 0.9)';
        ctx.lineWidth = 1;
        roundedRect(ctx, pillX, pillY, pillWidth, 16, 8);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 10px "Segoe UI"';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(label, point.x, pillY + 8);
        ctx.restore();
    }

    return {
        data() {
            return {
                pathPlanCanvas: null,
                pathPlanCtx: null,
                draggingPathPlanPoint: -1
            };
        },
        methods: {
            markRobotPathPlanDirty() {
                if (!this.isSyncingRobotPathPlanForm) {
                    this.robotPathPlanDirty = true;
                }
            },
            saveRobotPathPreview() {
                if (!this.connected || this.pathPreviewError) {
                    return;
                }
                this.syncRobotPathPlanFormFromPoints();
                this.robotPathPlanDirty = true;
                this.sendCommand('set_robot_path_preview', { ...this.robotPathPlanForm });
            },
            usePathPlanSender(robotId) {
                this.markRobotPathPlanDirty();
                this.robotPathPlanForm.sender_id = this.clampPathPlanSenderId(robotId);
            },
            initPathPlanCanvas() {
                this.pathPlanCanvas = document.getElementById('pathPlanCanvas');
                if (!this.pathPlanCanvas) {
                    return;
                }
                this.pathPlanCtx = this.pathPlanCanvas.getContext('2d');
                this.drawRobotPathPlanCanvas();
            },
            getCanvasMousePos(canvas, evt) {
                return mapGeometry.clientPointToCanvas(evt.clientX, evt.clientY,
                    canvas.getBoundingClientRect(), canvas.width, canvas.height);
            },
            startPathPlanDrag(evt) {
                if (!this.pathPlanCanvas) {
                    return;
                }
                const mouse = this.getCanvasMousePos(this.pathPlanCanvas, evt);
                const hitIndex = nearestPoint(this.robotPathPlanPoints, mouse);
                this.draggingPathPlanPoint = hitIndex;
                if (hitIndex !== -1) {
                    this.markRobotPathPlanDirty();
                    this.isEditingRobotPathPlanForm = true;
                }
            },
            onPathPlanDrag(evt) {
                if (this.draggingPathPlanPoint === -1 || !this.pathPlanCanvas) {
                    return;
                }
                const mouse = this.getCanvasMousePos(this.pathPlanCanvas, evt);
                const points = this.robotPathPlanPointsDm;
                const position = this.pathPlanCanvasToDm(mouse.x, mouse.y);
                // 移起点时反推三段的共同可用范围，预览点与可保存的偏移保持一致。
                for (const axis of ['x', 'y']) {
                    if (this.draggingPathPlanPoint === 0) {
                        for (const point of points.slice(1)) {
                            const offsetDm = this.clampPathPlanOffset(point[axis] - position[axis]);
                            position[axis] = point[axis] - offsetDm;
                        }
                    } else {
                        const start = points[0][axis];
                        position[axis] = start + this.clampPathPlanOffset(position[axis] - start);
                    }
                }
                this.$set(points, this.draggingPathPlanPoint, position);
                this.syncRobotPathPlanFormFromPoints();
                this.drawRobotPathPlanCanvas();
            },
            stopPathPlanDrag() {
                if (this.draggingPathPlanPoint !== -1) {
                    this.syncRobotPathPlanFormFromPoints();
                    this.drawRobotPathPlanCanvas();
                }
                this.draggingPathPlanPoint = -1;
                this.isEditingRobotPathPlanForm = false;
            },
            drawRobotPathPlanCanvas() {
                const ctx = this.pathPlanCtx;
                const canvas = this.pathPlanCanvas;
                if (!ctx || !canvas) {
                    return;
                }
                ctx.clearRect(0, 0, canvas.width, canvas.height);
                const field = this.pathPlanFieldRect();
                this.drawFieldBackground(ctx, field);
                const points = this.robotPathPlanPoints;
                ctx.save();
                drawGrid(ctx, canvas, field);
                drawRoute(ctx, points);
                points.forEach((point, index) => drawWaypoint(ctx, point, index, index === this.draggingPathPlanPoint));
                ctx.restore();
            }
        }
    };
};
