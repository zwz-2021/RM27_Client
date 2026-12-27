// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
(function (root) {
    'use strict';

    function finiteNumber(value, fallback = 0) {
        const number = Number(value);
        return Number.isFinite(number) ? number : fallback;
    }

    // 事件来自视口，画布使用自身像素。缩放与高 DPI 下两轴比例可能不同。
    function clientPointToCanvas(clientX, clientY, rect, canvasWidth, canvasHeight) {
        const cssWidth = finiteNumber(rect && rect.width);
        const cssHeight = finiteNumber(rect && rect.height);
        const widthPx = finiteNumber(canvasWidth);
        const heightPx = finiteNumber(canvasHeight);
        if (cssWidth <= 0 || cssHeight <= 0 || widthPx <= 0 || heightPx <= 0) {
            return { x: 0, y: 0 };
        }
        const left = finiteNumber(rect.left);
        const top = finiteNumber(rect.top);
        return {
            x: (finiteNumber(clientX, left) - left) * widthPx / cssWidth,
            y: (finiteNumber(clientY, top) - top) * heightPx / cssHeight
        };
    }

    const api = { clientPointToCanvas };
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    }
    root.MapGeometry = api;
}(typeof globalThis !== 'undefined' ? globalThis : this));
