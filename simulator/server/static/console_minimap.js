// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleMinimap = function (socket) {
    const referenceWidthPx = 800;
    const referenceHeightPx = 450;
    const hitRadiusPx = 18;
    const gridColumns = 7;
    const gridRows = 5;
    const markerScale = canvas => Math.max(0.75, Math.min(
        canvas.width / referenceWidthPx,
        canvas.height / referenceHeightPx
    ));

    const { line, roundedRect } = window.consoleDrawing;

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

    const positionTimeoutMs = 5000;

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
                positionGeneration: null,
                poseAngleDrafts: {},
                poseAngleErrors: {},
                poseRequests: {},
                mapPositionError: '',
                dragPreview: null,
                isMapFullscreen: false,
                fullscreenChangeHandler: null,
                windowResizeHandler: null,
                draggingRobot: -1,
                canvas: null,
                ctx: null,
                mapBackground: null
            };
        },
        computed: {
            canEditPositions() {
                return this.connected && this.gameStatusReady && this.positionGeneration != null
                    && this.currentRobotId === this.statusRobotId;
            }
        },
        methods: {
            syncPositions(data) {
                if (this.positionGeneration !== data.positionGeneration) {
                    this.resetPositionEdits();
                    this.positionGeneration = data.positionGeneration ?? null;
                }
                if (Array.isArray(data.positions)) {
                    this.positions = data.positions;
                }
            },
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
            resetPositionEdits() {
                this.stopDrag();
                this.positionGeneration = null;
                this.poseAngleDrafts = {};
                this.poseAngleErrors = {};
                this.poseRequests = {};
                this.mapPositionError = '';
            },
            editPoseAngle(index, text) {
                this.$delete(this.poseRequests, index);
                this.$delete(this.poseAngleErrors, index);
                if (text == null) {
                    this.$delete(this.poseAngleDrafts, index);
                } else {
                    this.$set(this.poseAngleDrafts, index, text);
                }
            },
            savePoseAngle(index) {
                const draft = this.poseAngleDrafts[index];
                if (draft == null) {
                    return;
                }
                const text = draft.trim();
                const digits = /^[+-]?(\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.exec(text);
                const angle = Number(text);
                const sample = Math.fround(angle);
                if (!digits || !Number.isFinite(sample) || (sample === 0 && /[1-9]/.test(digits[1]))) {
                    this.$set(this.poseAngleErrors, index, digits
                        ? '角度太大或太小，无法保存'
                        : '请输入有效的角度，例如 -90 或 0');
                    return;
                }
                this.submitPosition(index, { angle }, error => {
                    if (error) {
                        this.$set(this.poseAngleErrors, index, error);
                    } else {
                        this.editPoseAngle(index, null);
                    }
                });
            },
            submitPosition(index, changes, done) {
                if (!this.canEditPositions || !socket.connected) {
                    done('尚未同步当前席位，请稍后重试');
                    return;
                }
                const key = 'angle' in changes ? index : 'map';
                const request = {};
                this.$set(this.poseRequests, key, request);
                const connection = socket.id;
                // 旧接口的 robot_id 指数组下标，同时带上目标编号、席位和局次校验。
                const payload = {
                    command: 'set_position', robot_id: index, target_robot_id: this.robotIds[index],
                    expected_robot_id: this.statusRobotId, expected_round: this.gameStatus.current_round,
                    expected_generation: this.positionGeneration, ...changes
                };
                socket.volatile.timeout(positionTimeoutMs).emit('referee_command', payload, (error, reply) => {
                    if (connection !== socket.id || this.poseRequests[key] !== request) {
                        return;
                    }
                    this.$delete(this.poseRequests, key);
                    if (error) {
                        done('保存超时，请核对当前位置后重试');
                    } else if (!reply?.ok) {
                        done(reply?.error || '位置未保存');
                    } else {
                        done('');
                    }
                });
            },
            getMinimapRobotVisual(index) {
                const robotId = Number(this.robotIds[index] ?? 0);
                const isBlue = robotId >= 100;
                const isActive = index === this.draggingRobot;
                const roleMap = {
                    1: { icon: 'R', label: '重装' },
                    3: { icon: 'I', label: '步兵' },
                    7: { icon: 'T', label: '哨兵' }
                };
                const roleId = robotId % 100;
                const role = roleMap[roleId === 4 ? 3 : roleId] || { icon: '?', label: '未知' };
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
                const radians = mapGeometry.yawToCanvasRadians(angle, this.blueMapView);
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

            drawFieldBackground(ctx, field) {
                if (!this.mapBackground?.naturalWidth) {
                    return;
                }

                ctx.save();
                if (this.blueMapView) {
                    ctx.translate(field.x + field.width, field.y + field.height);
                    ctx.rotate(Math.PI);
                } else {
                    ctx.translate(field.x, field.y);
                }
                ctx.drawImage(this.mapBackground, 0, 0, field.width, field.height);
                ctx.restore();
            },
            getCanvasMousePos(canvas, event) {
                return mapGeometry.clientPointToCanvas(event.clientX, event.clientY,
                    canvas.getBoundingClientRect(), canvas.width, canvas.height);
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
                const targetWidth = Math.max(1, Math.round(rect.width * pixelRatio));
                const targetHeight = Math.max(1, Math.round(rect.height * pixelRatio));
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
                const field = mapGeometry.fieldRect(w, h);
                const ctx = this.ctx;

                ctx.clearRect(0, 0, w, h);
                this.drawFieldBackground(ctx, field);
                drawGrid(ctx, this.canvas, field);
                this.positions.forEach((pos, index) => {
                    if (!this.isFieldRobot(this.robotIds[index])) return;
                    const location = index === this.draggingRobot && this.dragPreview ? this.dragPreview : pos;
                    if (!Number.isFinite(location.x) || !Number.isFinite(location.y)) {
                        return;
                    }
                    const point = mapGeometry.fieldToCanvas(location.x, location.y, field, this.blueMapView);
                    const robotId = Number(this.robotIds[index] ?? index + 1);
                    const visual = this.getMinimapRobotVisual(index);
                    this.drawMinimapRobot(point.x, point.y, Number(pos.angle || 0), visual, robotId);
                });
            },
            startDrag(evt) {
                if (!this.canEditPositions || !socket.connected) {
                    return;
                }
                this.dragPreview = null;
                const pos = this.getCanvasMousePos(this.canvas, evt);
                const w = this.canvas.width;
                const h = this.canvas.height;
                const field = mapGeometry.fieldRect(w, h);
                const drawingScale = markerScale(this.canvas);

                // 优先选距离最近的标记，等距时选最后绘制的标记。
                this.draggingRobot = -1;
                let nearest = Infinity;
                this.positions.forEach((p, index) => {
                    if (!this.isFieldRobot(this.robotIds[index]) || !Number.isFinite(p.x) || !Number.isFinite(p.y)) {
                        return;
                    }
                    const point = mapGeometry.fieldToCanvas(p.x, p.y, field, this.blueMapView);
                    const dist = Math.hypot(pos.x - point.x, pos.y - point.y);
                    if (dist < hitRadiusPx * drawingScale && dist <= nearest) {
                        nearest = dist;
                        this.draggingRobot = index;
                    }
                });
            },
            onDrag(evt) {
                if (this.draggingRobot === -1) {
                    return;
                }
                const pos = this.getCanvasMousePos(this.canvas, evt);
                const field = mapGeometry.fieldRect(this.canvas.width, this.canvas.height);
                const location = mapGeometry.canvasToField(pos.x, pos.y, field, this.blueMapView);
                if (!Number.isFinite(location.x) || !Number.isFinite(location.y)) {
                    return;
                }
                this.dragPreview = {
                    x: Math.max(0, Math.min(mapGeometry.fieldWidth, location.x)),
                    y: Math.max(0, Math.min(mapGeometry.fieldHeight, location.y))
                };
                this.drawMinimap();
            },
            finishDrag() {
                // 鼠标移动只改预览。只有正常松开才发一次，切席、换局或离开画布时取消。
                const index = this.draggingRobot;
                const pose = this.dragPreview;
                this.stopDrag();
                if (index < 0 || !pose) {
                    return;
                }
                this.submitPosition(index, pose, error => {
                    this.mapPositionError = error;
                    this.drawMinimap();
                });
            },
            stopDrag() {
                this.draggingRobot = -1;
                this.dragPreview = null;
                this.drawMinimap();
            }
        }
    };
};
