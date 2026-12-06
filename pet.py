# -*- coding: utf-8 -*-
"""
砂狼白子 Q版 桌面宠物 v3

v3 新增「动作系统」：
- 待机小动作：摇摆 / 左右张望 / 伸懒腰(眯眼) / 歪头 / 原地小跳
- 走路溜达：随机沿任务栏上方横移，走动时有踏步起伏 + 身体摆动，会转身
- 落地挤压：拖拽松手、走路停下、跳完落地都会挤压回弹
- 开心：摸头或双击时头顶飘心 + 弹跳 + 轻微摇摆
- 摸头：鼠标停在头顶区域 0.5 秒触发开心反应
- 挣扎：被拎起来时会小幅晃动
- 右键点形象也能弹出菜单

v2 已有：贴纸化渲染、拖拽物理、点击台词气泡、待机睡觉 Zzz、视线跟随、托盘菜单
"""
import os
import sys
import json
import math
import random

import ctypes

from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui import (QPixmap, QPainter, QIcon, QAction, QColor, QFont,
                           QPainterPath, QPen, QBrush, QFontMetrics,
                           QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget, QSystemTrayIcon, QMenu

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets")
CONFIG_PATH = os.path.join(BASE, "pet_config.json")

# 演示模式：python pet.py --demo  会依次播放所有动作，方便预览
DEMO = "--demo" in sys.argv

user32 = ctypes.windll.user32


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


LINES = [
    # 日常
    "老师，今天也要加油哦。",
    "嗯……这个任务，我能完成。",
    "我在盯着你打字呢。",
    "别偷懒，我看到了。",
    "这个键按错了哦。",
    "嗯？有什么事吗，老师。",
    "休息一下也没关系。",
    "已经坐了很久了，站起来动一动。",
    "老师，肩膀借我靠一下。",
    "我不太会说话，但我会一直在这里。",
    "今天的天气，适合出门。",
    "窗外的声音，有点吵。",
    # 便利店 / 吃的
    "要一起去便利店吗？",
    "便利店的关东煮，第二份半价。",
    "我买了两个饭团，一个给你。",
    "冰箱里有牛奶，记得喝。",
    "肚子饿的话，效率会下降的。",
    "热可可，加双份糖。",
    # 战斗 / 训练
    "今天也一起战斗吧！",
    "我可是很擅长射击的。",
    "准星再稳一点就好了。",
    "妨碍任务的东西，排除掉就好。",
    "枪要定期保养，工具也一样。",
    "体力是基础，别熬夜。",
    "弹药带够了吗？",
    "掩体后面，比较安全。",
    # 骑车
    "等下有骑行训练，老师要来吗？",
    "骑车上坡的时候，什么都不要想。",
    "风很大的时候，反而很清醒。",
    "下坡要收力，不然会摔。",
    # 关心
    "眼睛干的话，闭一会儿。",
    "水杯空了，去接一点吧。",
    "任务做不完也没关系，明天继续。",
    "你看起来有点累。",
    "我在这里，不用一个人扛。",
    "深呼吸，慢慢来。",
    # 白子式发言
    "嗯。这个方案，很有效率。",
    "……沉默也是回答的一种。",
    "如果迷路了，就回到起点。",
    "把复杂的事拆开，就不复杂了。",
    "老师，你的呼吸乱了。",
    "刚刚那句话，我记下来了。",
    "偷懒被我抓到，要接受惩罚。",
    "再摸头的话……我会当真的。",
    "这不是命令，是建议。",
    "我没有在发呆，只是在等。",
]

PAT_LINES = [
    "唔…嗯。",
    "再摸一会儿也可以。",
    "别、别摸太久……",
    "……舒服。",
    "头发会乱的。",
    "老师的手，很暖。",
    "只准摸三下。",
    "再摸的话，我会当真的。",
]

WALK_LINES = [
    "去那边看看。",
    "散步时间。",
    "嗯，巡逻一下。",
    "检查一下周围。",
    "稍微走一走。",
]


def any_key_pressed():
    keys = [0x20, 0x0D, 0x1B, 0x10, 0x11, 0x12, 0x09, 0x08,
            0x25, 0x26, 0x27, 0x28]
    keys += list(range(0x30, 0x3A))
    keys += list(range(0x41, 0x5B))
    for vk in keys:
        if user32.GetAsyncKeyState(vk) & 0x8000:
            return True
    return False


def heart_path(size):
    """以 (0,0) 为中心、size 为宽度的爱心路径。"""
    w = float(size)
    h = float(size) * 0.92
    p = QPainterPath()
    p.moveTo(0, h * 0.44)
    p.cubicTo(-w * 0.66, -h * 0.10, -w * 0.36, -h * 0.66, 0, -h * 0.24)
    p.cubicTo(w * 0.36, -h * 0.66, w * 0.66, -h * 0.10, 0, h * 0.44)
    p.closeSubpath()
    return p


class Bubble:
    """简单的台词气泡，带生命周期。"""
    def __init__(self, text, duration_ms=2600):
        self.text = text
        self.life = duration_ms
        self.max_life = duration_ms

    def tick(self, dt):
        self.life -= dt
        return self.life > 0


class ShirokoPet(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setWindowTitle("砂狼白子 Q版桌宠")

        self.pix_normal = QPixmap(os.path.join(ASSETS, "shiroko_sticker.png"))
        self.pix_blink = QPixmap(os.path.join(ASSETS, "shiroko_sticker_blink.png"))
        self.pix_sleepy = QPixmap(os.path.join(ASSETS, "shiroko_sticker_sleepy.png"))
        self.pix_happy = QPixmap(os.path.join(ASSETS, "shiroko_sticker_happy.png"))
        if self.pix_normal.isNull():
            raise SystemExit("找不到 assets/shiroko_sticker.png")
        if self.pix_blink.isNull():
            self.pix_blink = self.pix_normal
        if self.pix_sleepy.isNull():
            self.pix_sleepy = self.pix_blink
        if self.pix_happy.isNull():
            self.pix_happy = self.pix_blink

        self.scale = 0.30
        self.disp_w = int(self.pix_normal.width() * self.scale)
        self.disp_h = int(self.pix_normal.height() * self.scale)

        # 额外空间：上方留给气泡，左右留给倾斜，下方只留一点点（让她贴近任务栏）
        self.pad_x = 40
        self.pad_top = 96
        self.pad_bottom = 8
        self.resize(self.disp_w + self.pad_x * 2,
                    self.disp_h + self.pad_top + self.pad_bottom)

        # ---- 状态 ----
        self.blinking = False
        self.sleeping = False
        self.idle_ms = 0
        self.happy_ms = 0
        self.pat_ms = 0

        # ---- 物理 ----
        self.offset = QPointF(0, 0)     # 相对锚点的偏移（拖拽/惯性）
        self.vel = QPointF(0, 0)
        self.anchor = QPoint(0, 0)      # 静止时的窗口位置
        self.tilt = 0.0
        self.tilt_vel = 0.0
        self.stretch = 0.0
        self.hop = 0.0
        self.hop_vel = 0.0
        self.squash = 0.0               # 负=压扁，正=拉长
        self.squash_vel = 0.0
        self.phase = 0.0
        # 视线偏移（朝鼠标）
        self.gaze_x = 0.0
        self.gaze_y = 0.0

        # ---- 动作系统 ----
        self.action = None              # 当前小动作名
        self.action_t = 0
        self.action_dur = 1000
        self.action_sign = 1
        self.next_action_ms = random.randint(2500, 6000)
        self.sway_x = 0.0               # 左右摇摆位移
        self.act_tilt = 0.0             # 动作附加倾斜
        self.act_stretch = 0.0          # 动作附加拉伸
        self.look_bias = 0.0            # 张望时的视线偏移
        # 走路
        self.walking = False
        self.walk_target = 0
        self.walk_phase = 0.0
        self.walk_bob = 0.0
        self.walk_cd = 0                 # 两次溜达之间的冷却（毫秒）
        self.returning = False           # 当前这趟是"走回家"
        self.return_pending = False      # 溜达完，等着走回家
        self.return_ms = 0
        # 粒子（飘心）
        self.particles = []

        # 演示模式
        self.demo = DEMO
        self.demo_ms = 0
        self.demo_idx = 0
        self.demo_seq = ["sway", "look", "stretch", "tilt", "hop", "happy", "walk"]

        # ---- 交互 ----
        self.dragging = False
        self.drag_hist = []
        self.press_global = QPoint(0, 0)
        self.moved_dist = 0
        self.bubble = None

        # ---- 默认位置（可配置，存在 pet_config.json）----
        self.cfg = load_config()
        self.home = self.resolve_home()

        self.go_home()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

        self.blink_timer = QTimer(self)
        self.blink_timer.timeout.connect(self.do_blink)
        self.blink_timer.start(3200)

        self.key_was_down = False
        self.key_timer = QTimer(self)
        self.key_timer.timeout.connect(self.check_keys)
        self.key_timer.start(70)

        self.build_tray()

    # ---------------- 定位 ----------------
    def default_home(self):
        """出厂默认位置：右下角。"""
        scr = QApplication.primaryScreen().availableGeometry()
        margin = 2
        x = scr.right() - self.width() - margin
        y = scr.bottom() - self.height() - margin
        return QPoint(x, y)

    def resolve_home(self):
        """读取配置里的默认位置；没有或越界就回落到右下角。"""
        hx = self.cfg.get("home_x")
        hy = self.cfg.get("home_y")
        if isinstance(hx, int) and isinstance(hy, int):
            scr = QApplication.primaryScreen().availableGeometry()
            hx = max(scr.left() + 2, min(hx, scr.right() - self.width() - 2))
            hy = max(scr.top() + 2, min(hy, scr.bottom() - self.height() - 2))
            return QPoint(hx, hy)
        return self.default_home()

    def go_home(self):
        self.anchor = QPoint(self.home)
        self.offset = QPointF(0, 0)
        self.vel = QPointF(0, 0)
        self.walking = False
        self.returning = False
        self.return_pending = False
        self.action = None
        self.move(self.anchor)

    def set_home_here(self):
        """把当前所在位置设为默认位置，并写入配置文件。"""
        self.home = QPoint(self.anchor)
        self.cfg["home_x"] = self.home.x()
        self.cfg["home_y"] = self.home.y()
        save_config(self.cfg)
        self.say("嗯，这里就是我的位置了。")

    def reset_home(self):
        """恢复出厂默认（右下角）。"""
        self.home = self.default_home()
        self.cfg.pop("home_x", None)
        self.cfg.pop("home_y", None)
        save_config(self.cfg)
        self.go_home()
        self.say("回到右下角了。")

    # ---------------- 托盘 ----------------
    def build_tray(self):
        self.tray = QSystemTrayIcon(QIcon(self.pix_normal), self)
        self.menu = QMenu()
        act_top = QAction("始终置顶", self, checkable=True)
        act_top.setChecked(True)
        act_top.triggered.connect(self.toggle_top)
        act_walk = QAction("让她溜达一圈", self)
        act_walk.triggered.connect(self.start_walk)
        act_happy = QAction("开心一下", self)
        act_happy.triggered.connect(lambda: self.make_happy())
        act_set_home = QAction("把当前位置设为默认位置", self)
        act_set_home.triggered.connect(self.set_home_here)
        act_go_home = QAction("回到默认位置", self)
        act_go_home.triggered.connect(self.go_home)
        act_reset = QAction("默认位置恢复为右下角", self)
        act_reset.triggered.connect(self.reset_home)
        act_say = QAction("让她说句话", self)
        act_say.triggered.connect(lambda: self.say())
        act_hide = QAction("隐藏 / 显示", self)
        act_hide.triggered.connect(self.toggle_visible)
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(QApplication.quit)

        self.menu.addAction(act_top)
        self.menu.addAction(act_walk)
        self.menu.addAction(act_happy)
        self.menu.addSeparator()
        self.menu.addAction(act_set_home)
        self.menu.addAction(act_go_home)
        self.menu.addAction(act_reset)
        self.menu.addSeparator()
        self.menu.addAction(act_say)
        self.menu.addAction(act_hide)
        self.menu.addSeparator()
        self.menu.addAction(act_quit)
        self.tray.setContextMenu(self.menu)
        self.tray.setToolTip("砂狼白子 Q版桌宠")
        self.tray.show()

    def toggle_top(self, checked):
        flags = self.windowFlags()
        if checked:
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.show()

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()

    def contextMenuEvent(self, ev):
        self.menu.exec(ev.globalPos())

    # ---------------- 气泡 ----------------
    def say(self, text=None):
        self.bubble = Bubble(text or random.choice(LINES))
        self.wake_up()
        self.update()

    # ---------------- 主循环 ----------------
    def tick(self):
        dt = 16
        self.phase += 0.05
        self.idle_ms += dt
        if self.walk_cd > 0:
            self.walk_cd -= dt

        # 每帧重置动作附加量，由行为状态机重新填充
        self.sway_x = 0.0
        self.act_tilt = 0.0
        self.act_stretch = 0.0
        self.look_bias = 0.0

        self.update_behavior(dt)

        # 开心时额外摇摆
        if self.happy_ms > 0:
            self.act_tilt += math.sin(self.phase * 3.2) * 4.5
            self.sway_x += math.sin(self.phase * 2.1) * 3.0

        # ---- 惯性 + 弹簧回位（无重力） ----
        if not self.dragging:
            self.vel *= 0.90
            self.offset += self.vel * 0.6
            self.offset += QPointF(-self.offset.x() * 0.16,
                                   -self.offset.y() * 0.16)
            if abs(self.offset.x()) < 0.4 and abs(self.offset.y()) < 0.4:
                self.offset = QPointF(0, 0)
                self.vel = QPointF(0, 0)
            scr = QApplication.primaryScreen().availableGeometry()
            self.offset.setX(max(scr.left() + 4 - self.anchor.x(),
                                 min(self.offset.x(),
                                     scr.right() - 4 - self.anchor.x() - self.width())))
            self.offset.setY(max(scr.top() + 4 - self.anchor.y(),
                                 min(self.offset.y(),
                                     scr.bottom() - 4 - self.anchor.y() - self.height())))

        # 倾斜回正（限制最大角度，避免连续按键把身体压成斜的）
        self.tilt += self.tilt_vel
        self.tilt_vel *= 0.92
        self.tilt *= 0.90
        self.tilt = max(-8.0, min(8.0, self.tilt))
        # 拖拽拉伸回弹
        self.stretch *= 0.86
        # 跳跃弹簧
        self.hop_vel += (-self.hop) * 0.22
        self.hop_vel *= 0.80
        self.hop += self.hop_vel
        # 挤压弹簧（会过冲产生回弹）
        self.squash_vel += (-self.squash) * 0.30
        self.squash_vel *= 0.72
        self.squash += self.squash_vel

        # 头部朝鼠标方向轻转
        if not self.dragging:
            self.update_gaze()
        else:
            self.gaze_x += (0 - self.gaze_x) * 0.2
            self.gaze_y += (0 - self.gaze_y) * 0.2

        # 待机睡觉
        if (self.idle_ms > 60000 and not self.sleeping and not self.demo
                and not self.dragging and not self.walking and not self.action):
            self.sleeping = True
            self.blinking = True

        # 粒子
        self.update_particles(dt)

        # 气泡
        if self.bubble and not self.bubble.tick(dt):
            self.bubble = None

        # 应用位置
        if not self.dragging:
            self.move(self.anchor.x() + int(self.offset.x()),
                      self.anchor.y() + int(self.offset.y()))

        self.update()

    # ---------------- 行为状态机 ----------------
    def update_behavior(self, dt):
        if self.demo and not self.dragging and not self.action and not self.walking:
            self.demo_ms += dt
            if self.demo_ms > 2400:
                self.demo_ms = 0
                kind = self.demo_seq[self.demo_idx % len(self.demo_seq)]
                self.demo_idx += 1
                self.play(kind)

        if self.happy_ms > 0:
            self.happy_ms -= dt
            # 开心期间持续少量飘心
            if self.happy_ms % 420 < dt:
                self.spawn_hearts(1)

        self.update_pat(dt)

        if self.dragging:
            # 被拎起来：小幅挣扎
            self.act_tilt += math.sin(self.phase * 4.2) * 3.2
            return

        if self.walking:
            self.step_walk(dt)
            return

        if self.sleeping:
            return

        if self.action:
            self.action_t += dt
            prog = min(1.0, self.action_t / float(self.action_dur))
            self.apply_action(prog)
            if prog >= 1.0:
                self.end_action()
            return

        # 溜达完了：歇一会儿自己走回默认位置
        if self.return_pending and not self.action:
            self.return_ms -= dt
            if self.return_ms <= 0:
                self.return_pending = False
                if abs(self.anchor.x() - self.home.x()) > 3:
                    self.start_walk(announce=False,
                                    target=self.home.x(), returning=True)
                    return

        # 空闲：倒计时触发下一个动作
        if self.happy_ms <= 0:
            self.next_action_ms -= dt
            if self.next_action_ms <= 0:
                self.start_idle_action()

    def update_pat(self, dt):
        """鼠标停在头顶区域 → 摸头反应。"""
        if self.dragging or self.sleeping:
            self.pat_ms = 0
            return
        pt = self.cursor().pos()
        cx = self.x() + self.width() / 2.0
        top = self.y() + self.pad_top + self.disp_h * 0.02
        bot = self.y() + self.pad_top + self.disp_h * 0.52
        half = self.disp_w * 0.42
        if cx - half < pt.x() < cx + half and top < pt.y() < bot:
            self.pat_ms += dt
            if self.pat_ms > 480 and self.happy_ms <= 0:
                self.make_happy(pat=True)
        else:
            self.pat_ms = max(0, self.pat_ms - dt * 2)

    # ---------------- 小动作 ----------------
    def play(self, kind):
        """播放一个具名动作。"""
        if kind == "walk":
            self.start_walk()
            return
        if kind == "happy":
            self.make_happy()
            return
        if kind not in ("sway", "look", "stretch", "tilt", "hop"):
            return
        self.action = kind
        self.action_t = 0
        self.action_dur = {"sway": 1700, "look": 1900, "stretch": 1500,
                           "tilt": 1600, "hop": 900}[kind]
        self.action_sign = random.choice([-1, 1])
        if kind == "hop":
            self.hop_vel = -3.2

    def start_idle_action(self):
        pool = ["sway", "sway", "look", "look", "stretch", "tilt", "hop"]
        # 溜达有冷却，且只占很小权重，平时基本待在原地
        if self.walk_cd <= 0:
            pool.append("walk")
        self.play(random.choice(pool))

    def apply_action(self, prog):
        s = self.action_sign
        if self.action == "sway":
            self.sway_x = math.sin(prog * math.pi * 2) * 7.0 * s
            self.act_tilt = math.sin(prog * math.pi * 2) * 2.5 * s
        elif self.action == "look":
            self.look_bias = math.sin(prog * math.pi * 2) * 11.0 * s
            self.act_tilt = math.sin(prog * math.pi * 2) * 3.5 * s
        elif self.action == "stretch":
            env = math.sin(prog * math.pi)
            self.act_stretch = env * 0.16
            self.blinking = (0.28 < prog < 0.72)   # 伸懒腰眯眼
        elif self.action == "tilt":
            env = math.sin(prog * math.pi)
            self.act_tilt = env * 8.0 * s
            self.sway_x = env * 4.0 * s
        # hop 由 hop_vel 驱动，无需逐帧计算

    def end_action(self):
        if self.action == "stretch":
            self.blinking = False
        self.action = None
        self.next_action_ms = random.randint(3500, 8000)

    # ---------------- 走路 ----------------
    def start_walk(self, announce=True, target=None, returning=False):
        if self.dragging:
            return
        scr = QApplication.primaryScreen().availableGeometry()
        lo = scr.left() + 2
        hi = scr.right() - self.width() - 2
        home_x = self.home.x()

        if target is None:
            # 溜达：在默认位置附近挑一个点，走完会自动回去
            wlo = max(lo, home_x - 380)
            whi = min(hi, home_x + 140)
            if whi <= wlo + 40:
                return
            cur = self.anchor.x()
            target = cur
            for _ in range(16):
                t = random.randint(wlo, whi)
                if abs(t - cur) > 130:
                    target = t
                    break
            self.returning = False
        else:
            target = max(lo, min(hi, target))
            self.returning = returning

        self.return_pending = False
        self.walk_target = target
        self.walking = True
        self.action = None
        self.idle_ms = 0
        if not returning:
            self.walk_cd = 90000      # 溜达完至少隔 90 秒才会再走
        self.wake_up()
        if announce and random.random() < 0.6:
            self.say(random.choice(WALK_LINES))

    def step_walk(self, dt):
        dx = self.walk_target - self.anchor.x()
        if abs(dx) <= 3:
            self.anchor.setX(self.walk_target)
            self.walking = False
            self.walk_bob = 0.0
            self.squash = -0.13          # 停下时轻轻一沉
            self.squash_vel = 0.0
            self.next_action_ms = random.randint(3500, 8000)
            if self.returning:
                # 已经回到家
                self.returning = False
                self.return_pending = False
            else:
                # 溜达完，待一会儿再自己走回默认位置
                self.return_pending = True
                self.return_ms = random.randint(1200, 2400)
            return
        d = 1 if dx > 0 else -1
        self.anchor.setX(self.anchor.x() + d * 2.6)
        self.walk_phase += 0.30
        self.walk_bob = -abs(math.sin(self.walk_phase)) * 4.5
        self.act_tilt += math.sin(self.walk_phase) * 3.0 * d
        self.idle_ms = 0

    # ---------------- 开心 / 粒子 ----------------
    def make_happy(self, pat=False):
        self.happy_ms = 2200
        self.pat_ms = 0
        self.hop_vel -= 2.6
        self.spawn_hearts(3)
        self.wake_up()
        if pat and random.random() < 0.45:
            self.say(random.choice(PAT_LINES))

    def spawn_hearts(self, n):
        cx = self.width() / 2.0
        cy = self.pad_top + self.disp_h * 0.16
        for _ in range(n):
            self.particles.append({
                "x": cx + random.uniform(-self.disp_w * 0.34, self.disp_w * 0.34),
                "y": cy + random.uniform(-8, 22),
                "vx": random.uniform(-0.55, 0.55),
                "vy": random.uniform(-1.7, -1.0),
                "life": 0,
                "max": random.randint(900, 1500),
                "size": random.randint(11, 17),
                "hue": random.choice([(240, 118, 150), (245, 140, 168), (235, 100, 135)]),
            })

    def update_particles(self, dt):
        alive = []
        for q in self.particles:
            q["life"] += dt
            if q["life"] >= q["max"]:
                continue
            q["x"] += q["vx"]
            q["y"] += q["vy"]
            q["vy"] *= 0.985
            q["vx"] *= 0.99
            alive.append(q)
        self.particles = alive

    def draw_particles(self, p):
        for q in self.particles:
            ratio = q["life"] / float(q["max"])
            if ratio < 0.15:
                a = int(255 * (ratio / 0.15))
            elif ratio > 0.7:
                a = int(255 * (1 - (ratio - 0.7) / 0.3))
            else:
                a = 255
            a = max(0, min(255, a))
            grow = 0.75 + 0.25 * min(1.0, ratio * 4)
            r, g, b = q["hue"]
            p.save()
            p.translate(q["x"], q["y"])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(r, g, b, a))
            p.drawPath(heart_path(q["size"] * grow))
            p.restore()

    # ---------------- 视线 / 眨眼 / 按键 ----------------
    def wake_up(self):
        self.idle_ms = 0
        if self.sleeping:
            self.sleeping = False
            self.blinking = False

    def update_gaze(self):
        """让形象朝鼠标方向轻微偏移/倾斜，产生'在看你'的感觉。"""
        try:
            pt = self.cursor().pos()
        except Exception:
            return
        cx = self.x() + self.width() / 2
        cy = self.y() + self.pad_top + self.disp_h / 2
        dx = pt.x() - cx
        dy = pt.y() - cy
        dist = max(1.0, math.hypot(dx, dy))
        nx = dx / dist
        ny = dy / dist
        strength = max(0.0, min(1.0, 1.0 - dist / 900.0))
        tx = nx * 7.0 * strength
        ty = ny * 5.0 * strength
        self.gaze_x += (tx - self.gaze_x) * 0.10
        self.gaze_y += (ty - self.gaze_y) * 0.10

    def do_blink(self):
        if self.sleeping or self.action == "stretch":
            return
        self.blinking = True
        self.update()
        QTimer.singleShot(130, self.end_blink)

    def end_blink(self):
        if self.action != "stretch":
            self.blinking = False
        self.update()
        self.blink_timer.start(random.randint(2400, 5600))

    def check_keys(self):
        down = any_key_pressed()
        if down and not self.key_was_down:
            self.wake_up()
            self.hop_vel -= 0.9
            self.tilt_vel += random.choice([-0.12, 0.12])
        self.key_was_down = down

    # ---------------- 绘制 ----------------
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)

        if self.sleeping:
            pix = self.pix_sleepy
        elif self.happy_ms > 0:
            pix = self.pix_happy
        elif self.blinking:
            pix = self.pix_blink
        else:
            pix = self.pix_normal

        breath = math.sin(self.phase) * 2.0
        if self.sleeping:
            breath = math.sin(self.phase * 0.35) * 3.0

        cx = self.width() / 2.0 + self.sway_x
        # 以"脚底"为支点：旋转和挤压都不会往屏幕下方溢出，
        # 所以下方只留 6px 就能让她贴着任务栏，不会像原来那样悬空。
        base_y = (self.pad_top + self.disp_h + breath
                  + self.hop + self.walk_bob)

        # 挤压 / 拉伸
        stretch = self.stretch + self.act_stretch
        sx = 1.0 - stretch * 0.5 - self.squash * 0.60
        sy = 1.0 + stretch + self.squash

        p.save()
        p.translate(cx + self.gaze_x, base_y + self.gaze_y)
        p.rotate(self.tilt + self.act_tilt + self.gaze_x * 0.35)
        p.scale(sx, sy)
        p.translate(-self.disp_w / 2.0, -self.disp_h)
        p.drawPixmap(0, 0, self.disp_w, self.disp_h, pix)

        # 开心 / 被摸头时在脸颊上加一层腮红，让表情更有层次
        blush = 0.0
        if self.happy_ms > 0:
            blush = min(1.0, self.happy_ms / 400.0)
        if blush > 0:
            self.draw_blush(p, blush)
        p.restore()

        cy = base_y - self.disp_h / 2.0     # 形象中心，给 Zzz / 气泡定位用

        # 睡觉 Zzz
        if self.sleeping:
            self.draw_zzz(p, cx, cy)

        # 飘心
        self.draw_particles(p)

        # 气泡
        if self.bubble:
            self.draw_bubble(p, self.width() / 2.0, cy - self.disp_h / 2 - 6)

    def draw_blush(self, p, k):
        """在左右脸颊叠一层柔和的粉色，k 为强度 0~1。"""
        p.save()
        p.setPen(Qt.NoPen)
        for fx in (0.300, 0.640):
            cx = self.disp_w * fx
            cy = self.disp_h * 0.600
            r = self.disp_w * 0.058
            g = QRadialGradient(QPointF(cx, cy), r)
            g.setColorAt(0.0, QColor(255, 132, 156, int(120 * k)))
            g.setColorAt(0.5, QColor(255, 146, 168, int(58 * k)))
            g.setColorAt(1.0, QColor(255, 160, 180, 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(cx, cy), r, r * 0.70)
        p.restore()

    def draw_zzz(self, p, cx, cy):
        p.save()
        t = self.phase * 0.9
        base_x = cx + self.disp_w * 0.28
        base_y = cy - self.disp_h * 0.30
        for i in range(3):
            ph = (t + i * 0.9) % 2.7
            alpha = int(230 * max(0.0, 1 - ph / 2.7))
            size = 10 + int(ph * 4)
            f = QFont("Segoe UI", size, QFont.Bold)
            p.setFont(f)
            p.setPen(QColor(120, 150, 200, alpha))
            p.drawText(QPointF(base_x + ph * 9, base_y - ph * 16), "Z")
        p.restore()

    def draw_bubble(self, p, cx, tip_y):
        text = self.bubble.text
        font = QFont("Microsoft YaHei UI", 10)
        p.setFont(font)
        fm = QFontMetrics(font)
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        pad_x, pad_y = 14, 9
        bw = tw + pad_x * 2
        bh = th + pad_y * 2

        ratio = self.bubble.life / self.bubble.max_life
        alpha = 255 if ratio > 0.2 else int(255 * (ratio / 0.2))

        bx = cx - bw / 2
        by = tip_y - bh - 12
        bx = max(6, min(bx, self.width() - bw - 6))
        by = max(6, by)

        r = 12
        rect = QRectF(bx, by, bw, bh)

        # 尖角三角形（上边略伸进气泡内部）
        tail = QPainterPath()
        tail.moveTo(cx - 9, by + bh - 7)
        tail.lineTo(cx, by + bh + 13)
        tail.lineTo(cx + 9, by + bh - 7)
        tail.closeSubpath()

        pen = QPen(QColor(140, 165, 205, alpha), 2)
        brush = QBrush(QColor(255, 255, 255, alpha))

        # 先画气泡主体
        p.setPen(pen)
        p.setBrush(brush)
        p.drawRoundedRect(rect, r, r)

        # 再画尖角：裁剪到气泡下沿以下，白色填充自然覆盖接缝处的描边
        p.save()
        p.setClipRect(QRectF(bx - 6, by + bh - 1, bw + 12, 48))
        p.setPen(pen)
        p.setBrush(brush)
        p.drawPath(tail)
        p.restore()

        p.setPen(QColor(70, 85, 110, alpha))
        p.drawText(rect, Qt.AlignCenter, text)

    # ---------------- 交互 ----------------
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.dragging = True
            self.walking = False
            self.return_pending = False   # 手动拎起来了，就别自己走回去
            self.returning = False
            self.action = None
            self.drag_hist = []
            self.press_global = ev.globalPosition().toPoint()
            self.moved_dist = 0
            self.drag_offset = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.wake_up()
            ev.accept()

    def mouseMoveEvent(self, ev):
        if self.dragging:
            gp = ev.globalPosition().toPoint()
            self.moved_dist = max(self.moved_dist,
                                  (gp - self.press_global).manhattanLength())
            self.move(gp - self.drag_offset)
            self.drag_hist.append((gp.x(), gp.y()))
            if len(self.drag_hist) > 6:
                self.drag_hist.pop(0)
            if len(self.drag_hist) >= 2:
                dx = self.drag_hist[-1][0] - self.drag_hist[0][0]
                self.tilt = max(-10, min(10, dx * 0.6))
                self.stretch = min(0.18, abs(dx) * 0.004)
            ev.accept()

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.dragging = False
            self.anchor = self.pos()
            if len(self.drag_hist) >= 2 and self.moved_dist > 8:
                dx = (self.drag_hist[-1][0] - self.drag_hist[0][0]) / len(self.drag_hist)
                dy = (self.drag_hist[-1][1] - self.drag_hist[0][1]) / len(self.drag_hist)
                self.vel = QPointF(dx * 0.8, dy * 0.8)
                # 落地挤压
                self.squash = -0.20
                self.squash_vel = 0.0
            else:
                self.vel = QPointF(0, 0)
                if self.moved_dist <= 8:
                    self.hop_vel -= 2.0
                    self.say()
            self.offset = QPointF(0, 0)
            self.stretch = 0
            ev.accept()

    def mouseDoubleClickEvent(self, ev):
        self.wake_up()
        self.hop_vel -= 3.0
        self.make_happy()
        self.say("诶？要抱抱吗……")
        ev.accept()

    def enterEvent(self, ev):
        if self.sleeping:
            self.wake_up()
        super().enterEvent(ev)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    w = ShirokoPet()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
