// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleMinimap = function () {
    const referenceWidthPx = 800;
    const referenceHeightPx = 450;
    const hitRadiusPx = 18;
    const gridColumns = 7;
    const gridRows = 5;
    const markerScale = canvas => Math.max(0.75, Math.min(
        canvas.width / referenceWidthPx,
        canvas.height / referenceHeightPx
    ));

    function line(ctx, x1, y1, x2, y2) {
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
    }

    function drawGrid(ctx, canvas, field) {
        ctx.save();
        ctx.fillStyle = 'rgba(5, 10, 18, 0.18)';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
        ctx.lineWidth = markerScale(canvas);
        for (let i = 0; i <= gridColumns; i++) {
            const x = field.x + i / gridColumns * field.width;
            line(ctx, x, field.y, x, field.y + field.height);
        }
        for (let i = 0; i <= gridRows; i++) {
            const y = field.y + i / gridRows * field.height;
            line(ctx, field.x, y, field.x + field.width, y);
        }
        ctx.restore();
    }

    // 场地以左下角为原点，画布以左上角为原点。绘图和点击始终使用同一次转换。
    function canvasPoint(vm, pose) {
        return {
            x: pose.x / vm.mapWidth * vm.canvas.width,
            y: (1 - pose.y / vm.mapHeight) * vm.canvas.height
        };
    }

    function roundedRect(ctx, left, top, width, height, cornerRadius) {
        const r = Math.min(cornerRadius, width / 2, height / 2);
        ctx.beginPath();
        ctx.moveTo(left + r, top);
        ctx.lineTo(left + width - r, top);
        ctx.quadraticCurveTo(left + width, top, left + width, top + r);
        ctx.lineTo(left + width, top + height - r);
        ctx.quadraticCurveTo(left + width, top + height, left + width - r, top + height);
        ctx.lineTo(left + r, top + height);
        ctx.quadraticCurveTo(left, top + height, left, top + height - r);
        ctx.lineTo(left, top + r);
        ctx.quadraticCurveTo(left, top, left + r, top);
        ctx.closePath();
    }

    function drawMarker(ctx, x, y, visual, scale) {
        const radius = 11 * scale;
        ctx.shadowColor = visual.shadow;
        ctx.shadowBlur = 14 * scale;
        ctx.fillStyle = visual.fill;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, Math.PI * 2);
        ctx.fill();

        ctx.shadowBlur = 0;
        ctx.lineWidth = 2.5 * scale;
        ctx.strokeStyle = visual.ring;
        ctx.beginPath();
        ctx.arc(x, y, radius + 3 * scale, 0, Math.PI * 2);
        ctx.stroke();
    }

    function drawNumber(ctx, x, y, visual, scale, robotId) {
        const idText = String(robotId || 0);
        const pillWidth = Math.max(26, idText.length * 8 + 10) * scale;
        const pillX = x - pillWidth / 2;
        const pillY = y - 29 * scale;
        ctx.fillStyle = visual.labelBg;
        roundedRect(ctx, pillX, pillY, pillWidth, 16 * scale, 8 * scale);
        ctx.fill();
        ctx.strokeStyle = visual.activeStroke;
        ctx.lineWidth = 1 * scale;
        ctx.stroke();

        ctx.fillStyle = '#ffffff';
        ctx.font = `bold ${11 * scale}px "Segoe UI"`;
        ctx.fillText(idText, x, pillY + 8 * scale);
    }

    return {
        data() {
            return {
                isMapFullscreen: false,
                fullscreenChangeHandler: null,
                windowResizeHandler: null,
                draggingRobot: -1,
                canvas: null,
                ctx: null,
                mapWidth: 28.0,
                mapHeight: 15.0
            };
        },
        methods: {
            async toggleMapFullscreen() {
                const stage = document.getElementById('simulationStage');
                if (!stage) {
                    return;
                }

                try {
                    const fullscreenElement = document.fullscreenElement || document.webkitFullscreenElement;
                    if (fullscreenElement === stage) {
                        if (document.exitFullscreen) {
                            await document.exitFullscreen();
                        } else if (document.webkitExitFullscreen) {
                            document.webkitExitFullscreen();
                        }
                    } else if (stage.requestFullscreen) {
                        await stage.requestFullscreen();
                    } else if (stage.webkitRequestFullscreen) {
                        stage.webkitRequestFullscreen();
                    } else {
                        this.simulationUiMessage = '当前浏览器不支持地图全屏功能';
                    }
                } catch (error) {
                    this.simulationUiMessage = `无法切换全屏：${error && error.message ? error.message : '浏览器拒绝了请求'}`;
                }
            },
            syncRobotPose(index) {
                const pose = this.positions[index];
                if (!pose) {
                    return;
                }

                this.sendCommand('set_position', {
                    robot_id: index,
                    x: Number(pose.x),
                    y: Number(pose.y),
                    angle: Number(pose.angle || 0)
                });
            },
            getMinimapRobotVisual(index) {
                const robotId = Number(this.robotIds[index] ?? 0);
                const isBlue = robotId >= 100;
                const isActive = index === this.draggingRobot;
                const roleMap = {
                    1: { icon: 'R', label: '重装' },
                    3: { icon: 'I', label: 'Infantry' },
                    6: { icon: 'A', label: '空中' },
                    7: { icon: 'T', label: 'Sentry' }
                };
                const role = roleMap[robotId % 100] || { icon: 'R', label: 'Robot' };
                return {
                    fill: isBlue ? '#2f7bff' : '#ff4d4d',
                    ring: isBlue ? 'rgba(115, 172, 255, 0.9)' : 'rgba(255, 166, 166, 0.9)',
                    shadow: isBlue ? 'rgba(46, 123, 255, 0.38)' : 'rgba(255, 77, 77, 0.38)',
                    labelBg: isBlue ? 'rgba(18, 49, 110, 0.92)' : 'rgba(96, 18, 18, 0.92)',
                    activeStroke: isActive ? '#ffe082' : 'rgba(255,255,255,0.75)',
                    icon: role.icon,
                    label: role.label
                };
            },
            drawMinimapRobot(x, y, angle, visual, robotId) {
                const ctx = this.ctx;
                if (!ctx) {
                    return;
                }

                const scale = markerScale(this.canvas);
                ctx.save();
                drawMarker(ctx, x, y, visual, scale);
                const radians = (Number(angle || 0) - 90) * Math.PI / 180;
                const noseX = x + Math.cos(radians) * 18 * scale;
                const noseY = y + Math.sin(radians) * 18 * scale;
                ctx.strokeStyle = visual.activeStroke;
                ctx.lineWidth = 3 * scale;
                line(ctx, x, y, noseX, noseY);

                ctx.fillStyle = '#ffffff';
                ctx.font = `bold ${10 * scale}px "Segoe UI"`;
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(visual.icon, x, y + 0.5);

                drawNumber(ctx, x, y, visual, scale, robotId);
                ctx.restore();
            },

            initCanvas() {
                this.canvas = document.getElementById('minimapCanvas');
                if (!this.canvas) {
                    return;
                }
                this.ctx = this.canvas.getContext('2d');
                this.resizeMinimapCanvas();
            },
            resizeMinimapCanvas() {
                if (!this.canvas || !this.ctx) {
                    return;
                }

                const rect = this.canvas.getBoundingClientRect();
                if (rect.width <= 0 || rect.height <= 0) {
                    return;
                }
                const pixelRatio = Math.max(1, Math.min(2, Number(window.devicePixelRatio) || 1));
                const targetWidth = Math.max(referenceWidthPx, Math.round(rect.width * pixelRatio));
                const targetHeight = Math.max(referenceHeightPx, Math.round(rect.height * pixelRatio));
                if (this.canvas.width !== targetWidth || this.canvas.height !== targetHeight) {
                    this.canvas.width = targetWidth;
                    this.canvas.height = targetHeight;
                }
                this.drawMinimap();
            },
            drawMinimap() {
                if (!this.ctx) {
                    return;
                }
                const w = this.canvas.width;
                const h = this.canvas.height;
                const ctx = this.ctx;

                ctx.clearRect(0, 0, w, h);
                drawGrid(ctx, this.canvas, { x: 0, y: 0, width: w, height: h });
                this.positions.forEach((pos, index) => {
                    const { x, y } = canvasPoint(this, pos);
                    const robotId = Number(this.robotIds[index] ?? index + 1);
                    const visual = this.getMinimapRobotVisual(index);
                    this.drawMinimapRobot(x, y, Number(pos.angle || 0), visual, robotId);
                });
            },
            getMousePos(evt) {
                const rect = this.canvas.getBoundingClientRect();
                return mapGeometry.clientPointToCanvas(
                    evt.clientX,
                    evt.clientY,
                    rect,
                    this.canvas.width,
                    this.canvas.height
                );
            },
            startDrag(evt) {
                const pointer = this.getMousePos(evt);
                const radiusPx = hitRadiusPx * markerScale(this.canvas);
                this.draggingRobot = -1;
                // 后绘制的标记覆盖先绘制的标记。
                this.positions.forEach((pose, index) => {
                    const point = canvasPoint(this, pose);
                    if (Math.hypot(pointer.x - point.x, pointer.y - point.y) < radiusPx) {
                        this.draggingRobot = index;
                    }
                });
                if (this.draggingRobot !== -1 && this.simulationState === 'running') {
                    this.simulationManualOverride = true;
                }
            },
            onDrag(evt) {
                const index = this.draggingRobot;
                if (index === -1) {
                    return;
                }
                const pointer = this.getMousePos(evt);
                const x = pointer.x / this.canvas.width * this.mapWidth;
                const y = (1 - pointer.y / this.canvas.height) * this.mapHeight;
                this.positions[index].x = Math.max(0, Math.min(this.mapWidth, x));
                this.positions[index].y = Math.max(0, Math.min(this.mapHeight, y));
                this.drawMinimap();
                this.syncRobotPose(index);
            },
            stopDrag() {
                this.draggingRobot = -1;
            }
        }
    };
};
