# -*- coding: utf-8 -*-
"""切「虎头帽」那张表（Pastel Chibi Tiger Hat Emote Sheet）。

这张表的排版：
- 白底、无透明通道，外圈有淡蓝描边 -> 先内缩
- 左边一张很大的立绘（不是姿势）-> 面积最大的连通块整体丢掉
- 右边四条图例面板（表情·特效 / 其他动作 / 道具 / 特殊形态）-> 按 x 排除
- 每格下面一个蓝色圆角标签，但有两三个标签和图重叠、检测不到
  -> 标签只用来定「行」，列靠行内列投影的空隙切，块数不够再按最深的谷切
- 第 4 行「偷看」右边有一条竖直的淡蓝分隔条 -> 按饱和度排除

输出的画布和另外两套一致（286x280，底部对齐），方便运行时直接换。
"""
import json
import os
import sys

import cv2
import numpy as np

SHEET = sys.argv[1] if len(sys.argv) > 1 else \
    r"D:\Downloads\Pastel Chibi Tiger Hat Emote Sheet.png"
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "assets", "poses_tiger")

INSET = 5
LEGEND_X = 1315        # 右边图例面板从这个 x 开始
HERO_X, HERO_Y = 418, 372   # 左上那张大立绘的范围（先按矩形挖掉，比按面积判断稳）
TARGET_H = 236         # 角色内容高（和表情版接近）
CANVAS_W, CANVAS_H = 286, 280

# 每行的名字（从左到右，数量必须和这一行的格子数一致）
NAMES = [
    ["idle", "happy", "happy2", "laugh", "surprised"],
    ["angry", "mumble", "shy", "scared", "nervous"],
    ["sleep", "doze", "tired", "think", "serious", "speechless"],
    ["smug", "tsundere", "excited", "peek_out", "peek", "hide", "box"],
    ["sit", "stand", "walk", "run", "jump", "wave", "phone", "plush"],
]
# 第 5 行是全身小图，头比半身像小一半，混着用会像人物突然缩小 -> 不要
SKIP_ROWS = {4}
LABELS = [
    ["默认", "开心", "超开心", "大笑", "惊讶"],
    ["生气", "嘟囔", "害羞", "惊吓", "紧张"],
    ["睡觉", "打瞌睡", "疲惫", "思考", "认真", "无语"],
    ["得意", "傲娇", "兴奋", "偷看", "探头", "躲藏", "趴着"],
    ["坐着", "站立", "走路", "跑步", "跳跃", "挥手", "看手机", "玩玩具"],
]


def foreground(rgb, thresh=248):
    """抠前景：近白 + 连着图边的那一坨 = 背景。

    这张表背景是 251~253，头发高光是 246 左右，所以阈值卡 248。
    不能用四角泛洪：表本身有一圈淡蓝描边，把种子点堵死了。
    改成「近白连通块碰到图边就算背景」，另外把贴在边缘的描边也清掉。
    """
    g = cv2.cvtColor(rgb, cv2.COLOR_BGR2GRAY)
    near = (g >= thresh).astype(np.uint8)
    h, w = g.shape
    n, lab, st, cent = cv2.connectedComponentsWithStats(near, 8)
    bg = np.zeros_like(near)
    for i in range(1, n):
        x, y, ww, hh, area = st[i]
        touch = x <= 1 or y <= 1 or x + ww >= w - 1 or y + hh >= h - 1
        if touch:
            bg[lab == i] = 1
    fg = (1 - bg).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg[:2, :] = 0
    fg[-2:, :] = 0
    fg[:, :2] = 0
    fg[:, -2:] = 0
    return fg


def find_labels(rgb):
    b = rgb[:, :, 0].astype(int)
    g = rgb[:, :, 1].astype(int)
    r = rgb[:, :, 2].astype(int)
    m = ((r < 150) & (b > 170) & (g > 90) & (g < 200) & (b - r > 55)).astype(np.uint8)
    n, lab, st, cent = cv2.connectedComponentsWithStats(m, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < 700 or x > LEGEND_X or w < 35 or w > 150 or h < 18 or h > 46:
            continue
        out.append((x, y, w, h))
    return out


def group_rows(boxes, gap=40):
    boxes = sorted(boxes, key=lambda t: t[1])
    rows, cur = [], [boxes[0]]
    for b in boxes[1:]:
        if b[1] - cur[-1][1] <= gap:
            cur.append(b)
        else:
            rows.append(sorted(cur, key=lambda t: t[0]))
            cur = [b]
    rows.append(sorted(cur, key=lambda t: t[0]))
    return rows


def cell_bounds(row, n, xmax, colp):
    """先按标签中心算「理论分界」，再吸附到附近列投影最浅的位置。

    标签不一定正对角色（有几行的角色明显偏左/偏右），所以只把标签当参考，
    真正的刀口落在两个角色之间的空隙上。吸附范围限制在格宽的 ±35%，
    免得吸到隔壁格子内部去。
    """
    centers = sorted(x + w / 2.0 for x, y, w, h in row)
    if len(centers) > 1:
        step = float(np.median(np.diff(centers)))
    else:
        step = xmax / float(n)
    while len(centers) < n:
        centers.append(centers[-1] + step)
    centers = centers[:n]

    edges = [0]
    for i in range(n - 1):
        base = (centers[i] + centers[i + 1]) / 2.0
        span = step * 0.35
        lo = max(2, int(base - span))
        hi = min(xmax - 3, int(base + span))
        edges.append(lo + int(np.argmin(colp[lo:hi])) if hi > lo else int(base))
    edges.append(xmax)
    edges = sorted(set(edges))
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]


