# -*- coding: utf-8 -*-
"""从贴纸版素材生成「闭眼 / 半睁」表情帧。

v9 思路 —— 把整只眼睛（虹膜 + 原来的粗睫毛）一起盖成肤色，再画一条新眼线：
  1. 虹膜用蓝色连通域定位 → fitEllipse → 外扩 8px（盖掉虹膜那圈深色描边）；
     再并上虹膜周围 30px 内的深色像素（原睫毛），开运算去掉细发丝；
  2. 肤色取「遮罩外一圈、且不低于眼睛中线」的真实像素中位数 ——
     上面是头发不能取，取下面和两侧才准；
  3. 眼线用多边形 + 4 倍超采样画，两端细中间粗，粗细和原睫毛相当。

  blink  -> 位置偏上、几乎水平
  sleepy -> 位置更低、略微下垂
  happy  -> 向上拱的弯眼笑

用法：python make_eyes.py
"""
import math
import os

import cv2
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets")
SRC = os.path.join(ASSETS, "shiroko_sticker.png")

LASH_BGR = (26, 23, 27)
FALLBACK_SKIN = np.array([236.0, 236.0, 251.0], np.float32)

# kind -> (两端 y 相对 cy, 中点 y 相对 cy, 横向跨度(相对虹膜半径), 最粗像素)
PRESETS = {
    "blink": (-0.12, -0.04, 0.92, 13.0),
    "sleepy": (0.12, 0.22, 0.88, 13.0),
    "happy": (-0.02, -0.32, 0.86, 12.0),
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


def eye_mask(bgr, alpha, cx, cy, w, h):
    """虹膜（椭圆拟合外扩）+ 周围墨线，0..1 浮点。"""
    H, W = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    blue = cv2.inRange(hsv, (100, 40, 30), (145, 255, 255))
    blue = cv2.bitwise_and(blue, blue, mask=(alpha > 128).astype(np.uint8) * 255)
    blue = cv2.morphologyEx(blue, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))

    n, lab, st, cent = cv2.connectedComponentsWithStats(blue, 8)
    lb = lab[min(max(cy, 0), H - 1), min(max(cx, 0), W - 1)]
    if lb == 0:
        best, bd = 0, 1e9
        for i in range(1, n):
            if st[i][4] < 800:
                continue
            d = (cent[i][0] - cx) ** 2 + (cent[i][1] - cy) ** 2
            if d < bd:
                best, bd = i, d
        lb = best
    if not lb:
        return np.zeros((H, W), np.float32)

    ys, xs = np.nonzero((lab == lb))
    if len(xs) < 50:
        return np.zeros((H, W), np.float32)
    (ex, ey), (a1, a2), ang = cv2.fitEllipse(np.column_stack([xs, ys]).astype(np.float32))
    ell = np.zeros((H, W), np.uint8)
    cv2.ellipse(ell, ((ex, ey), (a1 + 8.0, a2 + 8.0), ang), 255, -1, cv2.LINE_AA)

    # 原睫毛：只在眼睛这一条横带里找，别把眉毛和发丝也框进来
    near = cv2.dilate(ell, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (81, 81)))
    band = np.zeros((H, W), np.uint8)
    band[max(0, int(cy - 0.92 * h)):int(cy + 0.70 * h), :] = 255
    near = cv2.bitwise_and(near, band)
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    dark = (((g < 128) & (alpha > 128)) * 255).astype(np.uint8)
    lash = cv2.bitwise_and(dark, near)

    iris = ((lab == lb) * 255).astype(np.uint8)
    iris = cv2.dilate(iris, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    pts_mask = cv2.bitwise_or(iris, lash)

    # 用所有墨线点拟合一个椭圆 —— 头发丝只会让拟合轻微偏一点，
    # 但形状是光滑的凸形，不会像连通域那样长出「树枝」和缺口
    ys2, xs2 = np.nonzero(pts_mask)
    if len(xs2) < 80:
        return np.zeros((H, W), np.float32)
    pts = np.column_stack([xs2, ys2]).astype(np.float32)
    (ex, ey), (a1, a2), ang = cv2.fitEllipse(pts)
    # 把椭圆放大到刚好包住 97% 的墨线点（少数发丝点不算），再多留 4%
    th = math.radians(ang)
    ca, sa = math.cos(th), math.sin(th)
    dx, dy = pts[:, 0] - ex, pts[:, 1] - ey
    u = dx * ca + dy * sa
    v = -dx * sa + dy * ca
    rr = np.sqrt((u / max(a1 * 0.5, 1)) ** 2 + (v / max(a2 * 0.5, 1)) ** 2)
    k = float(np.percentile(rr, 92)) * 1.02
    m = np.zeros((H, W), np.uint8)
    cv2.ellipse(m, ((ex, ey), (a1 * k, a2 * k), ang), 255, -1, cv2.LINE_AA)
    m = cv2.GaussianBlur(m, (0, 0), 2.2)
    return m.astype(np.float32) / 255.0


def eye_skin(bgr, mask, cy):
    """贴着遮罩外一圈、眼睛中线以下的肤色。

    取「最亮的那一档」——眼周本来就是这个亮度，用脸颊的颜色会偏暗，
    填进去就成了一块比周围深的粉斑。
    """
    binm = (mask > 0.5).astype(np.uint8) * 255
    near = cv2.dilate(binm, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    far = cv2.dilate(binm, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45)))
    ring = cv2.subtract(far, near)
    ring[:max(0, int(cy - 6)), :] = 0
    p = bgr[ring > 0].reshape(-1, 3).astype(np.float32)
    if len(p) < 100:
        return FALLBACK_SKIN
    q = p[(p.mean(1) > 225) & (p[:, 2] - p[:, 0] > 4)]
    if len(q) < 80:
        q = p[(p.mean(1) > 200) & (p[:, 2] - p[:, 0] > 4)]
    if len(q) < 40:
        return FALLBACK_SKIN
    return np.median(q, axis=0).astype(np.float32)


