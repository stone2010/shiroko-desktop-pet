# -*- coding: utf-8 -*-
"""切「第二版」表情表（Chibi Santa Catgirl Expression Sheet）。

这张表和第一张不一样，得按它的排版来：
- 背景是近白，外圈有 1-2px 淡蓝描边 -> 先内缩几像素
- 每个立绘下面有一个蓝色圆角标签（中文）-> 用来定行、定列数
- 左边有一张很大的立绘（不是姿势）-> 按「面积最大的连通块」整体丢掉
- 右边一整条图例面板 -> 按 x 直接排除
- 有一格（睡觉）画了两个动作，属于双帧 -> 名字表里留了 sleep2
- 有相邻两格连成一坨的 -> 按列投影的最深谷切开

所以流程是：整图抠前景 -> 丢大图 -> 按标签分行 -> 行内连通块 + 过宽就切
-> 从左到右依次配对名字 -> 统一缩放到和第一版同样的画布。
"""
import json
import os
import sys

import cv2
import numpy as np

SHEET = sys.argv[1] if len(sys.argv) > 1 else \
    r"D:\Downloads\Chibi Santa Catgirl Expression Sheet.png"
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".tmp", "skin2_raw")

INSET = 4          # 去掉外圈淡蓝描边
LEGEND_X = 1300    # 右边图例面板从这个 x 开始
TARGET_H = 240     # 和第一版一样：角色内容高 240
CANVAS_W = 286
CANVAS_H = 280

# 标签中文 -> 内部名字（按行、从左到右；行内块数和名字数必须一致）
NAMES = [
    ["idle", "happy", "happy2", "laugh", "surprised"],
    ["angry", "mumble", "shy", "scared", "nervous"],
    ["sleep", "sleep2", "doze", "tired", "think", "serious", "speechless"],
    ["smug", "tsundere", "excited", "_peek", "peek_out", "hide", "box"],
    ["sit", "stand", "walk", "run", "jump", "wave", "phone", "plush"],
]


def flatten(im):
    """PNG 带半透明通道，先合成到白底，后面才好按白色泛洪。"""
    if im.shape[2] == 4:
        a = im[:, :, 3:4].astype(np.float32) / 255.0
        rgb = im[:, :, :3].astype(np.float32) * a + 255.0 * (1 - a)
        return rgb.astype(np.uint8)
    return im


def foreground(rgb, thresh=238):
    """白底泛洪：从四角（加上下边中点）灌进去的白都算背景。"""
    g = cv2.cvtColor(rgb, cv2.COLOR_BGR2GRAY)
    near = (g >= thresh).astype(np.uint8)
    h, w = g.shape
    ff = near * 255
    m = np.zeros((h + 2, w + 2), np.uint8)
    for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
                 (w // 2, 0), (w // 2, h - 1)]:
        if ff[seed[1], seed[0]] == 255:
            cv2.floodFill(ff, m, seed, 128)
    fg = (~(ff == 128)).astype(np.uint8)
    return cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))


def find_labels(rgb):
    """蓝色圆角标签 = 每格的位置锚点。"""
    b, g, r = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    m = ((r < 140) & (b > 175) & (g > 105) & (g < 190) & (b - r > 60)).astype(np.uint8)
    n, lab, st, cent = cv2.connectedComponentsWithStats(m, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < 700 or x > LEGEND_X or w < 40 or w > 140 or h < 18 or h > 42:
            continue
        out.append((x, y, w, h))
    return out


def group_rows(boxes):
    boxes = sorted(boxes, key=lambda t: t[1])
    rows, cur = [], [boxes[0]]
    for b in boxes[1:]:
        if b[1] - cur[-1][1] <= 18:
            cur.append(b)
        else:
            rows.append(sorted(cur, key=lambda t: t[0]))
            cur = [b]
    rows.append(sorted(cur, key=lambda t: t[0]))
    return rows


def split_even(mask, n, snap=0.35):
    """把一坨按「等宽」切成 n 份，每个切点再吸附到附近列投影最浅的位置。

    这几格的间距本来就是均匀的，等宽比找谷更靠谱：找谷容易在角色重叠处
    切歪，把单个角色拦腰截断。
    """
    W = mask.shape[1]
    colp = mask.sum(0).astype(np.float32)
    colp = cv2.GaussianBlur(colp.reshape(1, -1), (0, 0), 2.0).ravel()
    step = W / float(n)
    cuts = [0]
    for i in range(1, n):
        base = int(round(i * step))
        lo = max(1, int(base - step * snap))
        hi = min(W - 1, int(base + step * snap))
        if hi <= lo:
            cuts.append(base)
        else:
            cuts.append(lo + int(np.argmin(colp[lo:hi])))
    cuts.append(W)
    cuts = sorted(set(cuts))
    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]


def keep_main(fg, ratio=0.012, max_dist=8):
    """去掉零星小点，以及横向完全错开主块的碎片。

    切格时如果边界落歪了，会把隔壁的帽子/头发带进来；那块通常和主块
    横向完全不重叠，按 x 区间一卡就掉了。
    """
    n, lab, st, cent = cv2.connectedComponentsWithStats(fg, 8)
    if n <= 1:
        return fg
    main = max(range(1, n), key=lambda i: st[i][4])
    area = st[main][4]
    mx0, mx1 = st[main][0], st[main][0] + st[main][2]
    mm = (lab == main).astype(np.uint8)
    dt = cv2.distanceTransform(1 - mm, cv2.DIST_L2, 5)
    out = fg.copy()
    for i in range(1, n):
        if i == main:
            continue
        x0, x1 = st[i][0], st[i][0] + st[i][2]
        if x1 <= mx0 or x0 >= mx1:          # 横向错开：隔壁那格的
            out[lab == i] = 0
            continue
        if st[i][4] >= area * ratio:
            continue
        if float(dt[lab == i].min()) > max_dist:
            out[lab == i] = 0
    return out


