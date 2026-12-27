// 距离统一使用画布逻辑像素。只移动编号和引线，机器人落点始终保持投影位置。
const labelGapPx = 3
const pinRadiusPx = 8
const pathPaddingPx = 4
const crossingCostPx = 80
const centreWeight = 0.15

function snap(value, dpr, reversed)
{
    // P-004 两方视角恰好落在半个物理像素时，向同一场地方向取整。
    const direction = reversed ? -1 : 1
    const roundingTolerance = 1e-9
    return direction * Math.round(direction * value * dpr + roundingTolerance) / dpr
}

function reserve(boxes, point, radius)
{
    if (point == null) {
        return
    }
    boxes.push({
        left: point.x - radius, right: point.x + radius,
        top: point.y - radius, bottom: point.y + radius
    })
}

function clamp(value, low, high)
{
    return Math.max(low, Math.min(value, high))
}

function labelBox(x, y, width, height)
{
    return {left: x, right: x + width, top: y, bottom: y + height}
}

// 在 X、Y 和线段法向上都没有分离轴时，路线与扩大后的编号框相交。
function crosses(a, b, centreX, centreY, halfWidth, halfHeight)
{
    const offsetX = centreX - (a.x + b.x) / 2
    const offsetY = centreY - (a.y + b.y) / 2
    const dx = b.x - a.x
    const dy = b.y - a.y
    return Math.abs(offsetX) <= halfWidth + Math.abs(dx) / 2
        && Math.abs(offsetY) <= halfHeight + Math.abs(dy) / 2
        && Math.abs(offsetX * dy - offsetY * dx) <= halfWidth * Math.abs(dy) + halfHeight * Math.abs(dx)
}

// 最小窗口下若局部排不下，且两侧留白完整，则全部编号按落点左右分栏、上下排序。
function useMargins(pins, reserved, width, height, labelHeight, gap)
{
    const count = Math.ceil(pins.length / 2)
    const space = Math.max(...pins.map(pin => pin.w)) + 2 * gap
    const step = labelHeight + gap
    if (height < count * step + gap ||
            reserved.some(box => box.left < space || box.right > width - space)) {
        return
    }

    const sorted = pins.slice().sort((a, b) => a.x - b.x)
    const columns = [sorted.slice(0, count), sorted.slice(count)]
    for (const column of columns) {
        const left = column[0] === sorted[0]
        column.sort((a, b) => a.y - b.y)
        let top = Math.round((height - column.length * step + gap) / 2)
        for (const pin of column) {
            const x = left ? space - gap - pin.w : width - space + gap
            pin.box = labelBox(x, top, pin.w, labelHeight)
            top += step
        }
    }
}

// 仅跨过保留框的上下边界才会出现新的水平空档，按离落点最近的候选行开始。
function visitFreeSpans(pin, boxes, width, height, labelHeight, visit)
{
    const gap = labelGapPx
    const tops = [Math.round(pin.y - labelHeight / 2), gap, height - labelHeight - gap]
    boxes.sort((a, b) => a.left - b.left)
    for (const box of boxes) {
        tops.push(Math.floor(box.top - gap - labelHeight), Math.ceil(box.bottom + gap))
    }
    for (const y of tops) {
        if (y < gap || y + labelHeight + gap > height) {
            continue
        }
        let start = gap
        for (const box of boxes) {
            if (box.bottom + gap <= y || box.top - gap >= y + labelHeight) {
                continue
            }
            visit(start, Math.floor(box.left - gap), y)
            start = Math.max(start, Math.ceil(box.right + gap))
        }
        visit(start, width - gap, y)
    }
}

function candidateCost(pin, path, x, y, labelHeight, bestCost)
{
    const centreX = x + pin.w / 2
    const centreY = y + labelHeight / 2
    const dx = clamp(pin.x, x, x + pin.w) - pin.x
    const dy = clamp(pin.y, y, y + labelHeight) - pin.y
    const distance = Math.hypot(dx, dy) + centreWeight * Math.hypot(centreX - pin.x, centreY - pin.y)
    if (distance >= bestCost) {
        return distance
    }
    // 同一编号即使覆盖多段路线也只计一次代价。
    for (let i = 1; i < path.length; ++i) {
        if (crosses(path[i - 1], path[i], centreX, centreY,
                    pin.w / 2 + pathPaddingPx, labelHeight / 2 + pathPaddingPx)) {
            return distance + crossingCostPx
        }
    }
    return distance
}

function placeLabel(pin, boxes, path, width, height, labelHeight)
{
    const desired = [Math.round(pin.x - pin.w / 2)]
    if (path.length > 0) {
        const offset = pinRadiusPx + labelGapPx
        desired.push(Math.ceil(pin.x + offset), Math.floor(pin.x - offset - pin.w))
    }
    let bestCost = Infinity
    visitFreeSpans(pin, boxes, width, height, labelHeight, (start, end, y) => {
        if (end - start < pin.w) {
            return
        }
        for (const wanted of desired) {
            const x = clamp(wanted, start, end - pin.w)
            const cost = candidateCost(pin, path, x, y, labelHeight, bestCost)
            if (cost < bestCost) {
                bestCost = cost
                pin.box = labelBox(x, y, pin.w, labelHeight)
            }
        }
    })
}

function connectLabel(pin)
{
    if (!pin.box) {
        return // 缩放中的空画布没有可用位置。
    }
    const dx = clamp(pin.x, pin.box.left, pin.box.right) - pin.x
    const dy = clamp(pin.y, pin.box.top, pin.box.bottom) - pin.y
    pin.length = Math.hypot(dx, dy)
    pin.angle = Math.atan2(dy, dx) * 180 / Math.PI
}

// 输入为本次投影新建的落点与保留框，原地填入编号框、引线长度和角度（度）。
function arrange(pins, boxes, path, width, height, labelHeight)
{
    for (const pin of pins) {
        reserve(boxes, pin, pinRadiusPx)
    }
    const reserved = boxes.slice()
    for (const pin of pins) {
        placeLabel(pin, boxes, path, width, height, labelHeight)
        if (pin.box) {
            boxes.push(pin.box)
        }
    }
    if (pins.some(pin => !pin.box)) {
        useMargins(pins, reserved, width, height, labelHeight, labelGapPx)
    }
    for (const pin of pins) {
        connectLabel(pin)
    }
    return pins
}
