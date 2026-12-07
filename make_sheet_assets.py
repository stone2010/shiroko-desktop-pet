# -*- coding: utf-8 -*-
"""把 Gemini 生成的立绘总表切成单张透明 PNG。

总表是 4 行，每行 7-8 个，间距不均匀，所以按「每一行里的空白列」自动切，
不写死坐标。切完统一按站姿那格的高度归一化，并统一以「脚底中点」对齐，
这样换成坐姿 / 趴姿时人物不会突然变大变小、也不会悬空。
"""
import json
import os
import sys

import cv2
import numpy as np

SHEET = sys.argv[1] if len(sys.argv) > 1 else r"D:\Downloads\Gemini_Generated_Image_lt5868lt5868lt58.jpg"
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "poses")

# 行号 -> 从左到右的名字
ROWS = [
    ["sleep_pillow", "sleep_desk", "sleep_sit", "sleep_hug", "sleep_tear", "sleep_floor", "sleep_bag"],
    ["idle", "blink", "sleep_clock", "happy", "walk", "desk", "talk"],
    ["sad", "angry", "cry", "shy", "surprised", "eat", "drink"],
    ["pc", "sleigh", "gift", "box", "phone", "fish", "xmas", "sleep_ground"],
]

# 归一化：站姿那格的高度缩放到这个像素高度
TARGET_H = 240


def foreground(bgr):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    near_white = (g >= 240).astype(np.uint8)
    h, w = g.shape
    ff = near_white * 255
    m = np.zeros((h + 2, w + 2), np.uint8)
    for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if ff[seed[1], seed[0]] == 255:
            cv2.floodFill(ff, m, seed, 128)
    outside = (ff == 128)
    fg = (~outside).astype(np.uint8)
    # 去掉零星噪点
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return fg


def split_row(fg_band, n, min_sep=95):
    """把一行切成 n 格：先找空白列，数量不够就按「最深的谷」补切。

    总表里的角色有的会挨在一起（比如趴桌睡和旁边的 Zzz），只靠空白列会少切。
    """
    colp = fg_band.sum(0).astype(np.float32)
    colp = cv2.GaussianBlur(colp.reshape(1, -1), (0, 0), 2.0).ravel()

    cells, start = [], None
    for x, v in enumerate(colp):
        if v > 1 and start is None:
            start = x
        elif v <= 1 and start is not None:
            if x - start >= 40:
                cells.append([start, x])
            start = None
    if start is not None:
        cells.append([start, len(colp)])

    while len(cells) < n:
        # 找最宽的一格，在它中间最深的谷处切开
        widest = max(range(len(cells)), key=lambda i: cells[i][1] - cells[i][0])
        a, b = cells[widest]
        if b - a < 2 * min_sep:
            break
        seg = colp[a:b]
        lo, hi = int((b - a) * 0.25), int((b - a) * 0.75)
        cut = a + lo + int(np.argmin(seg[lo:hi]))
        cells[widest:widest + 1] = [[a, cut], [cut, b]]
    return [(a, b) for a, b in cells]


def drop_specks(canvas, ratio=0.02, max_dist=10):
    """再清一遍：画布上离主体比较远的小碎块一律删掉（隔壁图漏进来的发梢、尾巴尖）。"""
    a = (canvas[:, :, 3] > 20).astype(np.uint8)
    n, lab, st, cent = cv2.connectedComponentsWithStats(a, 8)
    if n <= 2:
        return canvas
    main = max(range(1, n), key=lambda i: st[i][4])
    main_area = st[main][4]
    # 用「到主体像素的距离」而不是到外接矩形的距离：
    # 举牌子那张的外接矩形很宽，用矩形量距离会把裙子旁边的碎块判成 0
    main_mask = (lab == main).astype(np.uint8)
    dt = cv2.distanceTransform(1 - main_mask, cv2.DIST_L2, 5)
    out = canvas.copy()
    for i in range(1, n):
        if i == main:
            continue
        ar = st[i][4]
        if ar >= main_area * ratio:
            continue
        d = float(dt[lab == i].min())
        # 只清下半身的碎块：头顶的怒气符号 / 小特效要留着
        below = cent[i][1] > (st[main][1] + st[main][3] * 0.5)
        if d > max_dist and below:
            out[lab == i] = 0
    return out


