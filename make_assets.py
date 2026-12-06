# -*- coding: utf-8 -*-
"""
素材生成脚本：从 assets/source.png 重新抠图 + 生成表情帧 + 贴纸化。

用法：
    python make_assets.py

产出（都在 assets/ 下）：
    shiroko_base.png            干净抠图（透明底，未加贴纸边）
    shiroko_sticker.png         贴纸版 · 睁眼
    shiroko_sticker_blink.png   贴纸版 · 闭眼（眨眼/睡觉）
    shiroko_sticker_happy.png   贴纸版 · 弯眼笑
    shiroko_sticker_surprise.png 贴纸版 · 惊讶
"""
import os

import cv2
import numpy as np
from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets")
SRC = os.path.join(ASSETS, "source.png")


# ---------------------------------------------------------------- 抠图
def cutout():
    """GrabCut 抠图。矩形留 2px 边，避免把左侧头发切掉。"""
    bgr = cv2.imread(SRC, cv2.IMREAD_COLOR)
    h, w = bgr.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    rect = (2, 2, w - 5, h - 5)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(bgr, mask, rect, bgd, fgd, 6, cv2.GC_INIT_WITH_RECT)

    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    # 闭运算补洞，再取最大连通域
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8), iterations=2)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(fg, 8)
    if n > 1:
        idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        fg = np.where(lab == idx, 255, 0).astype(np.uint8)
    # 填充内部空洞
    ff = fg.copy()
    hh, ww = fg.shape
    m2 = np.zeros((hh + 2, ww + 2), np.uint8)
    cv2.floodFill(ff, m2, (0, 0), 255)
    fg = fg | cv2.bitwise_not(ff)

    # 收缩 2px + 羽化，去掉原图白边
    fg = cv2.erode(fg, np.ones((5, 5), np.uint8), iterations=1)
    alpha = cv2.GaussianBlur(fg, (0, 0), 1.0)
    return bgr, alpha


