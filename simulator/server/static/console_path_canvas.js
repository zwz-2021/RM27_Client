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
                this.syncRobotPathPlanFormFromPoints();
                this.robotPathPlanDirty = true;
                this.sendCommand('set_robot_path_preview', {
                    intention: this.clampPathPlanIntention(this.robotPathPlanForm.intention),
                    start_pos_x: Number(this.robotPathPlanForm.start_pos_x),
                    start_pos_y: Number(this.robotPathPlanForm.start_pos_y),
                    offset_x: [...this.robotPathPlanForm.offset_x],
                    offset_y: [...this.robotPathPlanForm.offset_y],
                    sender_id: this.clampPathPlanSenderId(this.robotPathPlanForm.sender_id)
                });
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
            getPathPlanMousePos(evt) {
                const rect = this.pathPlanCanvas.getBoundingClientRect();
                const scaleX = this.pathPlanCanvas.width / rect.width;
                const scaleY = this.pathPlanCanvas.height / rect.height;
                return {
                    x: (evt.clientX - rect.left) * scaleX,
                    y: (evt.clientY - rect.top) * scaleY
                };
            },
            startPathPlanDrag(evt) {
                if (!this.pathPlanCanvas) {
                    return;
                }
                const mouse = this.getPathPlanMousePos(evt);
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
                const mouse = this.getPathPlanMousePos(evt);
                const nextPoint = {
                    x: this.normalizeCanvasCoordinate(mouse.x, this.pathPlanWidth),
                    y: this.normalizeCanvasCoordinate(mouse.y, this.pathPlanHeight)
                };
                this.$set(this.robotPathPlanPoints, this.draggingPathPlanPoint, nextPoint);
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
                const padding = this.pathPlanPadding;
                const field = {
                    x: padding, y: padding,
                    width: canvas.width - padding * 2,
                    height: canvas.height - padding * 2
                };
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