def keep_main(fg, rgb=None):
    """一格只留主角：主块 + 贴着主块的装饰（泪珠、星星、省略号）。

    切格是按标签中点分的，边界难免蹭到隔壁：隔壁那块通常贴在格子左右边上，
    或者横向落在主块范围之外 —— 这两种直接剔掉。那条淡蓝分隔条又细又高、
    颜色很淡，按颜色单独认。
    """
    n, lab, st, cent = cv2.connectedComponentsWithStats(fg, 8)
    if n <= 1:
        return fg
    main = max(range(1, n), key=lambda i: st[i][4])
    area = st[main][4]
    mx0, mx1 = st[main][0], st[main][0] + st[main][2]
    mm = (lab == main).astype(np.uint8)
    dt = cv2.distanceTransform(1 - mm, cv2.DIST_L2, 5)
    W, H = fg.shape[1], fg.shape[0]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_BGR2HSV) if rgb is not None else None
    out = fg.copy()
    for i in range(1, n):
        if i == main:
            continue
        x, y, w, h, a = st[i]
        x0, x1 = x, x + w
        cx = cent[i][0]
        if x1 <= mx0 or x0 >= mx1:            # 横向完全在主块之外：隔壁的
            out[lab == i] = 0
            continue
        if x0 <= 5 or x1 >= W - 5:            # 贴着格子左右边：隔壁蹭进来的
            out[lab == i] = 0
            continue
        if cx < mx0 or cx > mx1:              # 中心落在主块范围外
            out[lab == i] = 0
            continue
        if hsv is not None and w <= 40 and h >= H * 0.45:
            m = lab == i
            if float(np.median(hsv[:, :, 1][m])) < 70 and \
                    float(np.median(hsv[:, :, 2][m])) > 205:
                out[m] = 0                    # 淡蓝分隔条
                continue
        if a >= area * 0.01:
            continue
        if float(dt[lab == i].min()) > 12:
            out[lab == i] = 0
    return out


def defringe(mask, cell):
    """剔掉「整列都是极淡颜色」的竖条（表里的半透明装饰板）。

    角色身上最淡的白毛也就是一两笔，撑不满一整列；能撑满的只有装饰条。
    """
    mx = cell.max(2).astype(int)
    mn = cell.min(2).astype(int)
    pale = ((mx - mn) <= 8) & (mn >= 220)
    frac = pale.mean(0)
    out = mask.copy()
    for x in range(out.shape[1]):
        if frac[x] > 0.85:
            out[:, x] = 0
    return out


def trim_flat_edge(mask, cell):
    """从左右两边往里扫，剔掉「颜色几乎不变的亮色竖条」（表里的半透明装饰板）。

    只动贴边的、连续 10 列以上的那种；角色本身有渐变和描边，扫两列就会停。
    """
    out = mask.copy()
    h, w = out.shape

    def col_state(x):
        """0=空列（跳过），1=平坦亮色竖条，2=正常角色列"""
        sel = out[:, x] > 0
        if sel.sum() == 0:
            return 0
        if sel.sum() < h * 0.5:
            return 2
        px = cell[:, x][sel].astype(np.int16)
        mu = px.mean(0)
        spread = float(mu.max() - mu.min())   # 通道差
        if px.std() < 30 and px.mean() > 200 and spread > 12:
            # 只剔「有颜色的」淡色板，白色毛球 / 白绒边通道差很小，必须留下
            return 1
        return 2

    for side in ("r", "l"):
        cols = []
        rng = range(w - 1, -1, -1) if side == "r" else range(0, w)
        for x in rng:
            st = col_state(x)
            if st == 0:
                continue
            if st == 1:
                cols.append(x)
                continue
            break
        if len(cols) >= 10:
            for x in cols:
                out[:, x] = 0
    return out