# ---------------------------------------------------------------- 眼睛/嘴巴定位
def find_eyes(bgr, alpha):
    """用 HSV 找蓝色虹膜，返回左右眼中心与半径。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (100, 60, 40), (135, 255, 255))
    m = cv2.bitwise_and(m, m, mask=(alpha > 128).astype(np.uint8) * 255)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    blobs = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area < 400:
            continue
        blobs.append((area, int(cent[i][0]), int(cent[i][1]), int(bw), int(bh)))
    blobs.sort(reverse=True)
    blobs = blobs[:2]
    blobs.sort(key=lambda b: b[1])
    return blobs          # [(area, cx, cy, w, h), ...] 左眼在前


# ---------------------------------------------------------------- 眼睛绘制
def close_eyes(bgr, alpha, blobs, curve="calm"):
    """先把眼睛区域 inpaint 成皮肤，再画闭眼弧线。"""
    out = bgr.copy()
    eye_mask = np.zeros(bgr.shape[:2], np.uint8)
    for area, cx, cy, bw, bh in blobs:
        # 稍微放大一点，确保盖住睫毛和眼白
        cv2.ellipse(eye_mask, (cx, cy), (int(bw * 0.78), int(bh * 0.80)),
                    0, 0, 360, 255, -1)
    eye_mask = cv2.dilate(eye_mask, np.ones((5, 5), np.uint8), iterations=1)
    eye_mask = cv2.bitwise_and(eye_mask, (alpha > 200).astype(np.uint8) * 255)
    out = cv2.inpaint(out, eye_mask, 12, cv2.INPAINT_TELEA)

    # 画闭眼弧线
    for k, (area, cx, cy, bw, bh) in enumerate(blobs):
        half = int(bw * 0.62)
        if curve == "calm":       # 睡觉/平静：向下弯的弧
            dip = int(bh * 0.16)
            p0 = (cx - half, cy - int(bh * 0.04))
            p1 = (cx, cy + dip)
            p2 = (cx + half, cy - int(bh * 0.04))
        else:                     # 开心：向上弯 ^
            dip = int(bh * 0.20)
            p0 = (cx - half, cy + int(bh * 0.10))
            p1 = (cx, cy - dip)
            p2 = (cx + half, cy + int(bh * 0.10))
        pts = []
        for t in np.linspace(0, 1, 40):
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            pts.append((x, y))
        pts = np.array(pts, np.int32).reshape(-1, 1, 2)
        cv2.polylines(out, [pts], False, (46, 42, 44), 7, cv2.LINE_AA)
        # 外眼角小睫毛
        ex, ey = p2 if cx < bgr.shape[1] / 2 else p0
        cv2.line(out, (ex, ey), (ex + (10 if ex > cx else -10), ey - 9),
                 (46, 42, 44), 5, cv2.LINE_AA)
    return out


# ---------------------------------------------------------------- 贴纸化
def make_sticker(bgr, alpha, pad=40):
    """白描边 + 灰蓝细边 + 投影，输出 RGBA。"""
    h, w = alpha.shape
    canvas_w, canvas_h = w + pad * 2, h + pad * 2

    def place(arr, fill=0):
        if arr.ndim == 3:
            out = np.full((canvas_h, canvas_w, arr.shape[2]), fill, arr.dtype)
        else:
            out = np.full((canvas_h, canvas_w), fill, arr.dtype)
        out[pad:pad + h, pad:pad + w] = arr
        return out

    a = place(alpha).astype(np.float32) / 255.0

    def ring(px):
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (px * 2 + 1, px * 2 + 1))
        d = cv2.dilate((a * 255).astype(np.uint8), k)
        return cv2.GaussianBlur(d, (0, 0), 0.8).astype(np.float32) / 255.0

    white = ring(11)
    inner = ring(4)

    rgba = np.zeros((canvas_h, canvas_w, 4), np.uint8)
    rgb = np.zeros((canvas_h, canvas_w, 3), np.float32)
    al = np.zeros((canvas_h, canvas_w), np.float32)

    # 1. 投影
    sh = np.zeros_like(white)
    sh[3:, 6:] = white[:-3, :-6]
    sh = cv2.GaussianBlur(sh, (0, 0), 9) * 0.32
    rgb[:] = (60, 62, 70)
    al[:] = sh

    # 2. 白框
    m = white > 0.02
    rgb[m] = (255, 255, 255)
    al[m] = np.maximum(al[m], white[m])

    # 3. 灰蓝细边
    m = inner > 0.02
    rgb[m] = (170, 186, 196)     # BGR
    al[m] = np.maximum(al[m], inner[m])

    # 4. 角色本体
    a_full = place(alpha).astype(np.float32) / 255.0
    src_bgr = place(bgr)
    for c in range(3):
        rgb[:, :, c] = rgb[:, :, c] * (1 - a_full) + src_bgr[:, :, c].astype(np.float32) * a_full
    al = al * (1 - a_full) + a_full

    rgba[:, :, :3] = np.clip(rgb[:, :, ::-1], 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(al * 255, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def main():
    bgr, alpha = cutout()
    base_rgba = np.dstack([cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), alpha])
    Image.fromarray(base_rgba, "RGBA").save(os.path.join(ASSETS, "shiroko_base.png"))

    blobs = find_eyes(bgr, alpha)
    print("眼睛定位:", blobs)

    make_sticker(bgr, alpha).save(os.path.join(ASSETS, "shiroko_sticker.png"))
    make_sticker(close_eyes(bgr, alpha, blobs, "calm"), alpha).save(
        os.path.join(ASSETS, "shiroko_sticker_blink.png"))
    make_sticker(close_eyes(bgr, alpha, blobs, "happy"), alpha).save(
        os.path.join(ASSETS, "shiroko_sticker_happy.png"))
    print("done")


if __name__ == "__main__":
    main()
