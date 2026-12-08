# -*- coding: utf-8 -*-
"""抠图收尾清理：把三套立绘里漏进来的细线 / 小碎片剔掉。

切图脚本按标签分格，格子边界偶尔会蹭到隔壁：
- 细长的竖线（比如表里的分隔条描边，或相邻格的边框）；
- 面积很小的尖点；
- 「偷看」那格右侧的淡色装饰板 + 深色描边。

这个脚本只动 alpha，不碰角色本身。可重复运行（幂等）。

另外两张（expr 的 excited / tsundere）整格白底漏进来了：白底颜色和白发几乎一样，
洪泛会把白发一起吃掉，所以按「近白连通块的包围盒」精确点名删除。
注意 hide / peek_out 下方那条白桌板是原画本身的道具，不能再当背景删。

用法：
    python clean_sprites.py
"""
import os

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
DIRS = ("assets/poses", "assets/poses_expr", "assets/poses_tiger")

# 文件 -> 要删的近白连通块包围盒 (x, y, w, h)，按原始切图坐标点名
PANELS = {
    ("assets/poses_expr", "excited.png"): [(2, 45, 282, 235)],
    ("assets/poses_expr", "tsundere.png"): [(214, 30, 64, 88)],
}
# 文件 -> 要从 alpha 抹掉的标签残留矩形 (x0, y0, x1, y1)，端点含
LABEL_BITS = {
    ("assets/poses_expr", "excited.png"): [(68, 44, 143, 48)],
}
# 文件 -> 要删的独立碎片包围盒（隔壁格蹭进来的半片头发/帽子）
DROP_COMPS = {
    ("assets/poses_expr", "excited.png"): [(2, 128, 16, 43)],
}


def drop_named_component(im, target):
    """按包围盒删掉独立连通块（不碰主角色）。"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(
        (im[:, :, 3] > 12).astype(np.uint8), 8)
    if n <= 1:
        return False
    main = max(range(1, n), key=lambda j: st[j][4])
    for j in range(1, n):
        if j == main:
            continue
        x, y, w, h, _ = st[j]
        if all(abs(int(v) - t) <= 3 for v, t in
               zip((x, y, w, h), target)):
            im[lab == j, 3] = 0
            return True
    return False


def drop_named_panel(im, target):
    """按包围盒找到那一块近白背景并置透明；找不到就什么也不做。"""
    rgb, a = im[:, :, :3], im[:, :, 3]
    near = ((a > 180) & (rgb.min(2) >= 232)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(near, 8)
    for j in range(1, n):
        x, y, w, h, _ = st[j]
        if all(abs(int(v) - t) <= 3 for v, t in
               zip((x, y, w, h), target)):
            im[lab == j, 3] = 0
            return True
    return False


def drop_stray_components(im):
    """去掉细长线和小尖点，保留眼睛高光 / 星星这类贴着角色的小装饰。"""
    a = (im[:, :, 3] > 12).astype(np.uint8)
    n, lab, st, cent = cv2.connectedComponentsWithStats(a, 8)
    if n <= 1:
        return im, 0
    main = max(range(1, n), key=lambda i: st[i][4])
    mx0, mx1 = st[main][0], st[main][0] + st[main][2]
    removed = 0
    for i in range(1, n):
        if i == main:
            continue
        x, y, w, h, area = st[i]
        mu = im[:, :, :3][lab == i].astype(np.int16).mean(0)
        neutral = float(mu.max() - mu.min()) < 25
        thin_line = w <= 5 and h >= 12 and area < 200
        tiny = area <= 10
        # 下半部的灰色小点基本都是切格蹭进来的碎片；
        # 表情符号（星星 / 爱心）在头顶且带颜色，不会被这条规则碰到
        low_neutral = (area <= 40 and neutral and y > im.shape[0] * 0.55)
        # 贴着角色的小高光 / 腮红 / 星星不动
        inside = x >= mx0 - 6 and x + w <= mx1 + 6
        if (thin_line or tiny or low_neutral) and not (inside and not thin_line and not low_neutral):
            im[lab == i, 3] = 0
            removed += 1
    return im, removed


def drop_panel_edge(im):
    """「偷看」右侧那条深色描边 + 剩下的淡色板，从描边处整列砍掉。

    角色描边是灰黑色（通道差很小）；那条线是深紫棕（通道差 > 20），
    而且几乎贯通整格高度，所以「暗 + 有色偏 + 贯通」三个条件一起卡不会误伤角色。
    """
    a = im[:, :, 3]
    cols = np.where((a > 30).any(0))[0]
    if len(cols) == 0:
        return im, False
    x0, x1 = int(cols.min()), int(cols.max())
    h = im.shape[0]
    dark = []
    for x in range(max(x0, x1 - 16), x1 + 1):
        sel = a[:, x] > 30
        if sel.sum() < h * 0.6:
            continue
        mu = im[:, :, :3][:, x][sel].astype(np.int16).mean(0)
        if mu.mean() < 165 and float(mu.max() - mu.min()) > 10:
            dark.append(x)
    if dark:
        # 从最靠左的那条深色描边开始整列砍掉（右边可能还连着淡色板）
        im[:, min(dark):, 3] = 0
        return im, True
    return im, False


def main():
    for d in DIRS:
        folder = os.path.join(ROOT, d)
        if not os.path.isdir(folder):
            continue
        changed = []
        for fn in sorted(os.listdir(folder)):
            if not fn.lower().endswith(".png"):
                continue
            p = os.path.join(folder, fn)
            im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
            if im is None or im.shape[2] != 4:
                continue
            original = im[:, :, 3].copy()
            im, n1 = drop_stray_components(im)
            n2 = 0
            if d == "assets/poses_tiger" and fn == "peek_out.png":
                im, n2 = drop_panel_edge(im)
            n3 = 0
            key = (d, fn)
            for box in PANELS.get(key, ()):
                n3 += int(drop_named_panel(im, box))
            n4 = 0
            for x0, y0, x1, y1 in LABEL_BITS.get(key, ()):
                before = int((im[y0:y1 + 1, x0:x1 + 1, 3] > 0).sum())
                if before:
                    im[y0:y1 + 1, x0:x1 + 1, 3] = 0
                    n4 += before
            n5 = 0
            for box in DROP_COMPS.get(key, ()):
                n5 += int(drop_named_component(im, box))
            if n1 or n2 or n3 or n4 or n5:
                cv2.imwrite(p, im)
                changed.append("%s (线/点 %d, 装饰板 %d, 白底 %d, 标签 %d px, 碎片 %d)"
                               % (fn[:-4], n1, n2, n3, n4, n5))
        print("%s: %d 张修改" % (d, len(changed)))
        for c in changed:
            print("  ", c)


if __name__ == "__main__":
    main()
