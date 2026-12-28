// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleBytes = function () {
    return {
        data() {
            return {
                customByteBlockForm: {
                    encoding: 'hex',
                    hex_data: '01 02 03 04',
                    text_data: 'SIM'
                },
                customByteContext: null,
                customByteBlockHex: '',
                isEditingCustomByteBlockForm: false
            };
        },
        methods: {
            sendCustomByteBlock() {
                // 字节内容交给服务端按指定编码解析，保留原文中的前导零。
                if (this.customByteContext) {
                    this.sendCommand('send_custom_byte_block', { ...this.customByteBlockForm, ...this.customByteContext });
                }
            }
        }
    };
};
