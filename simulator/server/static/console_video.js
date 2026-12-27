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

    async function upload(file) {
        const body = new FormData();
        body.append('file', file);
        const response = await fetch('/upload', { method: 'POST', body });
        return response.json();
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
                    const result = await upload(file);
                    if (result.error) {
                        alert('Upload failed: ' + result.error);
                        return;
                    }
                    alert('Upload successful!');
                    input.value = '';
                } catch (error) {
                    console.error('Error:', error);
                    alert('Upload error');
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
