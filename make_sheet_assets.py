# -*- coding: utf-8 -*-
"""把立绘总表切成单张透明 PNG。

默认处理最初那张 4 行总表（29 个姿势）。加上 --append 可以把新生成的
小表追加进已有的 assets/poses/，并且沿用原来的画布尺寸和缩放比例，
新姿势不会跟老姿势大小不一致。

用法：
    # 初次（或不带参数）
    python make_sheet_assets.py

    # 追加一张 3 格的新表，第一格当比例尺
    python make_sheet_assets.py --sheet new.png --rows 1 \
        --names _ref,rps_rock,rps_paper --append --ref _ref

    # 只切出来看看，不写进 assets
    python make_sheet_assets.py --sheet new.png --rows 1 --names a,b,c --out .tmp/preview
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SHEET = r"D:\Downloads\Gemini_Generated_Image_lt5868lt5868lt58.jpg"
DEFAULT_OUT = os.path.join(HERE, "assets", "poses")

# 行号 -> 从左到右的名字
ROWS = [
    ["sleep_pillow", "sleep_desk", "sleep_sit", "sleep_hug", "sleep_tear", "sleep_floor", "sleep_bag"],
    ["idle", "blink", "sleep_clock", "happy", "walk", "desk", "talk"],
    ["sad", "angry", "cry", "shy", "surprised", "eat", "drink"],
    ["pc", "sleigh", "gift", "box", "phone", "fish", "xmas", "sleep_ground"],
]

# 归一化：站姿那格的高度缩放到这个像素高度
TARGET_H = 240
# 画布比站姿高出来的部分（给举牌子、戴帽子这类高姿势留余量）
PAD_H = 40


# ---------------------------------------------------------------- 抠图
def foreground(bgr, thresh=240):
    """白底泛洪：从四角灌进去的白色算背景，剩下的都是角色。

    thresh 是「算背景」的灰度下限。纯白背景 240 就够；如果新表背景偏蓝灰
    （比如 #E6EDFE 灰度 241），把 thresh 调低一点更保险。
    """
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    near_white = (g >= thresh).astype(np.uint8)
    h, w = g.shape
    ff = near_white * 255
    m = np.zeros((h + 2, w + 2), np.uint8)
    for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if ff[seed[1], seed[0]] == 255:
            cv2.floodFill(ff, m, seed, 128)
    outside = (ff == 128)
    fg = (~outside).astype(np.uint8)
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


# ---------------------------------------------------------------- 切表
def slice_sheet(path, rows, thresh=240):
    """返回 [(name, rgb, fg)]，每项是某一格的原始像素和前景蒙版。"""
    im = cv2.imread(path)
    if im is None:
        raise SystemExit("读不到总表: " + path)
    H, W = im.shape[:2]
    fg = foreground(im, thresh)

    nrows = len(rows)
    bands = [(i * H // nrows, (i + 1) * H // nrows) for i in range(nrows)]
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
        names = rows[ri]
        inset = 8
        cells = split_row(fg[y0 + inset:y1 - inset], len(names))
        print("  第%d行 %d 个" % (ri + 1, len(cells)), cells)
        for ci, (x0, x1) in enumerate(cells):
            mine = [c for c in comps if x0 <= c[0] < x1 and y0 - 10 <= c[1] < y1 + 10]
            if not mine:
                continue
            main = max(mine, key=lambda c: (c[4] - c[2]) * (c[5] - c[3]))
            main_area = (main[4] - main[2]) * (main[5] - main[3])
            kept = []
            for c in mine:
                dx = max(main[2] - c[0], 0, c[0] - main[4])
                dy = max(main[3] - c[1], 0, c[1] - main[5])
                dist = (dx * dx + dy * dy) ** 0.5
                area = (c[4] - c[2]) * (c[5] - c[3])
                near_edge = c[0] < x0 + 18 or c[0] > x1 - 18
                if area < main_area * 0.03 and (dist > 12 or near_edge):
                    continue
                kept.append(c)
            mine = kept
            bx0 = min(c[2] for c in mine)
            by0 = min(c[3] for c in mine)
            bx1 = max(c[4] for c in mine)
            by1 = max(c[5] for c in mine)
            name = names[ci] if ci < len(names) else "extra_%d_%d" % (ri, ci)
            crops.append((name, im[by0:by1, bx0:bx1], fg[by0:by1, bx0:bx1]))
    return crops


def build(name, rgb, mask, k, cw, ch, out_dir):
    """把一格缩放、贴到公共画布上（脚底对齐），写 PNG。返回 meta 条目。"""
    a = mask * 255
    a = cv2.erode(a, np.ones((2, 2), np.uint8))
    a = cv2.GaussianBlur(a, (0, 0), 0.6)
    rgba = np.dstack([rgb, a])
    nw, nh = int(round(rgba.shape[1] * k)), int(round(rgba.shape[0] * k))
    # 太宽/太高的话单独再缩一次，别把画布撑破
    fit = min(1.0, (cw - 4) / float(nw), (ch - 2) / float(nh))
    if fit < 1.0:
        nw, nh = int(nw * fit), int(nh * fit)
        print("    ! %s 超出画布，额外缩到 %.2f" % (name, fit))
    sp = cv2.resize(rgba, (nw, nh),
                    interpolation=cv2.INTER_AREA if fit * k < 1 else cv2.INTER_CUBIC)
    canvas = np.zeros((ch, cw, 4), np.uint8)
    ox = (cw - nw) // 2
    oy = ch - nh                                   # 脚底对齐
    canvas[oy:oy + nh, ox:ox + nw] = sp
    canvas = drop_specks(canvas)
    cv2.imwrite(os.path.join(out_dir, name + ".png"), canvas)
    return {"top": int(oy), "h": int(ch), "w": int(cw)}


def load_meta(out_dir):
    p = os.path.join(out_dir, "meta.json")
    if not os.path.exists(p):
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def save_meta(out_dir, meta):
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet", nargs="?", default=None, help="总表路径")
    ap.add_argument("--sheet", dest="sheet_kw", default=None)
    ap.add_argument("--out", default=None, help="输出目录")
    ap.add_argument("--rows", type=int, default=0, help="表里有几行（默认按内置 4 行表）")
    ap.add_argument("--names", default="", help="逗号分隔，按行从左到右；用 | 分行")
    ap.add_argument("--ref", default="", help="用哪个格子当比例尺（默认取最高的一格）")
    ap.add_argument("--bg-thresh", type=int, default=240,
                    help="背景灰度下限，纯白背景保持 240")
    ap.add_argument("--append", action="store_true",
                    help="追加到已有 assets/poses，沿用原有画布尺寸和缩放")
    args = ap.parse_args()

    sheet = args.sheet_kw or args.sheet or DEFAULT_SHEET
    out_dir = args.out or DEFAULT_OUT
    os.makedirs(out_dir, exist_ok=True)

    if args.names:
        rows = [r.split(",") for r in args.names.split("|")]
        if args.rows and args.rows != len(rows):
            print("注意：--rows=%d 与 --names 分成 %d 行不一致，按 names 走"
                  % (args.rows, len(rows)))
    else:
        rows = ROWS

    crops = slice_sheet(sheet, rows, args.bg_thresh)
    if not crops:
        raise SystemExit("一格都没切出来，检查一下总表")

    # ---- 缩放系数 k ----
    old_meta = load_meta(out_dir) if args.append else {}
    if old_meta:
        any_old = next(iter(old_meta.values()))
        cw, ch = int(any_old["w"]), int(any_old["h"])
        print("沿用已有画布 %dx%d" % (cw, ch))
    else:
        cw = ch = None

    if args.ref:
        cand = [c for c in crops if c[0] == args.ref]
        if not cand:
            raise SystemExit("找不到 --ref %s" % args.ref)
        ref = cand[0]
    elif any(c[0] == "idle" for c in crops):
        # 老规矩：站姿当比例尺，保证和最初那批姿势同一个大小
        ref = [c for c in crops if c[0] == "idle"][0]
        print("比例尺用站姿 idle")
    else:
        ref = max(crops, key=lambda c: c[2].shape[0])
        print("比例尺用最高的一格: %s（新表里最好放一个站姿当 --ref）" % ref[0])
    k = TARGET_H / float(ref[2].shape[0])
    print("缩放系数 %.3f (%s 高 %dpx)" % (k, ref[0], ref[2].shape[0]))

    if cw is None:
        # 首次：画布宽度取最宽那张 + 一点余量
        wmax = max(int(round(c[1].shape[1] * k)) for c in crops)
        cw, ch = wmax + 16, TARGET_H + PAD_H
        print("新画布 %dx%d" % (cw, ch))

    meta = dict(old_meta)
    made = []
    for name, rgb, mask in crops:
        if name.startswith("_") or name == "extra":
            print("  跳过比例尺格子 %s" % name)
            continue
        meta[name] = build(name, rgb, mask, k, cw, ch, out_dir)
        made.append(name)

    save_meta(out_dir, meta)
    print("输出 %d 张 -> %s（共 %d 个姿势）" % (len(made), out_dir, len(meta)))
    for n in made:
        print("   %-14s top=%d" % (n, meta[n]["top"]))


if __name__ == "__main__":
    sys.exit(main())
