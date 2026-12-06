# -*- coding: utf-8 -*-
"""从贴纸版素材生成「闭眼 / 半睁」表情帧。

v5 思路 —— 不再「擦掉眼睛再重画」，而是像真实眼皮一样**从上往下盖住**：
  1. 用椭圆近似眼睛开口，只保留上半部分，形成「眼皮」区域；
  2. 眼皮用真实肤色的竖向渐变填充，下沿留 6px 羽化，看起来是眼皮而不是切口；
  3. 在眼皮下沿描一条很细的眼线（闭眼时的睫毛线）。
原图的下眼睑线保留不动，所以闭合处的结构是天然的。

  blink   -> 盖到 96%，几乎全闭（打瞌睡 / 眨眼）
  sleepy  -> 盖到 62%，上眼皮下垂，眼神迷离（睡觉用）
  happy   -> 盖到 78% 且下沿向上弯，弯眼笑

用法：python make_eyes.py
"""
import os

import cv2
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets")
SRC = os.path.join(ASSETS, "shiroko_sticker.png")

SKIN_TOP = np.array([236.0, 238.0, 250.0], np.float32)
SKIN_MID = np.array([232.0, 233.0, 248.0], np.float32)
SKIN_BOT = np.array([226.0, 222.0, 240.0], np.float32)

# kind -> (覆盖比例, 下沿弯曲量(占 h 的比例，正=向下弯), 眼线粗细)
PRESETS = {
    "blink": (0.62, 0.09, 5.0),
    "sleepy": (0.68, 0.13, 5.2),
    "happy": (0.66, -0.12, 4.6),
}


def find_eyes(bgr, alpha):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (100, 55, 35), (138, 255, 255))
    m = cv2.bitwise_and(m, m, mask=(alpha > 128).astype(np.uint8) * 255)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, st, cent = cv2.connectedComponentsWithStats(m, 8)
    blobs = []
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < 1200:
            continue
        blobs.append((int(cent[i][0]), int(cent[i][1]), int(w), int(h)))
    blobs.sort(key=lambda b: b[1])
    return blobs[:2]


def make_lid(bgr, cx, cy, w, h, cover, bow):
    """返回 (眼皮填充权重 0..1, 下沿曲线点列表)。"""
    H, W = bgr.shape[:2]
    rx, ry = w * 0.66, h * 0.66
    y0 = int(cy - ry) - 2
    y1 = int(cy + ry) + 2
    x0, x1 = int(cx - rx) - 2, int(cx + rx) + 2
    y0c, y1c = max(0, y0), min(H, y1)
    x0c, x1c = max(0, x0), min(W, x1)
    weight = np.zeros((H, W), np.float32)
    if y1c <= y0c or x1c <= x0c:
        return weight, []

    yy, xx = np.mgrid[y0c:y1c, x0c:x1c].astype(np.float32)
    # 眼睛开口近似椭圆
    ell = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    inside = np.clip((1.0 - ell) * 3.0, 0, 1)

    t = np.clip((xx - cx) / rx, -1.2, 1.2)
    base_cut = cy + ry * (2 * cover - 1)
    cut = base_cut + bow * h * (1 - t * t)      # 眼皮下沿带弧度
    soft = 4.5
    below = np.clip((cut - yy) / soft + 0.5, 0, 1)
    weight[y0c:y1c, x0c:x1c] = inside * below

    pts = []
    for s in np.linspace(-1, 1, 70):
        px = cx + rx * 0.90 * s
        py = base_cut + bow * h * (1 - s * s)
        pts.append((int(round(px)), int(round(py))))
    return weight, pts


def draw(kind):
    im = cv2.imread(SRC, cv2.IMREAD_UNCHANGED)
    bgr, alpha = im[:, :, :3], im[:, :, 3]
    blobs = find_eyes(bgr, alpha)
    cover, bow, lash = PRESETS[kind]

    out = bgr.astype(np.float32)
    for cx, cy, w, h in blobs:
        weight, pts = make_lid(bgr, cx, cy, w, h, cover, bow)
        # 眼皮颜色：以眼睛上沿的肤色为基准，往下略微加深
        grad = np.zeros_like(out)
        grad[:, :, :] = SKIN_MID
        ys = np.nonzero(weight.max(axis=1) > 0.5)[0]
        if len(ys):
            span = max(1, ys.max() - ys.min())
            for y in range(ys.min(), ys.max() + 1):
                t = (y - ys.min()) / span
                grad[y, :, :] = SKIN_TOP * (1 - t) + SKIN_BOT * t
        out = out * (1 - weight[:, :, None]) + grad * weight[:, :, None]

        # 下沿眼线
        if len(pts) > 1:
            for i in range(len(pts) - 1):
                t = abs((i / (len(pts) - 1)) * 2 - 1)
                th = max(1, int(round(lash * (0.35 + 0.65 * (1 - t ** 1.8)))))
                cv2.line(out, pts[i], pts[i + 1], (58, 50, 54), th, cv2.LINE_AA)

    res = np.dstack([np.clip(out, 0, 255).astype(np.uint8), alpha])
    path = os.path.join(ASSETS, "shiroko_sticker_%s.png" % kind)
    cv2.imwrite(path, res)
    return path, blobs


if __name__ == "__main__":
    for k in ("blink", "sleepy", "happy"):
        p, b = draw(k)
        print(k, "->", os.path.basename(p), b)