def main():
    im = cv2.imread(SHEET)
    if im is None:
        raise SystemExit("读不到总表: " + SHEET)
    H, W = im.shape[:2]
    fg = foreground(im)

    # 行是挨着的（没有整行空白），直接按 4 等分切
    bands = [(i * H // 4, (i + 1) * H // 4) for i in range(4)]
    print("行边界", bands)

    # 先做一次连通域，把「属于这一格」的部件按质心归到格子里，
    # 这样上一行残留的边角、下一行的帽子就不会被误带进来
    n, lab, st, cent = cv2.connectedComponentsWithStats(fg, 8)
    comps = []
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < 120:
            continue
        comps.append((cent[i][0], cent[i][1], x, y, x + w, y + h))

    crops = []
    for ri, (y0, y1) in enumerate(bands):
        names = ROWS[ri]
        inset = 8
        cells = split_row(fg[y0 + inset:y1 - inset], len(names))
        print("  第%d行 %d 个" % (ri + 1, len(cells)), cells)
        for ci, (x0, x1) in enumerate(cells):
            mine = [c for c in comps if x0 <= c[0] < x1 and y0 - 10 <= c[1] < y1 + 10]
            if not mine:
                continue
            # 只留贴着主体的部件（Zzz、怒气符号、手里的道具），
            # 旁边那张图漏进来的鱼漂、发梢一律扔掉
            main = max(mine, key=lambda c: (c[4] - c[2]) * (c[5] - c[3]))
            main_area = (main[4] - main[2]) * (main[5] - main[3])
            kept = []
            for c in mine:
                dx = max(main[2] - c[0], 0, c[0] - main[4])
                dy = max(main[3] - c[1], 0, c[1] - main[5])
                dist = (dx * dx + dy * dy) ** 0.5
                area = (c[4] - c[2]) * (c[5] - c[3])
                near_edge = c[0] < x0 + 18 or c[0] > x1 - 18
                # 小碎块 + 离主体远 / 贴着格子边缘 = 隔壁图漏过来的，扔掉
                if area < main_area * 0.03 and (dist > 12 or near_edge):
                    continue
                kept.append(c)
            mine = kept
            bx0 = min(c[2] for c in mine)
            by0 = min(c[3] for c in mine)
            bx1 = max(c[4] for c in mine)
            by1 = max(c[5] for c in mine)
            name = names[ci] if ci < len(names) else "extra_%d_%d" % (ri, ci)
            crops.append((name, bx0, by0, bx1, by1))

    # 归一化系数：用站姿 idle 的高度
    ref = [c for c in crops if c[0] == "idle"][0]
    k = TARGET_H / float(ref[4] - ref[2])
    print("缩放系数 %.3f (站姿高 %dpx)" % (k, ref[4] - ref[2]))

    os.makedirs(OUT, exist_ok=True)
    scaled = []
    for name, bx0, by0, bx1, by1 in crops:
        rgb = im[by0:by1, bx0:bx1]
        a = fg[by0:by1, bx0:bx1] * 255
        a = cv2.erode(a, np.ones((2, 2), np.uint8))
        a = cv2.GaussianBlur(a, (0, 0), 0.6)
        rgba = np.dstack([rgb, a])
        nw, nh = int(round(rgba.shape[1] * k)), int(round(rgba.shape[0] * k))
        sp = cv2.resize(rgba, (nw, nh),
                        interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        scaled.append((name, sp))

    # 所有立绘共用一个画布：宽度取最宽那张 + 一点余量，高度固定，
    # 这样切换姿势时人物不会左右跳
    cw = max(sp.shape[1] for _, sp in scaled) + 16
    ch = TARGET_H + 40
    made = []
    for name, sp in scaled:
        nh, nw = sp.shape[:2]
        canvas = np.zeros((ch, cw, 4), np.uint8)
        ox = (cw - nw) // 2
        oy = ch - nh                                   # 脚底对齐
        canvas[oy:oy + nh, ox:ox + nw] = sp
        canvas = drop_specks(canvas)
        p = os.path.join(OUT, name + ".png")
        cv2.imwrite(p, canvas)
        made.append((name, canvas.shape, int(oy)))

    # 每张图内容的上沿（画布坐标），用来把气泡贴在头顶而不是画布顶端
    meta = {n: {"top": top, "h": sh[0], "w": sh[1]} for n, sh, top in made}
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)

    print("输出 %d 张 -> %s" % (len(made), OUT))
    for n, sh, top in made:
        print("   %-14s %s  top=%d" % (n, sh, top))


if __name__ == "__main__":
    main()