def fill_skin(bgr, mask, color):
    H, W = mask.shape
    top = np.clip(color * 1.008, 0, 255)
    bot = np.clip(color * 0.992, 0, 255)
    ys = np.nonzero(mask.max(axis=1) > 0.35)[0]
    grad = np.empty((H, W, 3), np.float32)
    if len(ys) > 1:
        span = max(1, ys.max() - ys.min())
        for y in range(H):
            t = min(1.0, max(0.0, (y - ys.min()) / span))
            grad[y, :, :] = top * (1 - t) + bot * t
    else:
        grad[:, :, :] = color
    a = mask[:, :, None]
    return bgr.astype(np.float32) * (1 - a) + grad * a


def draw_stroke(img, pts, width, color=LASH_BGR, ss=4):
    H, W = img.shape[:2]
    big = np.zeros((H * ss, W * ss), np.uint8)
    up, dn = [], []
    n = len(pts)
    for i, (x, y) in enumerate(pts):
        x0, y0 = pts[max(0, i - 1)]
        x1, y1 = pts[min(n - 1, i + 1)]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        t = (i + 0.5) / n
        hw = width * (0.30 + 0.70 * math.sin(math.pi * t) ** 0.40) * 0.5
        up.append(((x + nx * hw) * ss, (y + ny * hw) * ss))
        dn.append(((x - nx * hw) * ss, (y - ny * hw) * ss))
    poly = np.array(up + dn[::-1], np.int32)
    cv2.fillPoly(big, [poly], 255)
    big = cv2.GaussianBlur(big, (0, 0), ss * 0.5)
    a = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    a = a[:, :, None]
    return img * (1 - a) + np.array(color, np.float32) * a


def draw(kind):
    im = cv2.imread(SRC, cv2.IMREAD_UNCHANGED)
    bgr, alpha = im[:, :, :3], im[:, :, 3]
    blobs = find_eyes(bgr, alpha)
    y_end, y_mid, span, lash = PRESETS[kind]

    out = bgr.astype(np.float32)
    for cx, cy, w, h in blobs:
        m = eye_mask(bgr, alpha, cx, cy, w, h)
        out = fill_skin(out, m, eye_skin(bgr, m, cy))

        r = w * 0.5
        pts = [(cx + r * span * s, cy + (y_end + (y_mid - y_end) * (1 - s * s)) * h)
               for s in np.linspace(-1, 1, 90)]
        out = draw_stroke(out, pts, lash)

    res = np.dstack([np.clip(out, 0, 255).astype(np.uint8), alpha])
    path = os.path.join(ASSETS, "shiroko_sticker_%s.png" % kind)
    cv2.imwrite(path, res)
    return path, blobs


if __name__ == "__main__":
    for k in ("blink", "sleepy", "happy"):
        p, b = draw(k)
        print(k, "->", os.path.basename(p), b)
