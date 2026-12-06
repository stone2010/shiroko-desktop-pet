# -*- coding: utf-8 -*-
"""修掉贴纸左侧那条「平切」的直边。

原图里角色左侧的头发正好被画布边缘切掉了，所以抠出来的 alpha 在
y≈190~389 这一段是一根笔直的竖线，贴纸描边之后看起来就是「被切开的」。

做法：
  1. 把这一段的 alpha 向内收，收成一条带 3 个尖的波浪（像发梢）；
  2. 只在被改动的那一小片区域里，按同样的白框 + 灰蓝细边 + 投影重画描边。

用法：python fix_edge.py
"""
import os

import cv2
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets")

TARGETS = ["shiroko_sticker.png", "shiroko_sticker_blink.png",
           "shiroko_sticker_sleepy.png", "shiroko_sticker_happy.png"]

Y0, Y1 = 183, 397          # 平切段（含过渡）
X_TIP = 57                 # 发梢所在的 x：正好越过原本的白边，落在头发上
AMP = 24                   # 发缝最深往里收多少
GAPS = [(298, 30), (368, 22)]   # 发缝中心 y 与半宽


def carve_alpha(alpha):
    """把左侧直边削成「几缕头发 + 发缝」的轮廓。"""
    h, w = alpha.shape
    a = alpha.copy()
    span = Y1 - Y0
    for y in range(Y0, Y1 + 1):
        u = (y - Y0) / span
        ramp = np.sin(np.pi * u) ** 0.35          # 两端收住，中间完全生效
        d = 0.0
        for cy, hw in GAPS:                       # 发缝：平滑收进去
            k = max(0.0, 1.0 - abs(y - cy) / hw)
            d = max(d, AMP * (k ** 1.7))
        base = X_TIP + 5.0 * np.sin(np.pi * u)    # 整体微微内收，别是一条直线
        cut = base + d * ramp
        x = int(round(cut))
        a[y, :x] = 0
    return a


def rebuild_edge(rgba):
    bgr = rgba[:, :, :3].astype(np.float32)
    a0 = rgba[:, :, 3]
    a1 = carve_alpha(a0)

    # 需要重画描边的范围：改动区域往外扩一圈
    diff = cv2.bitwise_xor(a0, a1)
    diff = cv2.dilate(diff, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))

    af = a1.astype(np.float32) / 255.0

    def ring(px):
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (px * 2 + 1, px * 2 + 1))
        d = cv2.dilate((af * 255).astype(np.uint8), k)
        return cv2.GaussianBlur(d, (0, 0), 0.8).astype(np.float32) / 255.0

    white = ring(11)
    inner = ring(4)

    sh = np.zeros_like(white)
    sh[3:, 6:] = white[:-3, :-6]
    sh = cv2.GaussianBlur(sh, (0, 0), 9) * 0.32

    out_rgb = bgr.copy()
    out_a = af.copy()
    sel = diff > 0

    # 0. 先把改动区里已经不透明为 0 的残留（旧描边）彻底清掉
    m = sel & (af <= 0.02)
    out_rgb[m] = 0
    out_a[m] = 0

    # 1. 投影
    m = sel & (sh > 0.02)
    out_rgb[m] = (60, 62, 70)
    out_a[m] = np.maximum(out_a[m], sh[m])
    # 2. 白框
    m = sel & (white > 0.02)
    out_rgb[m] = (255, 255, 255)
    out_a[m] = np.maximum(out_a[m], white[m])
    # 3. 灰蓝细边
    m = sel & (inner > 0.02)
    out_rgb[m] = (170, 186, 196)
    out_a[m] = np.maximum(out_a[m], inner[m])
    # 4. 本体盖回去
    m = af > 0.02
    for c in range(3):
        out_rgb[:, :, c][m] = bgr[:, :, c][m]
    out_a[m] = af[m]

    res = np.dstack([np.clip(out_rgb, 0, 255).astype(np.uint8),
                     np.clip(out_a * 255, 0, 255).astype(np.uint8)])
    return res


def main():
    for name in TARGETS:
        p = os.path.join(ASSETS, name)
        if not os.path.exists(p):
            print("skip", name)
            continue
        rgba = cv2.imread(p, cv2.IMREAD_UNCHANGED)
        out = rebuild_edge(rgba)
        cv2.imwrite(p, out)
        print("fixed", name)


if __name__ == "__main__":
    main()