def main():
    im = cv2.imread(SHEET, cv2.IMREAD_UNCHANGED)
    if im is None:
        raise SystemExit("读不到: " + SHEET)
    rgb = flatten(im)[INSET:, INSET:]
    H, W = rgb.shape[:2]
    print("有效区域 %dx%d" % (W, H))

    # ---- 1. 整图前景，把左边那张大立绘整体丢掉 ----
    fg_all = foreground(rgb)
    fg_all[:, LEGEND_X:] = 0
    n, lab, st, cent = cv2.connectedComponentsWithStats(fg_all, 8)
    areas = sorted((st[i][4] for i in range(1, n)), reverse=True)
    if len(areas) >= 2 and areas[0] > areas[1] * 2.2:
        hero = max(range(1, n), key=lambda i: st[i][4])
        print("丢掉大立绘: x[%d,%d] y[%d,%d] area=%d"
              % (st[hero][0], st[hero][0] + st[hero][2],
                 st[hero][1], st[hero][1] + st[hero][3], st[hero][4]))
        rgb[lab == hero] = (255, 255, 255)
    else:
        print("没找到明显的大立绘，跳过这一步")

    # ---- 2. 用标签定行 ----
    rows = group_rows(find_labels(rgb))
    print("检测到 %d 行，每行标签数 %s" % (len(rows), [len(r) for r in rows]))
    if len(rows) != len(NAMES):
        raise SystemExit("行数对不上：图里 %d 行，脚本里 %d 组名字"
                         % (len(rows), len(NAMES)))

    # ---- 3. 逐行切块 ----
    os.makedirs(OUT, exist_ok=True)
    crops = []
    for ri, row in enumerate(rows):
        names = NAMES[ri]
        label_top = min(y for x, y, w, h in row)
        band_top = 0 if ri == 0 else min(y for x, y, w, h in rows[ri - 1]) + \
            max(h for x, y, w, h in rows[ri - 1]) + 2
        band = rgb[band_top:label_top - 3, 0:min(W, LEGEND_X)]
        fg = foreground(band)

        n, lab, st, cent = cv2.connectedComponentsWithStats(fg, 8)
        blobs = []
        for i in range(1, n):
            if st[i][4] < 900:
                continue
            x, y, w, h = st[i][0], st[i][1], st[i][2], st[i][3]
            blobs.append({"x": x, "y": y, "mask": (lab[y:y + h, x:x + w] == i).astype(np.uint8)})
        blobs.sort(key=lambda b: b["x"])
        print("  第%d行：%d 块 / %d 个名字" % (ri + 1, len(blobs), len(names)))

        # 块数不够 = 相邻几格连成一坨了。这几个角色是真的画在一起（列投影
        # 几乎没有低谷），所以不按图像切，直接按「相邻两个标签的中点」切。
        centers = [x + w / 2.0 for x, y, w, h in row]
        bounds = [(centers[i] + centers[i + 1]) / 2.0 for i in range(len(centers) - 1)]
        while 0 < len(blobs) < len(names):
            widest = max(range(len(blobs)), key=lambda i: blobs[i]["mask"].shape[1])
            b = blobs.pop(widest)
            w0 = b["x"]
            w1 = b["x"] + b["mask"].shape[1]
            cuts = [int(round(c - w0)) for c in bounds if w0 + 4 < c < w1 - 4]
            if not cuts:
                blobs.insert(widest, b)
                break
            edges = [0] + sorted(set(cuts)) + [b["mask"].shape[1]]
            for a, c in zip(edges[:-1], edges[1:]):
                m = np.zeros_like(b["mask"])
                m[:, a:c] = b["mask"][:, a:c]
                ys, xs = np.where(m > 0)
                if len(xs) == 0:
                    continue
                blobs.append({"x": b["x"] + xs.min(), "y": b["y"] + ys.min(),
                              "mask": m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]})
            blobs.sort(key=lambda b: b["x"])

        if len(blobs) != len(names):
            print("  ! 块数和名字数对不上（%d vs %d），按顺序硬配"
                  % (len(blobs), len(names)))

        for k, name in enumerate(names):
            if name.startswith("_"):
                continue                     # 下划线开头：占位但不出图（切坏的那格）
            if k >= len(blobs):
                print("  ! %s 没有对应的块" % name)
                continue
            b = blobs[k]
            m = keep_main(b["mask"])
            ys, xs = np.where(m > 0)
            if len(xs) == 0:
                print("  ! %s 空了" % name)
                continue
            y0, y1 = ys.min(), ys.max() + 1
            x0, x1 = xs.min(), xs.max() + 1
            gx, gy = b["x"] + x0, b["y"] + y0
            cell = band[gy:gy + (y1 - y0), gx:gx + (x1 - x0)]
            crops.append((name, cell, m[y0:y1, x0:x1], ri + 1))
            print("    %-11s %dx%d" % (name, x1 - x0, y1 - y0))

    if not crops:
        raise SystemExit("一张都没切出来")

    # ---- 4. 统一缩放，脚底对齐 ----
    ref = [c for c in crops if c[0] == "stand"]
    if not ref:
        raise SystemExit("没有 stand，没法定比例")
    k = TARGET_H / float(ref[0][2].shape[0])
    print("缩放系数 %.3f（stand 高 %d）" % (k, ref[0][2].shape[0]))

    meta = {}
    for name, cell, mask, r in crops:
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
        meta[name] = {"top": int(oy), "h": CANVAS_H, "w": CANVAS_W, "row": r}

    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("输出 %d 张 -> %s" % (len(meta), OUT))


if __name__ == "__main__":
    sys.exit(main())
