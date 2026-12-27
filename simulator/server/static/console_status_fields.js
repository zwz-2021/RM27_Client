// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
window.consoleStatusFields = function () {
    const maxUint32 = 0xffffffff;

    function parseField(vm, field, text, optional) {
        const { key, label } = field;
        if (optional && text === '') {
            return { value: null };
        }
        if (field.float) {
            if (key === 'last_projectile_fire_rate' && !vm.validFireRate(text)) {
                return { error: label + '必须是 float32 范围内的非负数，或留空以省略' };
            }
            // 保留浮点原文交给后端校验，避免 JSON 把非有限数变成删除字段的 null。
            return { value: text };
        }
        if (field.boolean) {
            if (text === '0' || text === '1') {
                return { value: text === '1' };
            }
            return { error: label + '选项无效，请重新选择' };
        }
        if (!optional) {
            return { value: field.step ? vm.toStatusFloat(text, 0) : vm.toNonNegativeInt(text) };
        }
        if (vm.validStatusUint32(text)) {
            return { value: Number(text) };
        }
        return { error: `${label}必须是 0～4294967295 的整数，或留空以省略` };
    }

    return {
        methods: {
            validStatusUint32(text) {
                return /^\d+$/.test(text) && Number(text) <= maxUint32;
            },
            toNonNegativeInt(value) {
                const normalized = Number(value);
                if (!Number.isFinite(normalized)) {
                    return 0;
                }
                return Math.max(0, Math.trunc(normalized));
            },
            toStatusFloat(value, fallback = 0) {
                const normalized = Number(value);
                if (!Number.isFinite(normalized)) {
                    return Number(fallback) || 0;
                }
                return normalized;
            },
            validFireRate(text) {
                // 1e-999 在 Number 里已经下溢为零，需要检查原文的有效数字。
                const decimal = /^([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.exec(text);
                if (!decimal) {
                    return false;
                }
                const rate = Math.fround(Number(text));
                return Number.isFinite(rate) && (rate !== 0 || !/[1-9]/.test(decimal[1]));
            },
            float32Value(value) {
                if (typeof value !== 'number') {
                    return value;
                }
                // 显示能还原该 float32 值的最短十进制，最多 9 位有效数字。
                for (let digits = 1; digits <= 9; ++digits) {
                    const rounded = Number(value.toPrecision(digits));
                    if (Math.fround(rounded) === value) {
                        return rounded;
                    }
                }
                return value;
            },
            parseStatusFields(definitions, edits, allOptional = false) {
                const fields = {};
                for (const field of definitions) {
                    if (!(field.key in edits)) {
                        continue;
                    }
                    const parsed = parseField(this, field, edits[field.key], allOptional || field.optional);
                    if (parsed.error) {
                        return { error: parsed.error };
                    }
                    fields[field.key] = parsed.value;
                }
                return { fields };
            }
        }
    };
};
