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

    // P-004 固定场地坐标，蓝方只旋转显示。正反换算可复用同一翻转，不在这里裁掉场外点。
    const fieldWidthM = 28;
    const fieldHeightM = 15;

    function fieldRect(widthPx, heightPx, paddingPx = 0) {
        const pixelsPerMeter = Math.min(
            (widthPx - 2 * paddingPx) / fieldWidthM,
            (heightPx - 2 * paddingPx) / fieldHeightM
        );
        const width = fieldWidthM * pixelsPerMeter;
        const height = fieldHeightM * pixelsPerMeter;
        return { x: (widthPx - width) / 2, y: (heightPx - height) / 2, width, height };
    }

    function orientPoint(x, y, blueView) {
        return blueView ? { x: 1 - x, y } : { x, y: 1 - y };
    }

    function fieldToCanvas(xM, yM, rect, blueView) {
        const point = orientPoint(xM / fieldWidthM, yM / fieldHeightM, blueView);
        return { x: rect.x + point.x * rect.width, y: rect.y + point.y * rect.height };
    }

    function canvasToField(xPx, yPx, rect, blueView) {
        const point = orientPoint((xPx - rect.x) / rect.width, (yPx - rect.y) / rect.height, blueView);
        return { x: point.x * fieldWidthM, y: point.y * fieldHeightM };
    }

    function yawToCanvasRadians(yawDeg, blueView) {
        // 报文以正北为零，画布以正右为零。
        const angleDeg = yawDeg % 360 - 90 + (blueView ? 180 : 0);
        return angleDeg * Math.PI / 180;
    }

    const api = {
        fieldWidth: fieldWidthM,
        fieldHeight: fieldHeightM,
        clientPointToCanvas,
        fieldRect,
        fieldToCanvas,
        canvasToField,
        yawToCanvasRadians
    };
    if (typeof module === 'object' && module.exports) {
        module.exports = api;
    }
    root.MapGeometry = api;
}(typeof globalThis !== 'undefined' ? globalThis : this));