def main():
    im = cv2.imread(SHEET, cv2.IMREAD_UNCHANGED)
    if im is None:
        raise SystemExit("读不到: " + SHEET)
    if im.shape[2] == 4:
        a = im[:, :, 3:4].astype(np.float32) / 255.0
        rgb = (im[:, :, :3].astype(np.float32) * a + 255.0 * (1 - a)).astype(np.uint8)
    else:
        rgb = im[:, :, :3]
    rgb = rgb[INSET:-INSET, INSET:-INSET]
    H, W = rgb.shape[:2]
    print("有效区域 %dx%d" % (W, H))

    # 1. 挖掉左上那张大立绘（矩形比按面积判断可靠：大图和白底常常连成一坨）
    rgb[0:HERO_Y, 0:HERO_X] = (255, 255, 255)
    print("挖掉大立绘区域 0..%d x 0..%d" % (HERO_X, HERO_Y))

    # 2. 标签定行
    rows = group_rows(find_labels(rgb))
    print("检测到 %d 行标签，每行 %s" % (len(rows), [len(r) for r in rows]))
    if len(rows) != len(NAMES):
        raise SystemExit("行数对不上：%d vs %d" % (len(rows), len(NAMES)))

    os.makedirs(OUT, exist_ok=True)
    crops = []
    for ri, row in enumerate(rows):
        names = NAMES[ri]
        label_top = min(y for x, y, w, h in row)
        if ri == 0:
            band_top = 0
        else:
            prev = rows[ri - 1]
            band_top = min(y for x, y, w, h in prev) + max(h for x, y, w, h in prev) + 2
        band = rgb[band_top:label_top - 4, 0:min(W, LEGEND_X)]
        band = np.ascontiguousarray(band)
        fg = foreground(band)
        colp = cv2.GaussianBlur(fg.sum(0).astype(np.float32).reshape(1, -1),
                                (0, 0), 3.0).ravel()
        segs = cell_bounds(row, len(names), min(W, LEGEND_X), colp)
        print("  第%d行：切出 %d 段 / %d 个名字" % (ri + 1, len(segs), len(names)))
        if ri in SKIP_ROWS:
            print("  第%d行是全身小图，跳过" % (ri + 1))
            continue
        for k, (a, b) in enumerate(segs):
            if k >= len(names):
                break
            name = names[k]
            sub = fg[:, a:b]
            m = keep_main(sub, band[:, a:b])
            ys, xs = np.where(m > 0)
            if len(xs) == 0:
                print("  ! %s 空了" % name)
                continue
            y0, y1 = ys.min(), ys.max() + 1
            x0, x1 = xs.min(), xs.max() + 1
            cell = band[y0:y1, a + x0:a + x1]
            mc = defringe(m[y0:y1, x0:x1], cell)
            mc = trim_flat_edge(mc, cell)
            xs2 = np.where(mc.sum(0) > 0)[0]
            if len(xs2) == 0:
                print("  ! %s 去边之后空了" % name)
                continue
            cell = cell[:, xs2.min():xs2.max() + 1]
            mc = mc[:, xs2.min():xs2.max() + 1]
            crops.append((name, cell, mc, ri + 1, LABELS[ri][k]))
            print("    %-10s %dx%d  %s" % (name, x1 - x0, y1 - y0, LABELS[ri][k]))

    if not crops:
        raise SystemExit("一张都没切出来")

    # 3. 统一缩放：以 idle 的内容高为基准，保持各姿势的相对大小
    ref = [c for c in crops if c[0] == "idle"]
    if not ref:
        raise SystemExit("没有 idle，没法定比例")
    k = TARGET_H / float(ref[0][2].shape[0])
    print("缩放系数 %.3f（idle 高 %d）" % (k, ref[0][2].shape[0]))

    meta = {}
    for name, cell, mask, r, cn in crops:
        a = mask * 255
        a = cv2.erode(a, np.ones((2, 2), np.uint8))
        a = cv2.GaussianBlur(a, (0, 0), 0.6)
        rgba = np.dstack([cell, a])
        nw, nh = int(round(rgba.shape[1] * k)), int(round(rgba.shape[0] * k))
        fit = min(1.0, (CANVAS_W - 4) / float(nw), (CANVAS_H - 2) / float(nh))
        if fit < 1.0:
            nw, nh = int(nw * fit), int(nh * fit)
        sp = cv2.resize(rgba, (nw, nh),
                        interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        canvas = np.zeros((CANVAS_H, CANVAS_W, 4), np.uint8)
        ox, oy = (CANVAS_W - nw) // 2, CANVAS_H - nh
        canvas[oy:oy + nh, ox:ox + nw] = sp
        cv2.imwrite(os.path.join(OUT, name + ".png"), canvas)
        meta[name] = {"top": int(oy), "h": CANVAS_H, "w": CANVAS_W,
                      "row": r, "cn": cn}

    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("输出 %d 张 -> %s" % (len(meta), OUT))


if __name__ == "__main__":
    sys.exit(main())
