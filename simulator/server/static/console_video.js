// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleVideo = function () {
    // 共用文件列表，图传和工业相机分别选择源、接收状态并控制播放。
    const videoChannel = { select: 'set_video', control: 'video_control' };
    const cameraChannel = { select: 'set_industrial_video', control: 'industrial_camera_control' };

    function initialStatus() {
        return { is_streaming: false, paused: false, current_video: '', frame_id: 0 };
    }

    function chooseFile(vm, channel, filename) {
        if (filename) {
            vm.sendCommand(channel.select, { filename });
        }
    }

    function uploadError(result) {
        // 上传路由保留旧版 error，FastAPI 参数校验还可能返回多条 detail。
        const detail = result?.error || result?.detail;
        if (Array.isArray(detail)) {
            return detail.map(item => item?.msg).filter(Boolean).join('，');
        }
        return typeof detail === 'string' ? detail : '';
    }

    async function upload(file) {
        const body = new FormData();
        body.append('file', file);
        const response = await fetch('/upload', { method: 'POST', body });
        const result = await response.json().catch(() => null);
        const reason = uploadError(result);
        const status = 'HTTP ' + response.status;
        if (!response.ok) {
            throw new Error(reason ? status + ' · ' + reason : status);
        }
        if (reason || typeof result?.info !== 'string' || !result.info.trim()) {
            throw new Error(reason || '服务器未返回视频保存结果');
        }
    }

    return {
        data() {
            return {
                videos: [],
                selectedVideo: '',
                customVideoUrl: '',
                videoStatus: { ...initialStatus(), error: '' },
                selectedIndustrialVideo: '',
                industrialCameraStatus: initialStatus()
            };
        },
        methods: {
            setVideo() {
                chooseFile(this, videoChannel, this.selectedVideo);
            },
            setIndustrialVideo() {
                chooseFile(this, cameraChannel, this.selectedIndustrialVideo);
            },
            setCustomVideo() {
                if (this.customVideoUrl) {
                    this.sendCommand('set_custom_url', { url: this.customVideoUrl });
                }
            },
            async uploadVideo() {
                const input = this.$refs.fileInput;
                const file = input.files[0];
                if (!file) {
                    return;
                }
                try {
                    await upload(file);
                    // 上传期间允许选择其他文件，不清空后选的文件。
                    if (input.files[0] === file) {
                        input.value = '';
                    }
                    alert('视频上传成功');
                } catch (error) {
                    alert('视频上传失败 · ' + (error.message || '请检查模拟器连接'));
                }
            },
            startStreaming() {
                this.sendCommand(videoChannel.control, { action: 'start' });
            },
            stopStreaming() {
                this.sendCommand(videoChannel.control, { action: 'stop' });
            },
            pauseStreaming() {
                this.sendCommand(videoChannel.control, { action: 'pause' });
            },
            resumeStreaming() {
                this.sendCommand(videoChannel.control, { action: 'resume' });
            },
            startIndustrialCamera() {
                this.sendCommand(cameraChannel.control, { action: 'start' });
            },
            stopIndustrialCamera() {
                this.sendCommand(cameraChannel.control, { action: 'stop' });
            },
            pauseIndustrialCamera() {
                this.sendCommand(cameraChannel.control, { action: 'pause' });
            },
            resumeIndustrialCamera() {
                this.sendCommand(cameraChannel.control, { action: 'resume' });
            }
        }
    };
};
