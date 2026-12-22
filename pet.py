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
import time
import datetime

import ctypes

from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui import (QPixmap, QPainter, QIcon, QAction, QColor, QFont,
                           QPainterPath, QPen, QBrush, QFontMetrics, QImage,
                           QRadialGradient, QLinearGradient, QPolygonF)
from PySide6.QtWidgets import (QApplication, QWidget, QSystemTrayIcon, QMenu,
                               QPushButton, QLabel, QVBoxLayout, QHBoxLayout,
                               QSizePolicy, QDialog, QComboBox, QPlainTextEdit,
                               QFileDialog, QTableWidget, QTableWidgetItem,
                               QSpinBox, QMessageBox, QCheckBox, QLineEdit,
                               QAbstractItemView)

if getattr(sys, "frozen", False):
    # PyInstaller 打包后：素材在 _internal 里，存档要写在 exe 旁边
    BASE = os.path.dirname(os.path.abspath(sys.executable))
    ASSETS = os.path.join(getattr(sys, "_MEIPASS", BASE), "assets")
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
    ASSETS = os.path.join(BASE, "assets")
CONFIG_PATH = os.path.join(BASE, "pet_config.json")
POSE_DIR = os.path.join(ASSETS, "poses")
SFX_DIR = os.path.join(ASSETS, "sfx")

# ---- 立绘表（assets/poses/*.png，由 make_sheet_assets.py 从总表切出来）----
# 每个姿势都是一张透明 PNG，共用同一块画布、脚底对齐，切换时不会跳位
POSE_NAMES = [
    # 基础状态
    "idle", "blink", "happy", "walk", "talk",
    # 情绪
    "sad", "angry", "cry", "shy", "surprised",
    # 小动作
    "eat", "drink", "pc", "gift", "box", "phone", "fish", "xmas", "desk", "sleigh",
    # 睡姿（每次睡着随机挑一个）
    "sleep_pillow", "sleep_desk", "sleep_sit", "sleep_hug",
    "sleep_tear", "sleep_floor", "sleep_bag", "sleep_clock", "sleep_ground",
]
SLEEP_POSES = [n for n in POSE_NAMES if n.startswith("sleep_")]
# 自带 Zzz 的睡姿，不再额外画飘字
SLEEP_HAS_ZZZ = {"sleep_pillow", "sleep_sit"}
# 待机时会自己玩一会儿的姿势
ANTIC_POSES = ["phone", "fish", "pc", "box", "gift", "xmas", "drink", "desk"]
# 托盘「让她做点什么」子菜单
POSE_MENU = [
    ("pc", "打会儿电脑"),
    ("phone", "刷会儿手机"),
    ("fish", "去钓鱼"),
    ("gift", "抱礼物"),
    ("box", "钻进纸箱"),
    ("xmas", "举 Merry Xmas 牌子"),
    ("drink", "喝点东西"),
    ("desk", "趴桌子上"),
    ("sleigh", "坐雪橇"),
    ("shy", "害羞"),
    ("surprised", "吓一跳"),
    ("sad", "不高兴"),
    ("angry", "生气"),
    ("cry", "哭给你看"),
]

# 第二套形态的菜单（表情版是半身特写，没有道具，标题按实际表情写）
POSE_MENU_EXPR = [
    ("think", "认真想事情"),
    ("serious", "板起脸"),
    ("laugh", "大笑"),
    ("happy2", "超开心"),
    ("smug", "得意"),
    ("tsundere", "傲娇一下"),
    ("excited", "兴奋起来"),
    ("nervous", "紧张"),
    ("scared", "吓一跳"),
    ("speechless", "无语"),
    ("tired", "趴一会儿"),
    ("doze", "打个盹"),
    ("hide", "躲起来"),
    ("peek_out", "探头看你"),
]

# 第三套形态的菜单（虎头帽，半身特写，没有道具）
POSE_MENU_TIGER = [
    ("think", "认真想事情"),
    ("serious", "板起脸"),
    ("laugh", "大笑"),
    ("happy2", "超开心"),
    ("smug", "得意"),
    ("tsundere", "傲娇一下"),
    ("excited", "兴奋起来"),
    ("nervous", "紧张"),
    ("scared", "吓一跳"),
    ("speechless", "无语"),
    ("tired", "有点累"),
    ("doze", "打个瞌睡"),
    ("hide", "躲起来"),
    ("peek_out", "偷看你"),
    ("peek", "探头看你"),
    ("box", "趴在桌上"),
]

# ---- 形态（皮肤 = 一顶帽子）----
# 帽子是画在立绘里的，所以「换帽子」= 换一整套立绘。每套帽子有自己的名字、
# 台词和小动作菜单；换帽子的时候她会针对这顶帽子说一句话。
# map 把「逻辑姿势名」映射到这套图里的文件名；没有 map 的形态直接用同名文件。
# 逻辑名是游戏逻辑里用的：idle / blink / happy / talk / walk / sleigh / eat / angry / sad / cry / shy / surprised
SKINS = {
    "classic": {
        "label": "圣诞帽 · 全身",
        "dir": "poses",
        "sleep": SLEEP_POSES,
        "sleep_zzz": SLEEP_HAS_ZZZ,
        "menu": POSE_MENU,
        "antic": ANTIC_POSES,
        "map": {},
        "roam_pose": "walk",
        "pad_top": 46,
        "intro": "圣诞帽，戴好了。",
    },
    "expr": {
        "label": "圣诞帽 · 半身",
        "dir": "poses_expr",
        "sleep": ["sleep", "sleep2", "doze"],
        "sleep_zzz": {"sleep"},
        "menu": POSE_MENU_EXPR,
        "antic": ["think", "serious", "laugh", "hide", "peek_out", "tired", "doze"],
        "map": {
            "idle": "idle",          # 默认
            "blink": "idle",         # 这套图里没有单独闭眼帧
            "happy": "happy",        # 开心
            "talk": "mumble",        # 嘟囔
            "walk": "idle",          # 半身像没有走路帧，走动时保持默认
            "sleigh": "excited",     # 冲刺 -> 兴奋
            "eat": "happy2",         # 吃东西 -> 超开心
            "angry": "angry",
            "sad": "tired",          # 不高兴 -> 疲惫
            "cry": "scared",         # 哭 -> 惊吓（眼里有泪）
            "shy": "shy",
            "surprised": "surprised",
            # 这套图里没有道具，用神态顶替，别让台词说完姿势对不上
            "phone": "think",
            "drink": "happy",
        },
        "roam_pose": None,           # 走动时不换姿势
        "pad_top": 64,               # 半身像贴顶，气泡多留点空间
        "intro": "这顶也是圣诞帽，只是离得近。",
    },
    "tiger": {
        "label": "虎头帽 · 半身",
        "dir": "poses_tiger",
        "sleep": ["sleep", "doze"],
        "sleep_zzz": {"sleep"},
        "menu": POSE_MENU_TIGER,
        "antic": ["think", "serious", "laugh", "hide", "peek", "tired", "doze", "smug"],
        "map": {
            "idle": "idle",
            "blink": "idle",         # 没有单独闭眼帧
            "happy": "happy",
            "talk": "mumble",        # 嘟囔
            "walk": "idle",          # 半身像，走动时保持默认
            "sleigh": "excited",
            "eat": "happy2",
            "angry": "angry",
            "sad": "tired",
            "cry": "scared",
            "shy": "shy",
            "surprised": "surprised",
            "phone": "think",        # 这套图没有手机，用「思考」顶
            "drink": "happy",
            "drag": "nervous",       # 被拎起来：紧张
        },
        "roam_pose": None,
        "pad_top": 62,
        "intro": "虎头帽。耳朵是软的，别捏。",
    },
}
SKIN_ORDER = ["classic", "expr", "tiger"]


# 演示模式：python pet.py --demo  会依次播放所有动作，方便预览
DEMO = "--demo" in sys.argv

user32 = ctypes.windll.user32


def clamp(v, lo=0.0, hi=100.0):
    try:
        v = float(v)
    except Exception:
        return lo
    return max(lo, min(hi, v))


# 眨眼节奏：间隔 4.5~9.5 秒（原来 2.4~5.6 秒，看着像一直在闪），
# 每次闭眼 120ms，偶尔连眨两下更像活的
BLINK_MIN_MS = 4500
BLINK_MAX_MS = 9500
BLINK_LEN_MS = 120

# 换姿势时的交叉淡入时长（毫秒），避免表情硬切
FADE_MS = 130.0

# 人物大小：百分比相对 100%，范围 45~220
SIZE_PRESETS = (60, 80, 100, 125, 150, 200)
SIZE_MIN, SIZE_MAX = 45, 220

# ---- 音效 ----
# 说什么话 / 摆什么表情，就出什么声。键是逻辑姿势名，值是 assets/sfx 里的文件名。
SFX_POSE = {
    "talk": "click",        # 普通说话：极轻的一声「嗒」，当作她在应你
    "idle": "click",
    "happy": "happy",
    "shy": "shy",
    "sad": "sad",
    "angry": "angry",
    "cry": "cry",
    "surprised": "surprised",
    "eat": "eat",
    "drink": "drink",
    "sleigh": "dash",
    "phone": "blip",        # 刷手机：轻轻一声
    "box": "blip",
}
# 三档音量（0 是静音）
SFX_LEVELS = (0.0, 0.35, 0.6, 0.9)
SFX_LEVEL_NAMES = ("关", "小", "中", "大")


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


def pick_line(pool, avoid=None):
    """从语料里挑一条，统一成 (姿势 or None, 台词, 小动作 or None)。

    avoid 是上一句的文本：语料变多之后，连点几次撞到同一句会很显眼，
    所以尽量跳过它。池子只剩一句时照常返回。
    """
    item = random.choice(pool)
    if avoid is not None and len(pool) > 1:
        for _ in range(8):
            text = item[1] if isinstance(item, tuple) else item
            if text != avoid:
                break
            item = random.choice(pool)
    if isinstance(item, str):
        return None, item, None
    pose = item[0]
    text = item[1]
    action = item[2] if len(item) > 2 else None
    return pose, text, action


# 语料格式：(姿势, 台词) 或 (姿势, 台词, 附带小动作)
# 姿势用逻辑名（idle/happy/sad/angry/cry/shy/surprised/talk/eat/drink/phone…），
# 每套形态会自己映射成对应的图；说这句话的时候就把这个姿势摆出来，
# 台词停留多久，姿势就停多久 —— 表情和话必须是同一个意思。
# 只写字符串也行，那就是「只是说话」，姿势不变。
LINES = [
    # ---- 日常 ----
    ("happy", "老师，今天也要加油哦。"),
    ("talk", "嗯……这个任务，我能完成。"),
    ("talk", "我在盯着你打字呢。"),
    ("angry", "别偷懒，我看到了。"),
    ("surprised", "这个键按错了哦。"),
    ("surprised", "嗯？有什么事吗，老师。"),
    ("happy", "休息一下也没关系。"),
    ("talk", "已经坐了很久了，站起来动一动。", "stretch"),
    ("shy", "老师，肩膀借我靠一下。"),
    ("shy", "我不太会说话，但我会一直在这里。"),
    ("happy", "今天的天气，适合出门。"),
    ("sad", "窗外的声音，有点吵。"),
    ("talk", "屏幕亮度调低一点，眼睛会舒服些。"),
    ("talk", "桌面上东西太多了，收拾一下吧。"),
    ("happy", "房间很干净，心情也会变好。"),
    ("talk", "坐姿。背挺直。"),
    ("surprised", "你的水杯已经空了很久了。"),
    ("happy", "窗台上有光，晒一会儿吧。"),
    ("talk", "时间过得比想象中快。"),
    ("talk", "今天还剩多少事没做完？"),
    ("happy", "做完一件，就少一件。"),
    ("sad", "外面在下雨，出门记得带伞。"),
    ("talk", "冷的话，把外套穿上。"),
    # ---- 便利店 / 吃的 ----
    ("happy", "要一起去便利店吗？"),
    ("happy", "便利店的关东煮，第二份半价。"),
    ("happy", "我买了两个饭团，一个给你。"),
    ("talk", "冰箱里有牛奶，记得喝。"),
    ("sad", "肚子饿的话，效率会下降的。"),
    ("drink", "热可可，加双份糖。"),
    ("happy", "金枪鱼蛋黄酱，是最优解。"),
    ("talk", "饭团要趁海苔还脆的时候吃。"),
    ("surprised", "你把我的布丁吃掉了？"),
    ("angry", "最后一个，是我的。"),
    ("eat", "……好吃。下次还买这个。"),
    ("drink", "温水。对身体最好。"),
    ("happy", "便利店的灯，晚上看着很安心。"),
    # ---- 战斗 / 训练 ----
    ("happy", "今天也一起战斗吧！"),
    ("happy", "我可是很擅长射击的。"),
    ("talk", "准星再稳一点就好了。"),
    ("talk", "妨碍任务的东西，排除掉就好。"),
    ("talk", "枪要定期保养，工具也一样。"),
    ("talk", "体力是基础，别熬夜。"),
    ("surprised", "弹药带够了吗？"),
    ("talk", "掩体后面，比较安全。"),
    ("talk", "呼吸。瞄准。然后扣扳机。"),
    ("happy", "十环。看到了吗？"),
    ("talk", "训练不是重复，是修正。"),
    ("sad", "今天状态不好，手感是骗不了人的。"),
    ("surprised", "有人从侧面靠近——开玩笑的。"),
    ("talk", "战术上，撤退也是选择。"),
    # ---- 骑车 ----
    ("happy", "等下有骑行训练，老师要来吗？"),
    ("talk", "骑车上坡的时候，什么都不要想。"),
    ("happy", "风很大的时候，反而很清醒。"),
    ("surprised", "下坡要收力，不然会摔。"),
    ("talk", "车链该上油了。"),
    ("happy", "骑到没有力气为止，很舒服。"),
    # ---- 关心 ----
    ("talk", "眼睛干的话，闭一会儿。"),
    ("talk", "水杯空了，去接一点吧。"),
    ("happy", "任务做不完也没关系，明天继续。"),
    ("sad", "你看起来有点累。"),
    ("shy", "我在这里，不用一个人扛。"),
    ("talk", "深呼吸，慢慢来。"),
    ("sad", "肩膀僵了。转一转。"),
    ("talk", "连续工作两小时了，休息五分钟。"),
    ("shy", "累了的话……可以靠着我。"),
    ("happy", "你今天已经做得够多了。"),
    # ---- 白子式发言 ----
    ("talk", "嗯。这个方案，很有效率。"),
    ("talk", "……沉默也是回答的一种。"),
    ("talk", "如果迷路了，就回到起点。"),
    ("talk", "把复杂的事拆开，就不复杂了。"),
    ("surprised", "老师，你的呼吸乱了。"),
    ("talk", "刚刚那句话，我记下来了。"),
    ("angry", "偷懒被我抓到，要接受惩罚。"),
    ("shy", "再摸头的话……我会当真的。"),
    ("talk", "这不是命令，是建议。"),
    ("talk", "我没有在发呆，只是在等。"),
    ("talk", "结论先写，理由后补。"),
    ("talk", "不确定的事，先做一遍再说。"),
    ("talk", "计划赶不上变化，所以要有第二个计划。"),
    ("angry", "同样的话，我不想说第三遍。"),
    ("happy", "这个我可以。交给我。"),
    ("talk", "沉默的时候，我在整理。"),
    ("surprised", "……你刚才叫了我的名字？"),
    ("talk", "我不擅长聊天，但擅长听。"),
    # ---- 会配上动作的几句 ----
    ("phone", "……等一下，有消息。"),
    ("drink", "先喝口水，再说。"),
    ("sad", "有点累了……让我缓一下。"),
    ("cry", "……别看我。"),
    ("happy", "今天的状态，很好。"),
    ("eat", "边吃边说吧，我不急。"),
    ("phone", "群里在讨论作战计划。"),
    ("surprised", "手机没电了。你的充电器呢？"),
    # ---- 帽子相关 ----
    ("happy", "帽子戴好了吗？有没有歪。"),
    ("shy", "别一直盯着帽子看。"),
    ("talk", "帽子是护具的一种。……大概。"),
    ("angry", "帽子不许乱动。"),
    # ---- 相处 ----
    ("happy", "在一起久了，连打字节奏都熟悉了。"),
    ("shy", "今天也……在这里陪你。"),
    ("talk", "你在忙，我就不说话。"),
    ("surprised", "刚刚那个是笑点吗？我没跟上。"),
    ("happy", "有你在，任务也没那么无聊。"),
    ("talk", "明天也照常，对吧。"),
    ("sad", "要走了吗……再坐一会儿。"),
    ("shy", "晚安之前，记得关灯。"),
    ("talk", "我会一直在这台电脑里。"),
    ("happy", "回来啦。"),
    ("surprised", "诶，已经这个点了？"),
    ("angry", "又忘了吃饭。"),
    ("talk", "做完这段，就奖励自己一下。"),
    # ---- 日常 · 更多 ----
    ("happy", "早。今天的风，闻起来不错。"),
    ("talk", "先做最重要的事，剩下的再说。"),
    ("happy", "进度比昨天快了一点。"),
    ("talk", "这张桌子，是我的观察点。"),
    ("surprised", "你把文件存到哪里了？"),
    ("happy", "完成了。辛苦了，老师。"),
    ("talk", "整理一下思路，从第一行开始。"),
    ("sad", "有点困，但还能再撑一会儿。"),
    ("happy", "休息五分钟，效率会翻倍。"),
    ("talk", "窗外的鸟，叫得很有精神。"),
    ("angry", "别把工作拖到最后一刻。"),
    ("shy", "刚才……你是在夸我吗？"),
    ("happy", "今天也想待在这里。"),
    ("talk", "给杯子加点水吧。"),
    ("surprised", "嗯？这段我没听清。"),
    ("happy", "光照进来了。暖和。"),
    ("talk", "把难的事放到早上做。"),
    ("sad", "声音有点吵，我戴上耳机。"),
    ("talk", "一页一页来，不着急。"),
    ("happy", "你今天的状态，比昨天好。"),
    ("angry", "再不走动，身体会僵掉的。"),
    ("talk", "记录一下，免得下次忘记。"),
    ("shy", "我只是在看你，没有别的。"),
    ("surprised", "门开了？我没听到声音。"),
    ("happy", "这样就好。保持这个节奏。"),
    ("talk", "结论：先喝口水。"),
    ("sad", "有点走神了。抱歉。"),
    ("talk", "桌面乱的时候，脑子也乱。"),
    ("happy", "一点点收拾，很快就好。"),
    ("talk", "明天的事，明天再想。"),
    # ---- 游戏 / 摸鱼 ----
    ("happy", "这局我来带。"),
    ("talk", "存档了吗？先存一下。"),
    ("angry", "别在关键时候分心。"),
    ("surprised", "这个 Boss 比预想的强。"),
    ("happy", "漂亮。这一下打中了。"),
    ("talk", "游戏也是训练，反应速度。"),
    ("shy", "陪我打一局……就一局。"),
    ("sad", "输了。再来一次。"),
    ("talk", "手柄放哪儿了？"),
    ("happy", "通关了。老师，看到了吗？"),
    ("phone", "群里在催我上线。"),
    ("surprised", "怎么突然掉线了？"),
    ("talk", "先查攻略，再动手。"),
    ("happy", "这个道具，我很喜欢。"),
    ("angry", "偷看我的屏幕，扣分。"),
    # ---- 季节 / 天气 ----
    ("happy", "雪停了。外面很安静。"),
    ("talk", "今天风大，出门戴帽子。"),
    ("sad", "雨天适合待在室内。"),
    ("happy", "阳光很好，被子会暖。"),
    ("surprised", "起雾了？看不清远处。"),
    ("talk", "气温降了，多穿一件。"),
    ("happy", "樱花开的时候，想去看看。"),
    ("talk", "夏天太热，训练要避开中午。"),
    ("sad", "树叶落下来了。有点寂寞。"),
    ("happy", "第一场雪，我记住了。"),
    ("talk", "湿度高，枪要擦干净。"),
    ("shy", "冬天……手有点凉。"),
    ("surprised", "彩虹。出现了。"),
    ("talk", "天气变了，计划也要改。"),
    ("happy", "这样的天气，适合骑行。"),
    # ---- 侦探部 / 老师 ----
    ("talk", "调查还在继续。"),
    ("happy", "老师，今天也请多指教。"),
    ("shy", "你叫我名字的时候，我会回应。"),
    ("talk", "我把线索都记下来了。"),
    ("surprised", "这个结论，是从哪里来的？"),
    ("happy", "有老师在我就不慌。"),
    ("talk", "先观察，再下判断。"),
    ("angry", "不许小看我的调查。"),
    ("shy", "被你发现了……我的笔记。"),
    ("talk", "真相，往往在细节里。"),
    ("happy", "老师笑起来，声音会变。"),
    ("sad", "线索断了。先休息一下。"),
    ("talk", "这件事，我会查清楚。"),
    ("happy", "一起走吧。路上说。"),
    ("shy", "别靠太近……我会分心。"),
    # ---- 食物 · 更多 ----
    ("eat", "乌冬面，热的最好。"),
    ("drink", "红茶，少糖。"),
    ("happy", "便利店的布丁，我留了一个。"),
    ("talk", "吃饭要按时，不能靠意志力撑。"),
    ("surprised", "你把最后一口吃掉了？"),
    ("eat", "饭团的温度，刚刚好。"),
    ("drink", "碳酸饮料，偶尔喝一次。"),
    ("sad", "想吃热的，冰箱里只有冷的。"),
    ("happy", "一起吃吧。两个人更快。"),
    ("talk", "甜食吃太多，会困。"),
    ("eat", "嗯……这个味道，记下来了。"),
    ("angry", "我的那份，不许拿。"),
    # ---- 训练 · 更多 ----
    ("talk", "瞄准之前，先稳住呼吸。"),
    ("happy", "命中率提高了。有感觉。"),
    ("angry", "姿势不对。重来。"),
    ("surprised", "弹药好像不够了。"),
    ("talk", "热身十分钟，别省。"),
    ("sad", "手腕有点酸。今天到这儿。"),
    ("happy", "纪录刷新了。一点点进步。"),
    ("talk", "失败一次，就修正一次。"),
    ("angry", "别在训练时开玩笑。"),
    ("surprised", "目标移动了！……骗你的。"),
    ("talk", "装备检查完毕。"),
    ("happy", "今天也完成了。辛苦了。"),
    # ---- 深夜 · 更多 ----
    ("sad", "这个点，街道应该很安静。"),
    ("talk", "夜里的思路，反而清楚。"),
    ("happy", "再聊一会儿也可以。"),
    ("sad", "台灯有点暗。"),
    ("surprised", "已经三点了？"),
    ("talk", "明天再想吧。现在先停。"),
    ("shy", "晚安。别说出去。"),
    ("sad", "我也该睡了。"),
    ("talk", "关灯之前，记得保存。"),
    ("happy", "今晚的月亮，很亮。"),
    # ---- 白子式 · 更多 ----
    ("talk", "我说的都是结论。过程省略了。"),
    ("happy", "交给我就好。"),
    ("talk", "先确认，再行动。"),
    ("surprised", "等等，我需要想一下。"),
    ("angry", "这件事，我说过了。"),
    ("shy", "……谢谢。我说不出口，但谢谢。"),
    ("talk", "我不擅长解释。但我会做。"),
    ("happy", "你开心，我就开心。"),
    ("talk", "没有必要急。我有耐心。"),
    ("sad", "安静太久，会不习惯。"),
    ("talk", "答案通常很简单。人把它弄复杂了。"),
    ("happy", "嗯。这样很好。"),
    ("shy", "待在你的桌面上，挺舒服的。"),
    ("talk", "我在。一直都在。"),
    ("surprised", "你把我的话记住了？"),
]

# 每顶帽子专属的闲聊：换了帽子，说话的味道也换一点
HAT_LINES = {
    "classic": [
        ("happy", "圣诞帽，是正式装备。"),
        ("talk", "帽子上的绒球，会跟着走路晃。"),
        ("shy", "这顶帽子……是别人送的。"),
        ("happy", "下雪的话，戴着正好。"),
        ("talk", "礼物盒里是给你的。别偷看。"),
        ("surprised", "雪橇？我会开。真的。"),
        ("happy", "圣诞帽和大衣，是一套的。"),
        ("talk", "铃铛响的时候，说明我在动。"),
        ("shy", "这顶帽子的绒球，有点大。"),
        ("surprised", "雪橇钥匙找不到——开玩笑的。"),
        ("happy", "平安夜的便利店，还开着。"),
        ("talk", "礼物要亲手交出去。"),
        ("sad", "雪停了，反而有点冷。"),
        ("angry", "别扯绒球。"),
        ("happy", "圣诞快乐，老师。"),
        ("talk", "任务清单我写在帽子里面了。"),
        ("shy", "戴着它拍照……不要拍。"),
        ("surprised", "驯鹿在哪里？我还没见过。"),
        ("happy", "热可可配圣诞帽，最合适。"),
        ("talk", "冬天也要训练。"),
    ],
    "expr": [
        ("happy", "靠得近一点，看得清表情吧。"),
        ("talk", "半身像也有半身像的好处。"),
        ("shy", "别、别贴这么近。"),
        ("surprised", "这样看着，是不是有点奇怪？"),
        ("happy", "表情多一点，比较像我。"),
        ("happy", "离得近，能看清你的表情。"),
        ("talk", "只有上半身，也能把事情做好。"),
        ("shy", "不要一直盯着我的脸。"),
        ("surprised", "我刚才的表情，很奇怪吗？"),
        ("happy", "这张脸，是认真画过的。"),
        ("sad", "半身像，走不远。"),
        ("angry", "近距离也不许偷懒。"),
        ("talk", "表情会说话。别说谎。"),
        ("shy", "你看出来了？……没办法。"),
        ("happy", "这样也很好。近距离。"),
        ("surprised", "眨眼？我没有眨眼帧。"),
        ("talk", "近距离观察，结论更准。"),
        ("sad", "偶尔也想看看远处。"),
        ("happy", "老师，靠近一点。"),
    ],
    "tiger": [
        ("happy", "虎头帽。耳朵是软的，别捏。"),
        ("talk", "帽子上那两只眼睛，会盯着你。"),
        ("angry", "揪我帽子的耳朵，我会生气。"),
        ("shy", "帽子很暖和……你要不要试试。"),
        ("surprised", "耳朵动了？那是风。"),
        ("happy", "戴着这个，冬天就不冷了。"),
        ("talk", "虎头帽的意思是，把坏东西都赶走。"),
        ("smug", "很适合我吧。"),
        ("happy", "虎头帽，今天也很精神。"),
        ("talk", "帽子的耳朵会跟着风动。"),
        ("shy", "别一直看我的帽子。"),
        ("angry", "再捏耳朵，我真的生气。"),
        ("surprised", "老虎会咬人。……帽子不会。"),
        ("happy", "虎头帽配饭团，绝配。"),
        ("talk", "帽子有点重，但戴着踏实。"),
        ("shy", "你喜欢这顶帽子？……谢谢。"),
        ("sad", "耳朵垂下来了。有点像我。"),
        ("angry", "不许把帽子拿走。"),
        ("surprised", "帽子里的棉花，跑出来了？"),
        ("happy", "新年快乐。虎年要加油。"),
        ("talk", "帽子下面，还是我。"),
        ("shy", "摸帽子和摸头，是不一样的事。"),
        ("happy", "今天也戴着它陪你。"),
    ],
}

PAT_LINES = [
    ("shy", "唔…嗯。"),
    ("shy", "再摸一会儿也可以。"),
    ("shy", "别、别摸太久……"),
    ("happy", "……舒服。"),
    ("surprised", "头发会乱的。"),
    ("shy", "老师的手，很暖。"),
    ("angry", "只准摸三下。"),
    ("shy", "再摸的话，我会当真的。"),
    ("shy", "唔……再来一下。"),
    ("happy", "头上暖暖的。"),
    ("shy", "别、别摸到耳朵。"),
    ("talk", "摸头会让人放松。有科学依据。"),
    ("surprised", "突然摸，会吓到的。"),
    ("happy", "……嗯。我收下了。"),
    ("shy", "只有老师可以。"),
    ("angry", "摸一下就好，别贪心。"),
    ("sad", "摸完就要工作了？"),
    ("shy", "手指轻轻一点，就够了。"),
    ("happy", "头不疼了。谢谢。"),
    ("shy", "再摸……我会跟着你走。"),
]

# 走路时已经在走，不再额外换姿势
WALK_LINES = [
    "去那边看看。",
    "散步时间。",
    "嗯，巡逻一下。",
    "检查一下周围。",
    "稍微走一走。",
    "去窗边看看。",
    "绕一圈回来。",
    "巡逻路线，没有异常。",
    "走慢一点，也可以。",
    "嗯，动一动。",
    "这边光线好。",
    "去拿点喝的。",
    "回来就工作。",
    "脚步声，很安静。",
    "今天也走同一条路。",
]

# ---------------- v6：养成系统用的语料 ----------------
HUNGRY_LINES = [
    ("sad", "肚子……在响。"),
    ("sad", "老师，便利店还开着吗？"),
    ("sad", "饭团……想吃。"),
    ("sad", "能量不足了。"),
    ("sad", "饿的时候，判断力会下降。"),
    ("sad", "胃在抗议了。"),
    ("sad", "再不吃，注意力会散。"),
    ("sad", "便利店……暖黄的灯。"),
    ("sad", "想吃饭团。金枪鱼的。"),
    ("talk", "先垫一点，不然撑不到晚上。"),
    ("sad", "水也喝完了。"),
    ("surprised", "现在是几点？错过了饭点。"),
    ("sad", "饿的时候，别做决定。"),
    ("angry", "谁把我的饭团拿走了？"),
    ("sad", "……我想吃热的。"),
]

FEED_LINES = [
    ("eat", "……谢谢。很好吃。"),
    ("eat", "嗯。这个饭团，合格。"),
    ("eat", "海苔是脆的，很好。"),
    ("eat", "我吃得很慢，别催。"),
    ("eat", "下次换金枪鱼口味。"),
    ("happy", "吃饱了，效率会提高。"),
    ("eat", "嗯。热过了，更好吃。"),
    ("eat", "一口一口来。"),
    ("happy", "老师给的，我收下了。"),
    ("eat", "这个馅料，不错。"),
    ("drink", "吃完喝点水。"),
    ("eat", "慢慢吃，别催。"),
    ("happy", "吃饱了，心情也好了。"),
    ("eat", "再来一口……就一口。"),
    ("surprised", "这个味道，第一次见。"),
    ("eat", "嗯。很踏实。"),
    ("happy", "谢谢款待。"),
    ("eat", "剩下的，留到下午。"),
]

FULL_LINES = [
    ("eat", "已经吃不下了……"),
    ("eat", "肚子很饱，先放着吧。"),
    ("sad", "再吃就要跑不动了。"),
    ("eat", "再也吃不下了。"),
    ("sad", "肚子圆了。别看我。"),
    ("talk", "饭后休息十分钟。"),
    ("happy", "满足。今天不吃了。"),
    ("eat", "……饱了。我躺着消化一下。"),
    ("sad", "再一口，真的不行。"),
    ("happy", "饭团先放这儿。"),
    ("talk", "吃完要刷牙。"),
    ("sad", "走不动了。"),
]

DASH_LINES = [
    ("sleigh", "上车，抓紧。"),
    ("sleigh", "……风很大。"),
    ("sleigh", "上坡的时候，只看前面的路。"),
    ("sleigh", "下坡要收力——算了，冲。"),
    ("sleigh", "跟上来，老师。"),
    ("sleigh", "坐稳了。"),
    ("sleigh", "风声盖过一切。"),
    ("sleigh", "这条路，我熟。"),
    ("sleigh", "速度还可以再快。"),
    ("sleigh", "抓紧我的衣服。"),
    ("sleigh", "刹车在右边。"),
    ("sleigh", "上坡了，别说话。"),
    ("sleigh", "看前面，别看我。"),
    ("sleigh", "今天骑到海边。"),
    ("sleigh", "出发。计时开始。"),
    ("sleigh", "路面有点滑。"),
    ("sleigh", "跟紧，别掉队。"),
]

DASH_END_LINES = [
    ("sleigh", "……到了。"),
    ("happy", "嗯，比预计快了三秒。"),
    ("happy", "刹住了。"),
    ("happy", "到了。比上次快。"),
    ("sleigh", "……停。"),
    ("happy", "风停了。"),
    ("happy", "辛苦了，老师。"),
    ("talk", "记录一下用时。"),
    ("happy", "下次还来。"),
    ("sad", "有点没骑够。"),
    ("happy", "完美刹车。"),
    ("talk", "装备检查，没问题。"),
    ("happy", "到了。休息一下。"),
]

NIGHT_LINES = [
    ("sad", "这么晚还不睡吗。"),
    ("sad", "熬夜会影响明天的训练。"),
    ("sad", "……我也困了。"),
    ("talk", "深夜的屏幕，有点刺眼。"),
    ("sad", "夜深了，别盯着屏幕。"),
    ("talk", "明天还有事。"),
    ("sad", "路灯把影子拉得很长。"),
    ("happy", "陪你到困为止。"),
    ("sad", "我快睡着了。"),
    ("talk", "这个点还醒着，是秘密。"),
    ("surprised", "你的眼睛，有点红。"),
    ("sad", "明天再说吧。"),
    ("talk", "关掉屏幕，听听风声。"),
    ("shy", "晚安。……晚安。"),
]

TIRED_LINES = [
    ("sad", "眼皮……有点重。"),
    ("sad", "再撑一会儿就好。"),
    ("sad", "想躺下。"),
    ("sad", "眼皮抬不起来。"),
    ("sad", "靠着休息一下。"),
    ("sad", "今天到此为止。"),
    ("talk", "体力见底了。"),
    ("sad", "别催我，我走不动。"),
    ("sad", "……五分钟就好。"),
    ("sad", "想躺平。"),
    ("talk", "休息不是偷懒。"),
    ("sad", "手腕没力气了。"),
    ("sad", "明天再继续。"),
]

ANGRY_LINES = [
    ("angry", "别、别戳了！"),
    ("angry", "再戳我要生气了。"),
    ("angry", "……你在测试我的耐心吗。"),
    ("angry", "停下。这是警告。"),
    ("angry", "再戳一次，我就咬你。"),
    ("angry", "别碰我的帽子。"),
    ("angry", "这样很好玩吗？"),
    ("angry", "警告过了。"),
    ("angry", "哼。不理你了。"),
    ("angry", "我数到三。"),
    ("angry", "别装作没看见。"),
    ("angry", "再这样，今晚不陪你。"),
    ("angry", "……我在生气。认真。"),
    ("angry", "停手。"),
]

LEVEL_LINES = {
    "熟悉": ("shy", "……我们好像熟了一点。"),
    "亲近": ("happy", "老师，我现在会主动找你了。"),
    "依赖": ("shy", "不在的时候，会有点安静。"),
    "最喜欢": ("shy", "……这是我最喜欢的位置。就在这里。"),
}

# 猜拳
RPS_SHE_LOST = [
    ("sad", "……再来。"),
    ("angry", "运气而已。"),
    ("sad", "刚才那局不算。"),
    ("angry", "下次我会认真。"),
    ("angry", "哼。"),
    ("sad", "差一点。"),
    ("angry", "你运气太好了。"),
    ("sad", "再来，我不信邪。"),
    ("angry", "这次你赢了。下次不会。"),
    ("sad", "……哼。"),
    ("surprised", "你怎么知道我会出这个？"),
]
RPS_SHE_WON = [
    ("happy", "我赢了。"),
    ("happy", "读你的动作，很简单。"),
    ("happy", "这就是训练的成果。"),
    ("happy", "承认吧，老师。"),
    ("happy", "又赢了。"),
    ("happy", "读出你的节奏了。"),
    ("happy", "这就是实力。"),
    ("happy", "老师，认输吧。"),
    ("happy", "再来一局？我还想赢。"),
    ("surprised", "我赢了？……嗯，赢了。"),
]
RPS_DRAW = [
    ("talk", "平局。"),
    ("talk", "……再来一局。"),
    ("surprised", "我们的判断一样。"),
    ("talk", "同一招。"),
    ("surprised", "又平了。"),
    ("talk", "思路一样，真麻烦。"),
    ("talk", "这局不算。"),
    ("surprised", "默契？"),
]

# 逗老师的一组：日常闲聊里会按权重多抽几次，比普通陈述句更常出现。
# 亲密到「情侣间的玩笑」为止：吃醋、专属感、撒娇、改口叫名字，不写越界内容。
TEASE_LINES = [
    ("shy", "盯着我看了多久？……别装。"),
    ("happy", "你在等我先开口，对吧。"),
    ("shy", "再摸头，我可要收费了。"),
    ("angry", "别以为我没发现你在偷看。"),
    ("happy", "想让我夸你？……今天表现还行。"),
    ("shy", "凑这么近，是想听我的心跳吗？"),
    ("surprised", "你刚才是不是在想我？"),
    ("talk", "我不说，你自己猜。"),
    ("happy", "老师，你的耳朵红了。"),
    ("shy", "别突然叫我名字……会被你吓到。"),
    ("happy", "今天特别黏我呢。"),
    ("angry", "再看，我就要收费了。"),
    ("shy", "你笑起来的样子……我记住了。"),
    ("talk", "想让我陪你？直说就好。"),
    ("happy", "嗯？你是在撒娇吗？"),
    ("shy", "手放那儿，我会分心。"),
    ("surprised", "你什么时候开始偷看我的？"),
    ("happy", "被你找到了。我一直在这里。"),
    ("angry", "别以为笑着就没事。"),
    ("shy", "再靠近一点……就一点。"),
    ("happy", "老师，你今天很可爱。"),
    ("talk", "我说的每句话，你都记着？"),
    ("shy", "别用那种眼神看我。"),
    ("happy", "夸我一句，我就教你射击。"),
    ("surprised", "你居然在害羞？"),
    ("shy", "……只有你能让我这样。"),
    ("talk", "要不要猜猜我现在在想什么？"),
    ("happy", "你过来，我只说一次。", "tilt"),
    ("angry", "不许再把我和别人比。"),
    ("shy", "摸头可以，别看我。"),
    ("happy", "老师，你今天有点不对劲。"),
    ("surprised", "诶？你刚才在想坏事吧。"),
    ("talk", "回答我：你是不是想摸我头？"),
    ("happy", "嗯，乖。今天也听我的。", "look"),
    ("shy", "别说了……我会当真的。"),
    ("happy", "有我在，别看向别处。"),
    ("angry", "注意力，放到我这边来。"),
    ("shy", "再叫一次我的名字。"),
    ("talk", "你今天的话变多了呢。"),
    ("happy", "这样也不错。你只看我。"),
    ("surprised", "你脸红了？我看见了。"),
    ("shy", "别突然安静下来……我会想你在想什么。"),
    ("happy", "要不要先答应我一个条件？"),
    ("shy", "我数三下，你就得夸我。"),
    ("angry", "不许走神。看这里。"),
    # ---- 更亲密：情侣间的玩笑 ----
    ("shy", "别叫老师了……叫我名字。"),
    ("shy", "叫一次我的名字，就一次。"),
    ("happy", "你今天只对我一个人这么温柔吧？"),
    ("angry", "刚才在看谁？……我看见了。"),
    ("shy", "别对别人笑成那样。"),
    ("angry", "我的饭团可以给，别的不行。"),
    ("shy", "这个位置，只留给你。"),
    ("happy", "我们的默契，别人比不了。"),
    ("shy", "你再靠过来……我就不装镇定了。"),
    ("happy", "下班了，就快点回到我这儿来。"),
    ("shy", "只有你，我才愿意放宽规矩。"),
    ("happy", "今天也，只看着我一个人吧。"),
    ("shy", "牵一下手……不行就算了，当我没说。"),
    ("angry", "不许把我让给别人。"),
    ("shy", "你身上，怎么有别的味道？……骗你的。"),
    ("happy", "你记得我随口说的每句话。我知道。"),
    ("shy", "我记性不好，但你的事都记得。"),
    ("happy", "别人喊我我不应，你喊我就回头。"),
    ("shy", "再看我就……不理你了哦。"),
    ("angry", "不许和别人聊得那么开心。"),
    ("shy", "我吃醋了。你自己哄。"),
    ("happy", "想听我说喜欢你？……才不呢。逗你的。"),
    ("shy", "头可以摸，别得寸进尺哦。"),
    ("happy", "你今天，是我的。一整天都是。"),
    ("shy", "要是哪天我不在了，你会想我吧？"),
    ("happy", "不用找了，我一直在你旁边。"),
    ("shy", "我们是……特别的关系，对吧。"),
    ("angry", "答案只能有一个，而且是和我有关。"),
    ("happy", "跟你待着，比执行任务还安心。"),
    ("shy", "你把我的帽子摘下来的时候……轻一点。"),
    ("happy", "眼光不错，挑了我。"),
    ("shy", "别走……再陪我一会儿，就一会儿。"),
    ("angry", "不许只把我当桌宠。"),
    ("happy", "明天、后天、大后天，都要来哦。"),
    ("shy", "这种话……只对你一个人说。"),
]

# 抽闲聊时，逗人的句子按这个倍数重复放进池子（约占一半）
TEASE_WEIGHT = 3


def build_idle_pool(key):
    """日常闲聊 = 通用 + 当前帽子专属 + 加权后的逗人台词。"""
    return (list(LINES) + list(HAT_LINES.get(key, []))
            + list(TEASE_LINES) * TEASE_WEIGHT)


# 属性每分钟自然衰减量
DECAY = {"hunger": 1.7, "mood": 1.0, "energy": 1.3}

AFF_LEVELS = [(80, "最喜欢"), (60, "依赖"), (40, "亲近"), (20, "熟悉"), (0, "陌生")]

STAT_META = [
    ("hunger", "饱食", (255, 168, 92)),
    ("mood", "心情", (255, 128, 158)),
    ("energy", "体力", (110, 196, 240)),
]


# ---------------- 自定义语料 / 动作样式 ----------------
# 两个文件都放在 exe 旁边（源码运行时放在项目根目录），U 盘整个文件夹拷走就能带走。
CORPUS_PATH = os.path.join(BASE, "custom_lines.json")
STYLES_PATH = os.path.join(BASE, "custom_styles.json")
USER_STYLES_DIR = os.path.join(BASE, "user_styles")

# 分类名 -> 运行时真正被读取的语料列表。输入 / 输出都用中文分类名。
CORPUS_POOLS = [
    ("日常闲聊", LINES),
    ("逗老师", TEASE_LINES),
    ("摸头反应", PAT_LINES),
    ("散步时", WALK_LINES),
    ("饿了", HUNGRY_LINES),
    ("吃东西", FEED_LINES),
    ("吃饱了", FULL_LINES),
    ("骑车", DASH_LINES),
    ("骑到终点", DASH_END_LINES),
    ("深夜", NIGHT_LINES),
    ("疲惫", TIRED_LINES),
    ("生气", ANGRY_LINES),
    ("猜拳赢了", RPS_SHE_WON),
    ("猜拳输了", RPS_SHE_LOST),
    ("猜拳平局", RPS_DRAW),
]
# 帽子专属语料在 HAT_LINES 里，按「帽子：<形态名>」单独编辑
BUILTIN_POOLS = {name: list(pool) for name, pool in CORPUS_POOLS}
BUILTIN_HATS = {k: list(v) for k, v in HAT_LINES.items()}


def normalize_line(text):
    """一行输入 -> 语料条目。支持「姿势|台词」和「姿势|台词|动作」。"""
    text = (text or "").strip()
    if not text:
        return None
    parts = [p.strip() for p in text.split("|")]
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return (parts[0], parts[1])
    return (parts[0], parts[1], parts[2])


def line_to_text(entry):
    """语料条目 -> 一行可编辑文本。"""
    if isinstance(entry, str):
        return entry
    if isinstance(entry, (list, tuple)):
        return "|".join(str(x) for x in entry)
    return str(entry)


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else default
    except Exception:
        return default


def write_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def apply_corpus(data=None):
    """把自定义语料覆盖到运行时列表上；先还原内置，避免重复叠加。"""
    data = read_json(CORPUS_PATH, {}) if data is None else data
    # 编辑过的分类以用户写下的整份列表为准（可以删掉不喜欢的句子）；没编辑的保留内置
    for name, pool in CORPUS_POOLS:
        if name in data:
            extra = data[name]
            entries = [normalize_line(x) for x in extra] if isinstance(extra, list) else []
            pool[:] = [e for e in entries if e is not None]
        else:
            pool[:] = BUILTIN_POOLS[name]
    # 帽子专属：key 用「帽子：xxx」，xxx 和形态菜单里的 key 一致
    for key, base in BUILTIN_HATS.items():
        category = "帽子：" + key
        if category in data:
            extra = data[category]
            entries = [normalize_line(x) for x in extra] if isinstance(extra, list) else []
            HAT_LINES[key][:] = [e for e in entries if e is not None]
        else:
            HAT_LINES[key][:] = base
    for category, extra in data.items():
        if not category.startswith("帽子：") or category[3:] in BUILTIN_HATS:
            continue
        key = category[3:]
        entries = [normalize_line(x) for x in extra] if isinstance(extra, list) else []
        HAT_LINES[key] = [e for e in entries if e is not None]


def load_custom_styles():
    """读 custom_styles.json，把导入的动作样式注册成可切换的形态。"""
    data = read_json(STYLES_PATH, {})
    count = 0
    for key, cfg in data.items():
        if not isinstance(cfg, dict) or not key.startswith("custom_"):
            continue
        d = os.path.join(USER_STYLES_DIR, key)
        if not os.path.isdir(d) or not os.path.isfile(os.path.join(d, "idle.png")):
            continue
        skin = dict(cfg)
        skin["dir"] = os.path.join("user_styles", key)
        skin["abs_dir"] = d
        skin.setdefault("label", key[7:])
        skin.setdefault("menu", [])
        skin.setdefault("antic", [])
        skin.setdefault("map", {})
        skin.setdefault("sleep", [])
        skin.setdefault("sleep_zzz", [])
        skin.setdefault("pad_top", 46)
        skin.setdefault("roam_pose", None)
        skin.setdefault("intro", "换上「%s」了。" % skin["label"])
        SKINS[key] = skin
        if key not in SKIN_ORDER:
            SKIN_ORDER.append(key)
        count += 1
    return count


# 启动时先把用户的 JSON 合并进来：下面所有语料池 / 菜单都直接读这些列表
apply_corpus()
load_custom_styles()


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


class Sfx:
    """音效播放器。

    首选 QtMultimedia 的 QSoundEffect：能同时出声、能调音量。
    万一打包环境里多媒体插件缺失，就退回 winsound（只能单声道、没有音量，
    但绝不会让程序起不来）。两条路都不可用时就静默，不影响其他功能。
    """

    def __init__(self, parent=None, level=2):
        self.level = max(0, min(len(SFX_LEVELS) - 1, int(level)))
        self.effects = {}
        self.paths = {}
        self.groups = {}          # click -> [click1, click2, click3]
        self._ready = None        # QSoundEffect.Status.Ready（版本差异，取到就用）
        self.backend = "none"
        try:
            from PySide6.QtMultimedia import QSoundEffect
            from PySide6.QtCore import QUrl
            if os.path.isdir(SFX_DIR):
                for fn in sorted(os.listdir(SFX_DIR)):
                    if not fn.lower().endswith(".wav"):
                        continue
                    name = fn[:-4]
                    p = os.path.join(SFX_DIR, fn)
                    e = QSoundEffect(parent)
                    e.setSource(QUrl.fromLocalFile(p))
                    e.setLoopCount(1)
                    e.setVolume(SFX_LEVELS[self.level])
                    self.effects[name] = e
                    self.paths[name] = p
            if self.effects:
                self.backend = "qt"
                try:
                    self._ready = QSoundEffect.Status.Ready
                except Exception:
                    self._ready = None
        except Exception:
            self.effects = {}
        if not self.effects:
            try:
                import winsound  # noqa: F401
                for fn in sorted(os.listdir(SFX_DIR)):
                    if fn.lower().endswith(".wav"):
                        self.paths[fn[:-4]] = os.path.join(SFX_DIR, fn)
                if self.paths:
                    self.backend = "winsound"
            except Exception:
                self.paths = {}
                self.backend = "none"
        # 同族音效分组（click1/2/3 -> click）
        names = set(self.effects) | set(self.paths)
        for nm in names:
            base = nm.rstrip("0123456789")
            if base != nm:
                self.groups.setdefault(base, []).append(nm)

    @property
    def muted(self):
        return self.level == 0

    def set_level(self, level):
        self.level = max(0, min(len(SFX_LEVELS) - 1, int(level)))
        v = SFX_LEVELS[self.level]
        for e in self.effects.values():
            e.setVolume(v)

    def _is_ready(self, e):
        if self._ready is not None:
            return e.status() == self._ready
        return str(e.status()).endswith("Ready")

    def _play_qt(self, name, tries=8):
        """放音；还没解码完就等一会儿再试（刚启动的几百毫秒会这样）。"""
        if self.level == 0:
            return
        e = self.effects.get(name)
        if e is None:
            return
        if self._is_ready(e):
            e.play()
            return
        if tries > 0:
            QTimer.singleShot(150, lambda: self._play_qt(name, tries - 1))

    def play(self, name):
        """放一个音效。名字不存在或者静音就直接返回。"""
        if self.level == 0 or not name:
            return
        # click1/click2/click3 这种同族音效，随机挑一个，避免每次点她都一个声
        group = self.groups.get(name)
        if group:
            name = random.choice(group)
        if self.backend == "qt":
            self._play_qt(name)
        elif self.backend == "winsound":
            p = self.paths.get(name)
            if p:
                try:
                    import winsound
                    winsound.PlaySound(
                        p, winsound.SND_FILENAME | winsound.SND_ASYNC
                        | winsound.SND_NODEFAULT)
                except Exception:
                    pass


class Bubble:
    """简单的台词气泡，带生命周期。"""
    def __init__(self, text, duration_ms=2600):
        self.text = text
        self.life = duration_ms
        self.max_life = duration_ms

    def tick(self, dt):
        self.life -= dt
        return self.life > 0


class BubbleOverlay(QWidget):
    """独立的台词气泡窗口。

    以前气泡画在桌宠本体上，本体窗口只有「立绘宽 + 12px」，人物缩小后
    气泡比窗口还宽，长句的右侧就被裁掉了。现在用单独的置顶透明小窗画气泡，
    宽度随文字自适应、整块夹在屏幕内，鼠标完全穿透，不会挡着点她或点桌面。
    """
    FONT_SIZE = 10
    PAD_X, PAD_Y = 14, 9
    TAIL_H = 13
    MAX_W = 420          # 超过这个宽度就换行

    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.text = ""
        self.alpha = 255
        self.lines = []
        self.bw = 0
        self.bh = 0
        self.tip_lx = 0.0        # 尖角尖端在气泡窗口内的 x
        self.hide()

    def set_top(self, on):
        flags = self.windowFlags()
        if on:
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        was = self.isVisible()
        self.setWindowFlags(flags)
        if was:
            self.show()

    def show_bubble(self, text, alpha, tip_gx, tip_gy):
        """按文字和头顶尖角的全局位置摆好气泡。"""
        self.text = text
        self.alpha = alpha
        font = QFont("Microsoft YaHei UI", self.FONT_SIZE)
        self.setFont(font)
        fm = QFontMetrics(font)
        pad_x, pad_y = self.PAD_X, self.PAD_Y

        if fm.horizontalAdvance(text) + pad_x * 2 <= self.MAX_W:
            self.lines = [text]
            tw = fm.horizontalAdvance(text)
        else:
            # 按字符折行，保证每个字都显示出来
            self.lines = []
            cur = ""
            for ch in text:
                if cur and fm.horizontalAdvance(cur + ch) + pad_x * 2 > self.MAX_W:
                    self.lines.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                self.lines.append(cur)
            # 别把单个收尾标点甩到新的一行
            if len(self.lines) >= 2 and len(self.lines[-1]) == 1 \
                    and self.lines[-1] in "。！？…、，,.!?":
                self.lines[-2] += self.lines[-1]
                self.lines.pop()
            tw = max(fm.horizontalAdvance(l) for l in self.lines)

        self.bw = int(tw + pad_x * 2)
        self.bh = int(fm.height() * len(self.lines) + pad_y * 2)

        scr = QApplication.primaryScreen().availableGeometry()
        margin = 6
        bx = tip_gx - self.bw / 2.0
        bx = max(scr.left() + margin, min(bx, scr.right() - self.bw - margin))
        by = tip_gy - self.bh - self.TAIL_H - 10
        by = max(scr.top() + margin, by)
        self.tip_lx = max(16.0, min(tip_gx - bx, self.bw - 16.0))
        self.setGeometry(int(bx), int(by), self.bw, self.bh + self.TAIL_H + 6)
        if not self.isVisible():
            self.show()
        else:
            self.raise_()
        self.update()

    def hide_bubble(self):
        if self.isVisible():
            self.hide()

    def paintEvent(self, ev):
        if not self.text or self.alpha <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        r = 12
        rect = QRectF(0, 0, self.bw, self.bh)
        tail = QPainterPath()
        tail.moveTo(self.tip_lx - 9, self.bh - 7)
        tail.lineTo(self.tip_lx, self.bh + self.TAIL_H)
        tail.lineTo(self.tip_lx + 9, self.bh - 7)
        tail.closeSubpath()

        pen = QPen(QColor(140, 165, 205, self.alpha), 2)
        brush = QBrush(QColor(255, 255, 255, self.alpha))
        p.setPen(pen)
        p.setBrush(brush)
        p.drawRoundedRect(rect, r, r)
        p.save()
        p.setClipRect(QRectF(0, self.bh - 1, self.bw, self.TAIL_H + 7))
        p.setPen(pen)
        p.setBrush(brush)
        p.drawPath(tail)
        p.restore()

        p.setPen(QColor(70, 85, 110, self.alpha))
        fm = QFontMetrics(self.font())
        lh = fm.height()
        top = (self.bh - lh * len(self.lines)) / 2.0
        for i, line in enumerate(self.lines):
            p.drawText(QRectF(0, top + i * lh, self.bw, lh),
                       Qt.AlignCenter, line)


class StatusPanel(QWidget):
    """点「看看她的状态」弹出的养成面板。"""

    W, H = 306, 244

    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                            | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.resize(self.W, self.H)
        self.fade = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)

    def popup_near(self, anchor_rect):
        scr = QApplication.primaryScreen().availableGeometry()
        x = anchor_rect.center().x() - self.W // 2
        y = anchor_rect.top() - self.H - 8
        if y < scr.top() + 8:
            y = anchor_rect.bottom() + 8
        x = max(scr.left() + 8, min(x, scr.right() - self.W - 8))
        y = max(scr.top() + 8, min(y, scr.bottom() - self.H - 8))
        self.move(x, y)
        self.fade = 0.0
        self.show()
        self.raise_()

    def _tick(self):
        if not self.isVisible():
            return
        if self.fade < 1.0:
            self.fade = min(1.0, self.fade + 0.14)
            self.update()

    def mousePressEvent(self, ev):
        self.hide()

    def paintEvent(self, ev):
        k = self.fade
        if k <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setOpacity(k)

        # 卡片本体
        card = QRectF(2, 2, self.W - 4, self.H - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(28, 32, 44, 46))
        p.drawRoundedRect(card.adjusted(1, 3, 1, 5), 18, 18)
        p.setBrush(QColor(253, 253, 255, 247))
        p.drawRoundedRect(card, 18, 18)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(196, 206, 226, 220), 1.4))
        p.drawRoundedRect(card, 18, 18)

        # 标题
        p.setPen(QColor(52, 60, 82))
        f = QFont("Microsoft YaHei UI", 12, QFont.Bold)
        p.setFont(f)
        p.drawText(QRectF(20, 14, 190, 26), Qt.AlignLeft | Qt.AlignVCenter,
                   "砂狼白子")

        lv = self.pet.level_of()
        badge_w = 62
        br = QRectF(self.W - 20 - badge_w, 17, badge_w, 21)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 236, 242))
        p.drawRoundedRect(br, 10.5, 10.5)
        p.setPen(QColor(226, 96, 128))
        f2 = QFont("Microsoft YaHei UI", 8)
        p.setFont(f2)
        p.drawText(br, Qt.AlignCenter, lv)

        # 三条属性
        y = 50
        for key, label, col in STAT_META:
            val = self.pet.stats.get(key, 0.0)
            self._bar(p, 20, y, self.W - 40, label, val, QColor(*col))
            y += 40

        # 好感度
        p.setPen(QColor(120, 128, 148))
        p.setFont(QFont("Microsoft YaHei UI", 8))
        p.drawText(QRectF(20, y + 2, 120, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   "好感度  %d" % int(self.pet.affection))
        aff_bar = QRectF(20, y + 20, self.W - 40, 10)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(238, 240, 246))
        p.drawRoundedRect(aff_bar, 5, 5)
        r = max(0.0, min(1.0, self.pet.affection / 100.0))
        if r > 0:
            g = QLinearGradient(aff_bar.left(), 0, aff_bar.right(), 0)
            g.setColorAt(0.0, QColor(255, 150, 176))
            g.setColorAt(1.0, QColor(238, 108, 148))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(QRectF(aff_bar.left(), aff_bar.top(),
                                     max(6.0, aff_bar.width() * r), aff_bar.height()), 5, 5)

        # 底部统计
        p.setPen(QColor(150, 158, 176))
        p.setFont(QFont("Microsoft YaHei UI", 8))
        foot = "陪伴 %d 天 · 互动 %d 次 · 喂食 %d 次" % (
            self.pet.days_together(), self.pet.counters.get("clicks", 0),
            self.pet.counters.get("feeds", 0))
        p.drawText(QRectF(20, self.H - 34, self.W - 40, 20),
                   Qt.AlignCenter, foot)

    def _bar(self, p, x, y, w, label, val, col):
        p.setPen(QColor(120, 128, 148))
        p.setFont(QFont("Microsoft YaHei UI", 8))
        p.drawText(QRectF(x, y, 60, 16), Qt.AlignLeft | Qt.AlignVCenter, label)
        p.setPen(QColor(150, 158, 176))
        p.drawText(QRectF(x + w - 40, y, 40, 16), Qt.AlignRight | Qt.AlignVCenter,
                   "%d" % int(round(val)))
        track = QRectF(x, y + 20, w, 10)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(238, 240, 246))
        p.drawRoundedRect(track, 5, 5)
        r = max(0.0, min(1.0, val / 100.0))
        if r <= 0:
            return
        c2 = QColor(col)
        c2 = c2.lighter(118)
        g = QLinearGradient(track.left(), 0, track.right(), 0)
        g.setColorAt(0.0, c2)
        g.setColorAt(1.0, col)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(track.left(), track.top(),
                                 max(6.0, track.width() * r), track.height()), 5, 5)


class RPSPanel(QWidget):
    """和她猜拳。赢了她会不太服气，输了她会得意一下。"""

    HANDS = [("石头", "✊"), ("剪刀", "✌"), ("布", "✋")]
    BEATS = {0: 1, 1: 2, 2: 0}      # 石头赢剪刀、剪刀赢布、布赢石头

    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                            | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFixedSize(318, 202)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(9)

        self.title = QLabel("猜拳")
        self.title.setStyleSheet(
            "color:#343C52; font-family:'Microsoft YaHei UI';"
            "font-size:15px; font-weight:bold;")
        root.addWidget(self.title)

        self.sub = QLabel("输的人，去便利店买饮料。")
        self.sub.setStyleSheet(
            "color:#8B94A8; font-family:'Microsoft YaHei UI'; font-size:11px;")
        root.addWidget(self.sub)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.btns = []
        for i, (name, icon) in enumerate(self.HANDS):
            b = QPushButton("%s\n%s" % (icon, name))
            b.setFixedHeight(62)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{background:#F5F7FC; border:1px solid #DCE3F0;"
                "border-radius:12px; color:#3A4358; font-family:'Microsoft YaHei UI';"
                "font-size:12px; padding:4px;}"
                "QPushButton:hover{background:#EDF2FD; border-color:#B9C9E8;}"
                "QPushButton:pressed{background:#E2EAF9;}")
            b.clicked.connect(lambda _=False, k=i: self.choose(k))
            row.addWidget(b, 1)
            self.btns.append(b)
        root.addLayout(row)

        self.result = QLabel("")
        self.result.setAlignment(Qt.AlignCenter)
        self.result.setStyleSheet(
            "color:#5A6480; font-family:'Microsoft YaHei UI'; font-size:12px;")
        self.result.setFixedHeight(22)
        root.addWidget(self.result)
        root.addStretch(1)

        self._auto = QTimer(self)
        self._auto.setSingleShot(True)
        self._auto.timeout.connect(self.hide)
        self._round = 0

    def start(self, anchor_rect):
        for b in self.btns:
            b.setEnabled(True)
        self.result.setText("")
        self.title.setText("猜拳")
        self.sub.setText("输的人，去便利店买饮料。")
        self._round = 0
        scr = QApplication.primaryScreen().availableGeometry()
        x = anchor_rect.center().x() - self.width() // 2
        y = anchor_rect.top() - self.height() - 10
        if y < scr.top() + 8:
            y = anchor_rect.bottom() + 10
        x = max(scr.left() + 8, min(x, scr.right() - self.width() - 8))
        y = max(scr.top() + 8, min(y, scr.bottom() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        self._auto.start(20000)

    def choose(self, mine):
        for b in self.btns:
            b.setEnabled(False)
        hers = random.randrange(3)
        n_mine, n_hers = self.HANDS[mine][0], self.HANDS[hers][0]
        if mine == hers:
            self.result.setText("你出%s，她出%s —— 平局" % (n_mine, n_hers))
            self.pet.on_rps("draw", hers)
        elif self.BEATS[mine] == hers:
            self.result.setText("你出%s，她出%s —— 你赢了" % (n_mine, n_hers))
            self.pet.on_rps("win", hers)
        else:
            self.result.setText("你出%s，她出%s —— 她赢了" % (n_mine, n_hers))
            self.pet.on_rps("lose", hers)
        self._round += 1
        self.title.setText("第 %d 局" % self._round)
        self.sub.setText("想再来一局就继续点。")
        for b in self.btns:
            b.setEnabled(True)
        self._auto.start(20000)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        card = QRectF(2, 2, self.width() - 4, self.height() - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(28, 32, 44, 46))
        p.drawRoundedRect(card.adjusted(1, 3, 1, 5), 18, 18)
        p.setBrush(QColor(253, 253, 255, 250))
        p.drawRoundedRect(card, 18, 18)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(196, 206, 226, 220), 1.4))
        p.drawRoundedRect(card, 18, 18)


class CorpusDialog(QDialog):
    """语料库设置：分分类编辑台词，支持 JSON 导入 / 导出。"""

    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.setWindowTitle("语料库设置")
        self.resize(620, 520)
        self.data = read_json(CORPUS_PATH, {})

        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("分类："))
        self.cat = QComboBox()
        names = [n for n, _ in CORPUS_POOLS]
        names += ["帽子：" + k for k in SKINS]
        self.cat.addItems(names)
        self.cat.currentTextChanged.connect(self.show_category)
        top.addWidget(self.cat, 1)
        lay.addLayout(top)

        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("一行一句。需要指定表情时写成：happy|台词|小动作（后两段可省略）")
        lay.addWidget(self.edit, 1)
        hint = QLabel(
            "可用表情：idle / talk / happy / sad / angry / cry / shy / surprised / "
            "eat / drink / phone / sleigh / blink / walk\n"
            "小动作可写：stretch / tilt / look / sway / hop（留空就不做）\n"
            "格式：台词  或  表情|台词  或  表情|台词|小动作")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        row = QHBoxLayout()
        b_import = QPushButton("导入 JSON…")
        b_import.clicked.connect(self.import_json)
        b_export = QPushButton("导出 JSON…")
        b_export.clicked.connect(self.export_json)
        b_cancel = QPushButton("取消")
        b_cancel.clicked.connect(self.reject)
        b_save = QPushButton("保存")
        b_save.clicked.connect(self.save)
        for b in (b_import, b_export, b_cancel, b_save):
            row.addWidget(b)
        lay.addLayout(row)
        self.show_category(self.cat.currentText())

    def show_category(self, name):
        if not name:
            return
        lines = self.data.get(name)
        if lines is None:
            if name.startswith("帽子："):
                base = HAT_LINES.get(name[3:], [])
            else:
                base = dict(CORPUS_POOLS).get(name, [])
            lines = base
        self.edit.setPlainText("\n".join(line_to_text(x) for x in lines))

    def collect(self):
        entries = [normalize_line(s) for s in self.edit.toPlainText().splitlines()]
        self.data[self.cat.currentText()] = [e for e in entries if e is not None]

    def save(self):
        self.collect()
        if not write_json(CORPUS_PATH, self.data):
            QMessageBox.warning(self, "语料库", "写入 custom_lines.json 失败，请检查目录权限。")
            return
        apply_corpus(self.data)
        self.pet.reload_corpus()
        self.accept()

    def export_json(self):
        self.collect()
        path, _ = QFileDialog.getSaveFileName(
            self, "导出语料库", os.path.join(BASE, "custom_lines.json"), "JSON (*.json)")
        if path:
            write_json(path, self.data)

    def import_json(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入语料库", BASE, "JSON (*.json)")
        if not path:
            return
        data = read_json(path, {})
        if not data:
            QMessageBox.warning(self, "语料库", "这个文件里没有可识别的语料。")
            return
        self.data.update(data)
        self.show_category(self.cat.currentText())


class StyleDialog(QDialog):
    """导入动作样式：选一整个文件夹，或一张排好版的总表自动切成格子。"""

    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.setWindowTitle("导入动作样式")
        self.resize(680, 560)
        self.source_files = []      # [(来源路径, 建议动作名, 菜单名)]
        self.sheet_path = None

        lay = QVBoxLayout(self)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("样式名称："))
        self.name = QLineEdit("我的白子")
        r1.addWidget(self.name, 1)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        b_folder = QPushButton("从文件夹导入 PNG…")
        b_folder.clicked.connect(self.pick_folder)
        b_sheet = QPushButton("从立绘总表切图…")
        b_sheet.clicked.connect(self.pick_sheet)
        r2.addWidget(b_folder)
        r2.addWidget(b_sheet)
        r2.addStretch(1)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("总表行/列："))
        self.rows = QSpinBox(); self.rows.setRange(1, 20); self.rows.setValue(3)
        self.cols = QSpinBox(); self.cols.setRange(1, 20); self.cols.setValue(6)
        r3.addWidget(self.rows); r3.addWidget(QLabel("×")); r3.addWidget(self.cols)
        r3.addWidget(QLabel("底部裁掉："))
        self.crop = QSpinBox(); self.crop.setRange(0, 400); self.crop.setValue(0)
        r3.addWidget(self.crop); r3.addWidget(QLabel("px"))
        self.rows.valueChanged.connect(self.reslice)
        self.cols.valueChanged.connect(self.reslice)
        self.crop.valueChanged.connect(self.reslice)
        r3.addStretch(1)
        lay.addLayout(r3)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["图片 / 格子", "动作名", "菜单显示名（空=不显示）"])
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)
        self.status = QLabel("先选文件夹或总表；动作名可以自己改。角色必须有 idle 这张。")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        r4 = QHBoxLayout()
        self.pad = QComboBox()
        self.pad.addItem("全身像（气泡高一点）", 46)
        self.pad.addItem("半身像（气泡贴顶）", 64)
        r4.addWidget(QLabel("头顶留白：")); r4.addWidget(self.pad)
        r4.addStretch(1)
        b_cancel = QPushButton("取消"); b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("导入"); b_ok.clicked.connect(self.do_import)
        r4.addWidget(b_cancel); r4.addWidget(b_ok)
        lay.addLayout(r4)

    def pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "选择放着 PNG 的文件夹", BASE)
        if not d:
            return
        self.sheet_path = None
        files = sorted(f for f in os.listdir(d) if f.lower().endswith(".png")
                       and not f.startswith("_"))
        self.source_files = []
        for fn in files:
            pose = fn[:-4]
            self.source_files.append((os.path.join(d, fn), pose, pose))
        self.fill_table()

    def pick_sheet(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择立绘总表", BASE, "图片 (*.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        self.sheet_path = path
        self.reslice()

    def reslice(self):
        if not self.sheet_path:
            return
        self.source_files = []
        for r in range(self.rows.value()):
            for c in range(self.cols.value()):
                n = "r%dc%d" % (r + 1, c + 1)
                self.source_files.append((self.sheet_path, n, n))
        self.fill_table()

    def fill_table(self):
        self.table.setRowCount(0)
        for path, pose, label in self.source_files:
            i = self.table.rowCount()
            self.table.insertRow(i)
            it = QTableWidgetItem(os.path.basename(path) if not self.sheet_path else pose)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(pose))
            self.table.setItem(i, 2, QTableWidgetItem(label))
        self.status.setText("共 %d 张。动作名建议用 idle / talk / happy / sad / angry / cry / "
                            "shy / surprised / eat / drink / phone / sleep 这些逻辑名。"
                            % len(self.source_files))

    def collect(self):
        out = []
        for i, (path, _pose, _label) in enumerate(self.source_files):
            pose = (self.table.item(i, 1).text() if self.table.item(i, 1) else "").strip()
            label = (self.table.item(i, 2).text() if self.table.item(i, 2) else "").strip()
            if pose:
                out.append((path, pose, label))
        return out

    def do_import(self):
        items = self.collect()
        if not items:
            QMessageBox.warning(self, "导入", "没有可导入的图片。")
            return
        raw_name = self.name.text().strip() or "我的白子"
        key = "custom_" + ("".join(ch for ch in raw_name if ch.isalnum() or ch in "_-") or "style")
        target = os.path.join(USER_STYLES_DIR, key)
        try:
            os.makedirs(target, exist_ok=True)
            if self.sheet_path:
                self.slice_sheet(target)
            else:
                for path, pose, _ in items:
                    pm = QPixmap(path)
                    if not pm.isNull():
                        pm.save(os.path.join(target, pose + ".png"))
            self.write_meta(target)
        except Exception as exc:
            QMessageBox.warning(self, "导入", "处理图片失败：%s" % exc)
            return
        if not os.path.isfile(os.path.join(target, "idle.png")):
            QMessageBox.warning(self, "导入", "没有 idle.png，请把至少一张图的动作名改成 idle。\n"
                                              "文件在：%s" % target)
            return
        cfg = read_json(STYLES_PATH, {})
        poses = [p for _, p, _ in items]
        menu = [[p, lab] for _, p, lab in items if lab]
        sleep = [p for p in poses if p.startswith("sleep") or p == "doze"]
        cfg[key] = {
            "label": raw_name,
            "menu": menu,
            "antic": [p for p in poses if p in menu],
            "map": {},
            "sleep": sleep,
            "sleep_zzz": [p for p in sleep if p == "sleep"],
            "roam_pose": "walk" if "walk" in poses else None,
            "pad_top": int(self.pad.currentData()),
            "intro": "换上「%s」了。" % raw_name,
        }
        if not write_json(STYLES_PATH, cfg):
            QMessageBox.warning(self, "导入", "写入 custom_styles.json 失败。")
            return
        load_custom_styles()
        self.pet.refresh_styles()
        QMessageBox.information(self, "导入", "已导入 %d 张图，可在「换帽子」菜单里切换。" % len(items))
        self.accept()

    def slice_sheet(self, target):
        img = QImage(self.sheet_path).convertToFormat(QImage.Format_RGBA8888)
        rows, cols = self.rows.value(), self.cols.value()
        cw, ch = img.width() // cols, img.height() // rows
        crop = min(self.crop.value(), ch - 1)
        bg = img.pixelColor(2, 2)
        br, bg_, bb = bg.red(), bg.green(), bg.blue()
        for i, (path, pose, _lab) in enumerate(self.source_files):
            item = self.table.item(i, 1)
            pose = item.text().strip() if item and item.text().strip() else pose
            r, c = divmod(i, cols)
            cell = img.copy(c * cw, r * ch, cw, ch - crop)
            w, h = cell.width(), cell.height()
            raw = bytearray(cell.constBits().tobytes())
            # 从四边灌「和角落颜色接近」的像素，只抠背景，不动角色
            near = bytearray(w * h)
            def similar(i):
                if raw[i * 4 + 3] < 8:
                    return False
                return (abs(raw[i * 4] - br) + abs(raw[i * 4 + 1] - bg_) +
                        abs(raw[i * 4 + 2] - bb)) < 42
            stack = []
            for x in range(w):
                stack += [x, (h - 1) * w + x]
            for y in range(h):
                stack += [y * w, y * w + w - 1]
            for i in stack:
                if not near[i] and similar(i):
                    near[i] = 1
            while stack:
                i = stack.pop()
                x, y = i % w, i // w
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        j = ny * w + nx
                        if not near[j] and similar(j):
                            near[j] = 1
                            stack.append(j)
            for i in range(w * h):
                if near[i]:
                    raw[i * 4 + 3] = 0
            out = QImage(bytes(raw), w, h, QImage.Format_RGBA8888)
            out.save(os.path.join(target, pose + ".png"))

    def write_meta(self, target):
        meta = {}
        for fn in os.listdir(target):
            if not fn.lower().endswith(".png"):
                continue
            img = QImage(os.path.join(target, fn)).convertToFormat(QImage.Format_RGBA8888)
            top = img.height()
            for y in range(img.height()):
                line = img.constScanLine(y)
                if any(line[x * 4 + 3] > 12 for x in range(img.width())):
                    top = y
                    break
            meta[fn[:-4]] = {"top": top, "h": img.height(), "w": img.width()}
        with open(os.path.join(target, "meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)


class QuickLineDialog(QDialog):
    """临时说一句自定义台词，还能顺手存进语料库。"""

    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self.setWindowTitle("说句自定义")
        self.resize(460, 240)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("表情："))
        self.pose = QComboBox()
        choices = ["idle", "talk", "happy", "sad", "angry", "cry", "shy",
                   "surprised", "eat", "drink", "phone", "sleigh"]
        choices += [p for p in pet.poses if p not in choices]
        self.pose.addItems(choices)
        row.addWidget(self.pose, 1)
        lay.addLayout(row)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("输入想让她说的话")
        lay.addWidget(self.text, 1)
        self.remember = QCheckBox("同时存入语料库（日常闲聊）")
        lay.addWidget(self.remember)
        row2 = QHBoxLayout()
        b_cancel = QPushButton("取消"); b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("说一句"); b_ok.clicked.connect(self.speak)
        row2.addStretch(1); row2.addWidget(b_cancel); row2.addWidget(b_ok)
        lay.addLayout(row2)

    def speak(self):
        text = self.text.toPlainText().strip()
        if not text:
            return
        pose = self.pose.currentText()
        self.pet.say((pose, text))
        if self.remember.isChecked():
            data = read_json(CORPUS_PATH, {})
            pool = data.setdefault("日常闲聊", [line_to_text(e) for e in LINES])
            pool.append("%s|%s" % (pose, text))
            write_json(CORPUS_PATH, data)
            apply_corpus(data)
            self.pet.reload_corpus()
        self.accept()


class ShirokoPet(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setWindowTitle("砂狼白子 Q版桌宠")

        # 形态：classic（圣诞道具版）/ expr（表情版）
        self.skin_key = "classic"
        try:
            self.skin_key = load_config().get("skin", "classic")
        except Exception:
            pass
        if self.skin_key not in SKINS:
            self.skin_key = "classic"
        self.skin = SKINS[self.skin_key]

        # 立绘是 240px 高的角色；base_scale 是 100% 时的大小，
        # 实际大小 = base_scale * size_percent / 100，托盘或 Ctrl+滚轮都能改
        self.base_scale = 0.95
        self.size_percent = 100
        try:
            self.size_percent = int(load_config().get("size_percent", 100))
        except Exception:
            self.size_percent = 100
        self.size_percent = max(SIZE_MIN, min(SIZE_MAX, self.size_percent))
        self.scale = self.base_scale * self.size_percent / 100.0
        # 左右留 24px：半身立绘几乎贴着画布边缘，摇摆/视线/倾斜时不会蹭到窗口被切
        self.pad_x = 24
        self.pad_top = 46
        self.pad_bottom = 6
        self.poses = {}
        self.pose_top = {}
        self.extra_poses = []
        self.load_skin(self.skin_key)

        # 额外空间：上方留给气泡，左右留给倾斜，下方只留一点点（让她贴近任务栏）
        self.resize(self.disp_w + self.pad_x * 2,
                    self.disp_h + self.pad_top + self.pad_bottom)

        # 音效（音量存在存档里，默认「中」）
        try:
            lvl = int(load_config().get("sfx_level", 2))
        except Exception:
            lvl = 2
        self.sfx = Sfx(self, lvl)

        # ---- 状态 ----
        self.blinking = False
        self.sleeping = False
        self.idle_ms = 0
        self.happy_ms = 0
        self.pat_ms = 0
        self.pat_locked = False      # 摸过一次后，鼠标不离开就不再摸
        # 立绘：一次性姿势（吃掉/生气/哭…）盖在基础状态上，倒计时结束自动回位
        self.pose_hold = None
        self.pose_hold_ms = 0
        # 交叉淡入：换姿势时把上一张按透明度叠一下，避免硬切
        self.pose_now = "idle"
        self.prev_pose = None
        self.fade_k = 1.0
        self.fade_dur = FADE_MS
        self.sleep_pose = random.choice(self.skin["sleep"] or ["idle"])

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
        self.bubble_overlay = BubbleOverlay(self)

        # ---- 默认位置（可配置，存在 pet_config.json）----
        self.cfg = load_config()
        # 闲着的时候要不要自己换姿势找事做。默认关掉：平时保持原本的站姿，
        # 只在交互（点她、喂饭团、摸头、菜单）时才换表情和动作。
        self.auto_pose = bool(self.cfg.get("auto_pose", False))

        # ---- 养成数据（同样存在 pet_config.json）----
        self.load_progress()
        self.panel = None
        self.rps = None
        self.dash_speed = 2.6           # 平时走路速度，骑车冲刺时临时拉高
        self.dashing = False
        self.speed_lines = []           # 冲刺时的风线
        self.click_times = []           # 用于识别连点
        self.decay_acc = 0
        self.save_acc = 0
        self.hungry_cd = 0
        self.last_greeting = ""

        self.home = self.resolve_home()

        self.go_home()

        # 启动时按时间段打个招呼
        QTimer.singleShot(900, self.greet)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

        self.blink_timer = QTimer(self)
        self.blink_timer.timeout.connect(self.do_blink)
        self.blink_timer.start(random.randint(BLINK_MIN_MS, BLINK_MAX_MS))

        self.key_was_down = False
        self.key_timer = QTimer(self)
        self.key_timer.timeout.connect(self.check_keys)
        self.key_timer.start(70)

        self.build_tray()

    # ---------------- 立绘 ----------------
    def hold_pose(self, name, ms):
        """临时换成某个姿势，ms 毫秒后自动回到基础状态。

        走路（含雪橇冲刺）时不换：窗口还在移动，换成站立图会像在滑行。
        冲刺的 sleigh 姿势由 current_pose 自己给，不受这里影响。
        """
        if getattr(self, "walking", False):
            return
        if name in self.poses:
            self.pose_hold = name
            self.pose_hold_ms = ms

    def act_out(self, name, ms=3600):
        """菜单里点某个姿势：做一下，然后回位。"""
        self.wake_up()
        self.action = "pose"
        self.action_t = 0
        self.action_dur = ms
        self.action_sign = 1
        self.hold_pose(name, ms)
        self.idle_ms = 0
        self.sfx.play(SFX_POSE.get(name, "blip"))

    def current_pose(self):
        if self.pose_hold and self.pose_hold_ms > 0:
            return self.pose_hold
        if self.sleeping:
            return self.sleep_pose
        # 被拎起来：有专门的姿势就用，没有就还是原样
        if self.dragging and "drag" in self.poses:
            return "drag"
        if self.happy_ms > 0:
            return "happy"
        if self.walking:
            if getattr(self, "dashing", False):
                return "sleigh"
            # 有两帧走路图就交替播，没有就退回单帧
            if "walk_a" in self.poses and "walk_b" in self.poses:
                return "walk_a" if int(self.walk_phase) % 2 == 0 else "walk_b"
            return self.skin.get("roam_pose") or "idle"
        if self.blinking:
            return "blink"
        return "idle"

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
        self.anchor = self._clamp_to_screen(QPoint(self.home))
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
        self.say(("happy", "嗯，这里就是我的位置了。"))

    def reset_home(self):
        """恢复出厂默认（右下角）。"""
        self.home = self.default_home()
        self.cfg.pop("home_x", None)
        self.cfg.pop("home_y", None)
        save_config(self.cfg)
        self.go_home()
        self.say(("talk", "回到右下角了。"))

    # ---------------- 养成数据 ----------------
    def load_progress(self):
        st = self.cfg.get("stats")
        if not isinstance(st, dict):
            st = {}
        self.stats = {
            "hunger": clamp(st.get("hunger", 82)),
            "mood": clamp(st.get("mood", 76)),
            "energy": clamp(st.get("energy", 92)),
        }
        try:
            self.affection = clamp(self.cfg.get("affection", 6.0))
        except Exception:
            self.affection = 6.0

        c = self.cfg.get("counters")
        self.counters = c if isinstance(c, dict) else {}
        for k in ("clicks", "pats", "feeds", "rides"):
            self.counters[k] = int(self.counters.get(k, 0) or 0)

        first = self.cfg.get("first_seen")
        if not isinstance(first, (int, float)):
            first = time.time()
        self.first_seen = float(first)

        # 关掉程序这段时间也照常衰减，但最多只结算 10 小时，回来不会直接归零
        last = self.cfg.get("last_ts")
        if isinstance(last, (int, float)):
            mins = max(0.0, min(600.0, (time.time() - last) / 60.0))
            for k, v in DECAY.items():
                self.stats[k] = clamp(self.stats[k] - v * mins)

    def save_progress(self):
        self.cfg["stats"] = {k: round(v, 2) for k, v in self.stats.items()}
        self.cfg["affection"] = round(self.affection, 2)
        self.cfg["counters"] = dict(self.counters)
        self.cfg["first_seen"] = self.first_seen
        self.cfg["last_ts"] = time.time()
        save_config(self.cfg)

    def level_of(self):
        for th, name in AFF_LEVELS:
            if self.affection >= th:
                return name
        return "陌生"

    def days_together(self):
        return max(1, int((time.time() - self.first_seen) // 86400) + 1)

    def add_affection(self, d):
        before = self.level_of()
        self.affection = clamp(self.affection + d)
        after = self.level_of()
        if after != before and after in LEVEL_LINES:
            QTimer.singleShot(
                1400, lambda t=LEVEL_LINES[after]: self.say(t, sfx="level"))

    def is_night(self):
        h = datetime.datetime.now().hour
        return h >= 23 or h < 6

    def greet(self):
        h = datetime.datetime.now().hour
        if 5 <= h < 11:
            item = ("happy", "早上好，老师。今天第一件事是什么？")
        elif 11 <= h < 14:
            item = ("talk", "中午了。饭吃了吗？")
        elif 14 <= h < 18:
            item = ("sad", "下午了。这个时间，效率会下降。")
        elif 18 <= h < 23:
            item = ("talk", "天黑了。今天的任务，完成了吗？")
        else:
            item = NIGHT_LINES
        self.say(item)

    # ---------------- 喂食 ----------------
    def feed(self):
        if self.stats["hunger"] >= 92:
            self.say(FULL_LINES, sfx="error")
            return
        self.wake_up()
        self.stats["hunger"] = clamp(self.stats["hunger"] + 26)
        self.stats["mood"] = clamp(self.stats["mood"] + 9)
        self.counters["feeds"] += 1
        self.add_affection(1.6)
        self.happy_ms = 1700
        self.hop_vel -= 1.6
        self.hold_pose("eat", 2400)
        self.spawn_food(4)
        self.say(FEED_LINES)
        self.save_progress()

    def spawn_food(self, n):
        cx = self.width() / 2.0
        for i in range(n):
            side = -1 if i % 2 == 0 else 1
            self.particles.append({
                "kind": "onigiri",
                "x": cx + side * self.disp_w * random.uniform(0.40, 0.54),
                "y": self.pad_top + self.disp_h * random.uniform(0.55, 0.78),
                "vx": side * random.uniform(0.05, 0.35),
                "vy": random.uniform(-1.5, -1.0),
                "life": 0,
                "max": random.randint(1200, 1800),
                "size": random.randint(26, 33),
                "hue": (250, 250, 252),
            })

    # ---------------- 状态面板 ----------------
    def show_status(self):
        if self.panel is None:
            self.panel = StatusPanel(self)
        if self.panel.isVisible():
            self.panel.hide()
            return
        self.panel.popup_near(self.frameGeometry())

    # ---------------- 骑车冲刺 ----------------
    def bike_dash(self):
        if self.dragging or self.walking:
            return
        scr = QApplication.primaryScreen().availableGeometry()
        lo = scr.left() + 2
        hi = scr.right() - self.width() - 2
        cur = self.anchor.x()
        target = lo if (cur - lo) > (hi - cur) else hi
        if abs(target - cur) < 200:
            self.say(("sad", "这里太窄了，骑不起来。"))
            return
        self.counters["rides"] += 1
        self.add_affection(1.2)
        self.stats["energy"] = clamp(self.stats["energy"] - 6)
        self.start_walk(announce=False, target=target, dash=True)
        self.say(DASH_LINES)

    # ---------------- 猜拳 ----------------
    def play_rps(self):
        if self.rps is None:
            self.rps = RPSPanel(self)
        self.rps.start(self.frameGeometry())

    def on_rps(self, result, hers=None):
        self.wake_up()
        # 她出的手：有对应立绘就摆出来
        if hers is not None:
            hand_pose = ("rps_rock", "rps_scissors", "rps_paper")[hers]
            if hand_pose in self.poses:
                self.hold_pose(hand_pose, 2600)
        if result == "win":
            # 玩家赢 = 她输
            self.stats["mood"] = clamp(self.stats["mood"] - 2)
            self.add_affection(1.4)
            self.tilt_vel += random.choice([-0.8, 0.8])
            self.hold_pose("sad", 2000)
            self.say(RPS_SHE_LOST, sfx="lose")
        elif result == "lose":
            self.stats["mood"] = clamp(self.stats["mood"] + 3)
            self.add_affection(0.8)
            self.make_happy()
            self.say(RPS_SHE_WON, sfx="win")
        else:
            self.add_affection(0.5)
            self.say(RPS_DRAW, sfx="blip")
        self.save_progress()

    # ---------------- 连点 ----------------
    def register_click(self):
        """记一次点击；连点太多次会生气。返回 True 表示这一下已经变成「生气」。"""
        now = time.time()
        self.click_times = [t for t in self.click_times if now - t < 2.0]
        self.click_times.append(now)
        self.counters["clicks"] += 1
        self.add_affection(0.25)
        self.stats["mood"] = clamp(self.stats["mood"] + 0.4)
        if len(self.click_times) >= 6:
            self.click_times = []
            self.get_angry()
            return True
        return False

    def on_click(self):
        """点一下 = 只换一个动作、只说一句话。

        以前是「先摆 talk 再 say() 换姿势」，一次点击会闪两个动作；
        现在只走 say() 这一条路，姿势和台词由同一句话决定。
        """
        self.hop_vel -= 2.0
        if self.register_click():
            return
        self.say(self.idle_pool)

    def get_angry(self):
        self.stats["mood"] = clamp(self.stats["mood"] - 4)
        self.tilt_vel += random.choice([-1.3, 1.3])
        self.squash = -0.16
        self.squash_vel = 0.0
        self.hold_pose("angry", 2600)
        self.say(ANGRY_LINES)

    # ---------------- 形态（皮肤） ----------------
    def load_skin(self, key):
        """按形态把立绘读进来，并建立「逻辑名 -> 图片」的映射。

        逻辑名是游戏逻辑里用的（idle / talk / walk / eat …），
        每个形态用 map 把它翻成自己那套图的文件名；没写的就用同名文件。
        """
        skin = SKINS[key]
        # 导入的样式放在 exe 旁边，内置样式还是从 _internal/assets 读
        d = skin.get("abs_dir") or os.path.join(ASSETS, skin["dir"])
        raw = {}
        try:
            files = sorted(os.listdir(d))
        except OSError:
            files = []
        for fn in files:
            if not fn.lower().endswith(".png"):
                continue
            name = fn[:-4]
            if name.startswith("_"):
                continue
            pm = QPixmap(os.path.join(d, fn))
            if not pm.isNull():
                raw[name] = pm
        if "idle" not in raw:
            raise SystemExit("找不到 %s/idle.png（先跑素材脚本）" % skin["dir"])

        # 每张图内容的上沿，气泡要贴在头顶而不是画布顶端
        tops = {}
        try:
            with open(os.path.join(d, "meta.json"), "r", encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    tops[k] = float(v.get("top", 40)) / max(1.0, float(v.get("h", 280)))
        except Exception:
            pass

        poses = dict(raw)
        pose_top = dict(tops)
        for logical, real in skin["map"].items():
            if real in raw:
                poses[logical] = raw[real]
                pose_top[logical] = tops.get(real, 0.15)
        for fallback in ("blink", "happy", "walk", "talk"):
            poses.setdefault(fallback, poses["idle"])
            pose_top.setdefault(fallback, pose_top.get("idle", 0.15))

        self.poses = poses
        self.pose_top = pose_top
        self.skin_key = key
        self.skin = skin
        # 闲聊语料 = 通用 + 这顶帽子专属 + 加权的逗人台词
        self.idle_pool = build_idle_pool(key)
        # 内置第一套、以及用户导入的样式：菜单里列出所有额外动作
        self.extra_poses = ([n for n in raw if n not in POSE_NAMES]
                            if key == "classic" or key.startswith("custom_") else [])

        ref = poses["idle"]
        self.disp_w = int(ref.width() * self.scale)
        self.disp_h = int(ref.height() * self.scale)
        self.pad_top = int(skin.get("pad_top", 46))

    def switch_skin(self, key):
        if key == self.skin_key or key not in SKINS:
            return
        old_pos = self.pos()
        old_h = self.height()
        self.load_skin(key)
        self.pose_hold = None
        self.pose_hold_ms = 0
        self.action = None
        # 换整套立绘不做交叉淡入，否则会短暂叠着上一套的姿势
        self.prev_pose = None
        self.fade_k = 1.0
        self.sleep_pose = random.choice(self.skin["sleep"] or ["idle"])
        self.resize(self.disp_w + self.pad_x * 2,
                    self.disp_h + self.pad_top + self.pad_bottom)
        # 换帽子时脚底别动：画布高度变了多少，窗口就往上挪多少
        self.anchor = self._clamp_to_screen(
            QPoint(old_pos.x(), old_pos.y() + old_h - self.height()))
        self.move(self.anchor)
        self.cfg["skin"] = key
        save_config(self.cfg)
        self.build_tray()
        self.say(("happy", self.skin["intro"]), sfx="hat")
        self.update()

    def next_hat(self):
        """轮着换下一顶帽子。"""
        try:
            i = (SKIN_ORDER.index(self.skin_key) + 1) % len(SKIN_ORDER)
        except ValueError:
            i = 0
        self.switch_skin(SKIN_ORDER[i])

    # ---------------- 自定义：语料库 / 动作样式 ----------------
    def reload_corpus(self):
        """语料改完后重建闲聊池；其它池是模块级列表，apply_corpus 已就地更新。"""
        self.idle_pool = build_idle_pool(self.skin_key)
        self.build_tray()

    def refresh_styles(self):
        """导入新样式后刷新托盘，并让菜单里的当前项对得上。"""
        self.cfg["skin"] = self.skin_key
        save_config(self.cfg)
        self.build_tray()

    def open_corpus(self):
        dlg = CorpusDialog(self)
        dlg.exec()

    def open_style_import(self):
        dlg = StyleDialog(self)
        dlg.exec()

    def open_quick_line(self):
        dlg = QuickLineDialog(self)
        dlg.exec()

    def _clamp_to_screen(self, pt):
        """把窗口左上角收进屏幕可用区，免得放大或换形态后压到任务栏。"""
        scr = QApplication.primaryScreen().availableGeometry()
        return QPoint(
            max(scr.left() + 2, min(pt.x(), scr.right() - self.width() - 2)),
            max(scr.top() + 2, min(pt.y(), scr.bottom() - self.height() - 2)))

    # ---------------- 大小 ----------------
    def apply_scale(self, percent, persist=True, notify=False):
        """按百分比调整人物大小。

        以「脚底中心」为基准：调大时向上长、左右居中，位置不会跳；
        默认位置一起跟着挪，之后溜达回来还是同一个地方。
        """
        percent = max(SIZE_MIN, min(SIZE_MAX, int(round(percent))))
        if percent == self.size_percent and getattr(self, "_scale_ready", False):
            return
        old_pos = self.pos()
        old_w, old_h = self.width(), self.height()

        self.size_percent = percent
        self.scale = self.base_scale * percent / 100.0
        ref = self.poses["idle"]
        self.disp_w = max(1, int(ref.width() * self.scale))
        self.disp_h = max(1, int(ref.height() * self.scale))
        self.resize(self.disp_w + self.pad_x * 2,
                    self.disp_h + self.pad_top + self.pad_bottom)

        dx = (old_w - self.width()) // 2
        dy = old_h - self.height()
        self.anchor = self._clamp_to_screen(QPoint(old_pos.x() + dx, old_pos.y() + dy))
        self.move(self.anchor)
        # 默认位置跟着脚底一起挪，之后溜达回来还是同一个地方
        self.home = QPoint(self.home.x() + dx, self.home.y() + dy)
        self._scale_ready = True
        self._sync_size_menu()

        if persist:
            self.cfg["size_percent"] = percent
            self.cfg["home_x"] = self.home.x()
            self.cfg["home_y"] = self.home.y()
            save_config(self.cfg)
        if notify:
            self.say([
                ("talk", "这个大小合适吗？"),
                ("surprised", "再大就放不下了。"),
                ("happy", "这样看得清我吧。"),
            ])
        self.update()

    def _sync_size_menu(self):
        for pct, act in getattr(self, "size_acts", {}).items():
            act.setChecked(pct == self.size_percent)

    def set_sfx_level(self, level):
        """音效音量：关 / 小 / 中 / 大。"""
        self.sfx.set_level(level)
        self.cfg["sfx_level"] = self.sfx.level
        save_config(self.cfg)
        for i, act in getattr(self, "sfx_acts", {}).items():
            act.setChecked(i == self.sfx.level)
        if self.sfx.level > 0:
            self.sfx.play("blip")

    def wheelEvent(self, ev):
        # 按住 Ctrl 滚滚轮直接缩放
        if ev.modifiers() & Qt.ControlModifier:
            step = 5 if ev.angleDelta().y() > 0 else -5
            self.apply_scale(self.size_percent + step)
            ev.accept()
            return
        super().wheelEvent(ev)

    # ---------------- 托盘 ----------------
    def build_tray(self):
        if getattr(self, "tray", None) is None:
            self.tray = QSystemTrayIcon(QIcon(self.poses["idle"]), self)
        else:
            self.tray.setIcon(QIcon(self.poses["idle"]))
        old_menu = getattr(self, "menu", None)
        self.menu = QMenu()
        act_status = QAction("看看她的状态", self)
        act_status.triggered.connect(self.show_status)
        act_feed = QAction("喂她一个饭团", self)
        act_feed.triggered.connect(self.feed)
        act_pat = QAction("摸摸头", self)
        act_pat.triggered.connect(lambda: self.make_happy(pat=True))
        act_bike = QAction("带她去骑车", self)
        act_bike.triggered.connect(self.bike_dash)
        act_rps = QAction("和她猜拳", self)
        act_rps.triggered.connect(self.play_rps)
        act_top = QAction("始终置顶", self, checkable=True)
        act_top.setChecked(getattr(self, "always_top", True))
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
        act_quick = QAction("说句自定义…", self)
        act_quick.triggered.connect(self.open_quick_line)
        act_corpus = QAction("语料库设置…", self)
        act_corpus.triggered.connect(self.open_corpus)
        act_style = QAction("导入动作样式…", self)
        act_style.triggered.connect(self.open_style_import)
        act_hide = QAction("隐藏 / 显示", self)
        act_hide.triggered.connect(self.toggle_visible)
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self.quit_app)

        # 待机时要不要自己换姿势（默认关：平时保持站姿，只在交互时换）
        self.act_auto = QAction("闲着时自己找点事做", self)
        self.act_auto.setCheckable(True)
        self.act_auto.setChecked(self.auto_pose)
        self.act_auto.toggled.connect(self.toggle_auto_pose)

        # 「让她做点什么」子菜单：把当前形态的小姿势都放出来
        self.act_menu = QMenu("让她做点什么", self)
        for name, label in self.skin["menu"]:
            if name not in self.poses:
                continue
            a = QAction(label, self)
            a.triggered.connect(lambda _=False, n=name: self.act_out(n))
            self.act_menu.addAction(a)
        # 额外丢进来的姿势：菜单里用文件名当标题，点了就摆出来
        for name in getattr(self, "extra_poses", []):
            a = QAction(name, self)
            a.triggered.connect(lambda _=False, n=name: self.act_out(n))
            self.act_menu.addAction(a)

        # 「换帽子」子菜单：每顶帽子就是一套立绘
        self.skin_menu = QMenu("换帽子", self)
        self.skin_acts = {}
        for key in SKIN_ORDER:
            a = QAction(SKINS[key]["label"], self, checkable=True)
            a.setChecked(key == self.skin_key)
            a.triggered.connect(lambda _=False, k=key: self.switch_skin(k))
            self.skin_menu.addAction(a)
            self.skin_acts[key] = a
        act_hat_next = QAction("换一顶帽子", self)
        act_hat_next.triggered.connect(self.next_hat)
        self.skin_menu.addSeparator()
        self.skin_menu.addAction(act_hat_next)

        # 「音效」子菜单
        self.sfx_menu = QMenu("音效", self)
        self.sfx_acts = {}
        for i, nm in enumerate(SFX_LEVEL_NAMES):
            a = QAction(nm, self, checkable=True)
            a.setChecked(i == self.sfx.level)
            a.triggered.connect(lambda _=False, v=i: self.set_sfx_level(v))
            self.sfx_menu.addAction(a)
            self.sfx_acts[i] = a

        # 「人物大小」子菜单
        self.size_menu = QMenu("人物大小", self)
        self.size_acts = {}
        for pct in SIZE_PRESETS:
            a = QAction("%d%%" % pct, self, checkable=True)
            a.setChecked(pct == self.size_percent)
            a.triggered.connect(lambda _=False, p=pct: self.apply_scale(p, notify=True))
            self.size_menu.addAction(a)
            self.size_acts[pct] = a
        self.size_menu.addSeparator()
        hint = QAction("也可以按住 Ctrl 滚滚轮", self)
        hint.setEnabled(False)
        self.size_menu.addAction(hint)

        self.menu.addAction(act_status)
        self.menu.addSeparator()
        self.menu.addAction(act_feed)
        self.menu.addAction(act_pat)
        self.menu.addAction(act_bike)
        self.menu.addAction(act_rps)
        self.menu.addAction(act_happy)
        self.menu.addAction(act_walk)
        self.menu.addMenu(self.act_menu)
        self.menu.addAction(self.act_auto)
        self.menu.addSeparator()
        self.menu.addMenu(self.skin_menu)
        self.menu.addMenu(self.size_menu)
        self.menu.addMenu(self.sfx_menu)
        self.menu.addAction(act_top)
        self.menu.addAction(act_set_home)
        self.menu.addAction(act_go_home)
        self.menu.addAction(act_reset)
        self.menu.addSeparator()
        self.menu.addAction(act_say)
        self.menu.addAction(act_quick)
        self.menu.addAction(act_corpus)
        self.menu.addAction(act_style)
        self.menu.addAction(act_hide)
        self.menu.addSeparator()
        self.menu.addAction(act_quit)
        self.tray.setContextMenu(self.menu)
        self.tray.setToolTip("砂狼白子 Q版桌宠 · " + self.skin["label"])
        self.tray.show()
        if old_menu is not None:
            old_menu.deleteLater()

    def quit_app(self):
        self.save_progress()
        self.bubble_overlay.hide_bubble()
        QApplication.quit()

    def toggle_top(self, checked):
        self.always_top = bool(checked)
        flags = self.windowFlags()
        if checked:
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.show()
        self.bubble_overlay.set_top(checked)

    def toggle_visible(self):
        if self.isVisible():
            self.bubble_overlay.hide_bubble()
            self.hide()
        else:
            self.show()
            self.raise_()

    def toggle_auto_pose(self, on):
        """待机时自己换姿势的开关。关掉就一直是原本的站姿。"""
        self.auto_pose = bool(on)
        self.cfg["auto_pose"] = self.auto_pose
        save_config(self.cfg)
        if not self.auto_pose and self.action == "pose":
            # 正在摆的待机姿势立刻收掉
            self.action = None
            self.pose_hold = None
            self.pose_hold_ms = 0

    def contextMenuEvent(self, ev):
        self.menu.exec(ev.globalPos())

    # ---------------- 气泡 ----------------
    def say(self, src=None, sfx=None):
        """说一句话，并摆出和这句话相配的表情（顺带出个相配的音效）。

        src 可以是：
          - None      → 从日常语料里随便挑一句
          - 字符串     → 只说话，姿势不变
          - (姿势, 台词[, 小动作]) → 说话的同时摆出这个姿势
          - 上面这种列表 → 随机挑一条
        气泡和姿势用同一个时长，话说完姿势就收回，不会话都说完了还挂着表情。
        sfx 可以指定音效名，不指定就按姿势自动配。
        """
        if src is None:
            src = getattr(self, "idle_pool", LINES)
        pose = action = None
        if isinstance(src, str):
            text = src
        elif isinstance(src, tuple):
            pose = src[0]
            text = src[1]
            action = src[2] if len(src) > 2 else None
        else:
            pose, text, action = pick_line(
                src, getattr(self, "_last_line_text", None))
        self._last_line_text = text

        ms = max(2200, min(6200, 1300 + len(text) * 110))
        self.bubble = Bubble(text, ms)
        self.wake_up(silent=True)
        if action:
            self.play(action)
        if pose:
            self.hold_pose(pose, ms)
        player = getattr(self, "sfx", None)
        if player is not None and self.isVisible():   # 藏起来的时候不出声
            name = sfx or SFX_POSE.get(pose or "", None)
            if name:
                player.play(name)
        self.update()

    # ---------------- 主循环 ----------------
    def tick(self):
        dt = 16
        self.phase += 0.05
        self.idle_ms += dt
        if self.walk_cd > 0:
            self.walk_cd -= dt
        if self.pose_hold_ms > 0:
            self.pose_hold_ms -= dt
            if self.pose_hold_ms <= 0:
                self.pose_hold = None

        self.tick_progress(dt)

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

        # 待机睡觉：体力越低越容易睡着，深夜更容易犯困
        idle_limit = 60000
        if self.stats["energy"] < 30:
            idle_limit = 26000
        elif self.stats["energy"] < 55:
            idle_limit = 42000
        if self.is_night():
            idle_limit = int(idle_limit * 0.55)
        if (self.idle_ms > idle_limit and not self.sleeping and not self.demo
                and not self.dragging and not self.walking and not self.action):
            self.sleeping = True
            self.blinking = True
            self.sleep_pose = random.choice(self.skin["sleep"] or ["idle"])
            self.pose_hold = None
            self.pose_hold_ms = 0
            self.sfx.play("sleep")

        # 粒子
        self.update_particles(dt)

        # 气泡
        if self.bubble and not self.bubble.tick(dt):
            self.bubble = None

        # 应用位置
        if not self.dragging:
            self.move(self.anchor.x() + int(self.offset.x()),
                      self.anchor.y() + int(self.offset.y()))

        # 独立气泡窗口跟着头顶走：不被本体宽度裁切
        self.sync_bubble_overlay()

        # 姿势变化：记下上一张做交叉淡入，避免表情硬切
        cur_pose = self.current_pose()
        if cur_pose != self.pose_now:
            self.prev_pose = self.pose_now
            self.pose_now = cur_pose
            self.fade_k = 0.0
        if self.fade_k < 1.0:
            self.fade_k = min(1.0, self.fade_k + dt / self.fade_dur)

        self.update()

    # ---------------- 属性衰减 ----------------
    def tick_progress(self, dt):
        self.decay_acc += dt
        if self.hungry_cd > 0:
            self.hungry_cd -= dt

        if self.decay_acc >= 1000:
            mins = self.decay_acc / 60000.0
            self.decay_acc = 0
            rate = 1.55 if self.is_night() else 1.0
            self.stats["hunger"] = clamp(
                self.stats["hunger"] - DECAY["hunger"] * mins * rate)
            self.stats["mood"] = clamp(
                self.stats["mood"] - DECAY["mood"] * mins)
            if self.sleeping:
                self.stats["energy"] = clamp(
                    self.stats["energy"] + 5.0 * mins)
            else:
                self.stats["energy"] = clamp(
                    self.stats["energy"] - DECAY["energy"] * mins * rate)

            # 饿了会自己嘟囔，但别太吵
            if (self.stats["hunger"] < 22 and self.hungry_cd <= 0
                    and not self.dragging and not self.demo):
                self.hungry_cd = 120000
                if not self.sleeping:
                    self.say(HUNGRY_LINES)

        # 定期存档
        self.save_acc += dt
        if self.save_acc >= 30000:
            self.save_acc = 0
            self.save_progress()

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
        """鼠标停在头顶区域 → 摸头反应。摸完要等鼠标离开才会再摸一次。"""
        if self.dragging or self.sleeping:
            self.pat_ms = 0
            self.pat_locked = False
            return
        pt = self.cursor().pos()
        cx = self.x() + self.width() / 2.0
        top = self.y() + self.pad_top + self.disp_h * 0.02
        bot = self.y() + self.pad_top + self.disp_h * 0.52
        half = self.disp_w * 0.42
        inside = (cx - half < pt.x() < cx + half and top < pt.y() < bot)
        if inside:
            # 已经摸过一次：鼠标还赖在头上就不再触发，
            # 否则会「害羞→开心→害羞」每两秒循环一次，看着像表情在乱切
            if self.pat_locked:
                return
            self.pat_ms += dt
            if self.pat_ms > 480 and self.happy_ms <= 0:
                self.make_happy(pat=True)
                self.pat_locked = True
        else:
            self.pat_ms = max(0, self.pat_ms - dt * 2)
            self.pat_locked = False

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
        mood = self.stats["mood"]
        energy = self.stats["energy"]
        # 先掷一次骰子：自己找点事做（看手机 / 钓鱼 / 打电脑 / 钻纸箱…）
        # 默认关掉，只有托盘里手动打开才会在待机时换姿势
        if self.auto_pose and mood > 40 and energy > 30 and random.random() < 0.32:
            name = random.choice(self.skin.get("antic") or ANTIC_POSES)
            dur = random.randint(2800, 5200)
            self.hold_pose(name, dur)
            self.action = "pose"
            self.action_t = 0
            self.action_dur = dur
            self.action_sign = 1
            return
        if mood < 25:
            # 心情低落：只歪头 / 发呆，不主动走动
            pool = ["tilt", "tilt", "look", "sway"]
        elif energy < 25:
            pool = ["stretch", "stretch", "sway", "tilt"]
        else:
            pool = ["sway", "sway", "look", "look", "stretch", "tilt", "hop"]
            if mood > 65:
                pool.append("hop")
        # 溜达有冷却，且只占很小权重，平时基本待在原地
        if self.walk_cd <= 0 and mood >= 35 and energy >= 30:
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
        if self.action == "pose":
            self.pose_hold = None
            self.pose_hold_ms = 0
        self.action = None
        # 心情好就活跃一点，心情差就安静一点
        mood = self.stats["mood"]
        if mood > 70:
            lo, hi = 2600, 6000
        elif mood < 30:
            lo, hi = 6000, 12000
        else:
            lo, hi = 3500, 8000
        self.next_action_ms = random.randint(lo, hi)

    # ---------------- 走路 ----------------
    def start_walk(self, announce=True, target=None, returning=False, dash=False):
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
        self.dashing = dash
        self.dash_speed = 8.6 if dash else 2.6
        self.action = None
        self.idle_ms = 0
        if not returning:
            self.walk_cd = 90000      # 溜达完至少隔 90 秒才会再走
        self.wake_up()
        if announce and random.random() < 0.6:
            self.say(WALK_LINES)

    def step_walk(self, dt):
        dx = self.walk_target - self.anchor.x()
        if abs(dx) <= 3:
            self.anchor.setX(self.walk_target)
            self.walking = False
            self.walk_bob = 0.0
            was_dash = getattr(self, "dashing", False)
            self.dashing = False
            self.dash_speed = 2.6
            self.squash = -0.26 if was_dash else -0.13
            self.squash_vel = 0.0
            self.next_action_ms = random.randint(3500, 8000)
            if was_dash:
                self.say(DASH_END_LINES)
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
        sp = getattr(self, "dash_speed", 2.6)
        # 饿了 / 心情差就走得慢一点
        if self.stats["hunger"] < 25 or self.stats["mood"] < 25:
            sp *= 0.65
        self.anchor.setX(self.anchor.x() + d * sp)
        self.walk_phase += 0.30 if sp < 4 else 0.52
        amp = 4.5 if sp < 4 else 6.5
        self.walk_bob = -abs(math.sin(self.walk_phase)) * amp
        lean = 3.0 if sp < 4 else 7.5
        self.act_tilt += math.sin(self.walk_phase) * lean * d
        if sp >= 4:
            self.act_tilt += d * 5.0          # 骑车时整体前倾
        self.idle_ms = 0

    # ---------------- 开心 / 粒子 ----------------
    def make_happy(self, pat=False):
        self.happy_ms = 2200
        self.pat_ms = 0
        self.hop_vel -= 2.6
        self.spawn_hearts(3)
        self.wake_up()
        if pat:
            self.counters["pats"] += 1
            self.stats["mood"] = clamp(self.stats["mood"] + 2.5)
            self.add_affection(1.0)
            # 有专门的摸头立绘就用它，没有就用害羞
            self.hold_pose("pat" if "pat" in self.poses else "shy", 1500)
        if pat and random.random() < 0.45:
            self.say(PAT_LINES, sfx="pat")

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
            p.save()
            p.translate(q["x"], q["y"])
            if q.get("kind") == "onigiri":
                self._draw_onigiri(p, q["size"] * grow, a)
            else:
                r, g, b = q["hue"]
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(r, g, b, a))
                p.drawPath(heart_path(q["size"] * grow))
            p.restore()

    def _draw_onigiri(self, p, size, a):
        """一个小饭团：白色圆角三角 + 底部一条海苔。"""
        s = size
        tri = QPolygonF([
            QPointF(0, -s * 0.62),
            QPointF(s * 0.56, s * 0.46),
            QPointF(-s * 0.56, s * 0.46),
        ])
        # 先垫一层很淡的投影，白色三角才不会融进浅色背景
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(120, 132, 152, int(a * 0.30)))
        p.drawPolygon(QPolygonF([QPointF(pt.x(), pt.y() + s * 0.09) for pt in tri]))
        p.setPen(QPen(QColor(150, 162, 184, int(a * 0.9)), max(1.2, s * 0.06)))
        p.setBrush(QColor(252, 250, 246, a))
        p.drawPolygon(tri)
        # 海苔只贴在底部中间一小条，太大会变成黑块
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(56, 62, 76, a))
        p.drawRoundedRect(QRectF(-s * 0.24, s * 0.12, s * 0.48, s * 0.34),
                          s * 0.05, s * 0.05)

    # ---------------- 视线 / 眨眼 / 按键 ----------------
    def wake_up(self, silent=False):
        self.idle_ms = 0
        if self.sleeping:
            self.sleeping = False
            self.blinking = False
            player = getattr(self, "sfx", None)
            if player is not None and not silent:
                player.play("wake")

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
        QTimer.singleShot(BLINK_LEN_MS, self.end_blink)

    def end_blink(self):
        if self.action != "stretch":
            self.blinking = False
        self.update()
        # 偶尔连眨两下，比每次都一模一样自然
        if not self.sleeping and random.random() < 0.22:
            QTimer.singleShot(random.randint(150, 250), self.do_blink)
        self.blink_timer.start(random.randint(BLINK_MIN_MS, BLINK_MAX_MS))

    def check_keys(self):
        down = any_key_pressed()
        if down and not self.key_was_down:
            self.wake_up()
            self.hop_vel -= 0.9
            self.tilt_vel += random.choice([-0.12, 0.12])
        self.key_was_down = down

    # ---------------- 绘制 ----------------
    def draw_sprite(self, p, pix, cx, base_y, sx, sy):
        """把一张立绘按当前的呼吸 / 倾斜 / 挤压画到脚底基准线上。"""
        p.save()
        p.translate(cx + self.gaze_x, base_y + self.gaze_y)
        p.rotate(self.tilt + self.act_tilt + self.gaze_x * 0.35)
        p.scale(sx, sy)
        p.translate(-self.disp_w / 2.0, -self.disp_h)
        p.drawPixmap(0, 0, self.disp_w, self.disp_h, pix)
        p.restore()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)

        pose_name = self.pose_now
        pix = self.poses.get(pose_name, self.poses["idle"])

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

        # 骑车冲刺时的风线（画在角色后面）
        if getattr(self, "dashing", False):
            self.draw_speed_lines(p, cx, base_y)

        # 换姿势时新的那张淡入盖上去（底图保持不透明，避免半透明重影）。
        # 眨眼不做淡入：闭眼只 120ms，淡入会让眼睛闭不到底，看着像抽搐。
        if (self.fade_k < 1.0 and self.prev_pose
                and self.prev_pose != pose_name and not self.walking
                and pose_name != "blink" and self.prev_pose != "blink"):
            prev = self.poses.get(self.prev_pose)
            if prev is not None and prev.cacheKey() != pix.cacheKey():
                self.draw_sprite(p, prev, cx, base_y, sx, sy)
                p.setOpacity(self.fade_k)
        self.draw_sprite(p, pix, cx, base_y, sx, sy)
        p.setOpacity(1.0)

        cy = base_y - self.disp_h / 2.0     # 形象中心，给 Zzz / 气泡定位用

        # 睡觉 Zzz（自带 Zzz 的姿势就不重复画了）
        if self.sleeping and pose_name not in self.skin["sleep_zzz"]:
            self.draw_zzz(p, cx, cy)

        # 飘心
        self.draw_particles(p)

    def sync_bubble_overlay(self):
        """把台词气泡交给独立窗口画，位置和淡出跟本体同步。"""
        ov = getattr(self, "bubble_overlay", None)
        if ov is None:
            return
        if not self.bubble or not self.isVisible():
            ov.hide_bubble()
            return
        ratio = self.bubble.life / self.bubble.max_life
        alpha = 255 if ratio > 0.2 else int(255 * (ratio / 0.2))
        pose_name = self.pose_now
        top_frac = self.pose_top.get(pose_name, 0.15)
        breath = math.sin(self.phase) * (3.0 if self.sleeping else 2.0)
        base_y = self.pad_top + self.disp_h + breath + self.hop + self.walk_bob
        head_y = base_y - self.disp_h * (1.0 - top_frac)
        tip_gx = self.x() + self.width() / 2.0 + self.sway_x
        tip_gy = self.y() + head_y - 6
        ov.show_bubble(self.bubble.text, alpha, tip_gx, tip_gy)

    def draw_speed_lines(self, p, cx, base_y):
        """冲刺时在身后拖出几条风线。"""
        d = 1 if self.walk_target > self.anchor.x() else -1
        back = cx - d * self.disp_w * 0.40
        p.save()
        for i in range(7):
            ph = (self.walk_phase * 0.55 + i * 1.37) % 1.0
            yy = base_y - self.disp_h * (0.14 + 0.68 * ((i * 0.19) % 1.0))
            ln = self.disp_w * (0.42 + 0.34 * ph)
            a = int(190 * (1 - ph) ** 0.7)
            if a <= 4:
                continue
            g = QLinearGradient(back, 0, back - d * ln, 0)
            g.setColorAt(0.0, QColor(255, 255, 255, a))
            g.setColorAt(0.45, QColor(168, 205, 245, int(a * 0.85)))
            g.setColorAt(1.0, QColor(168, 205, 245, 0))
            p.setPen(QPen(QBrush(g), 3.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(back, yy), QPointF(back - d * ln, yy))
        p.restore()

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

    # 气泡已改由 BubbleOverlay 独立绘制（见 sync_bubble_overlay）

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
                    self.on_click()
            self.offset = QPointF(0, 0)
            self.stretch = 0
            ev.accept()

    def mouseDoubleClickEvent(self, ev):
        self.wake_up()
        self.hop_vel -= 3.0
        self.make_happy()
        self.hold_pose("surprised", 900)
        self.say(("shy", "诶？要抱抱吗……"))
        ev.accept()

    def enterEvent(self, ev):
        if self.sleeping:
            self.wake_up()
        super().enterEvent(ev)

    def closeEvent(self, ev):
        self.save_progress()
        self.bubble_overlay.hide_bubble()
        super().closeEvent(ev)


def sfx_selftest():
    """--sfx-test：把音效后端和播放状态写进 sfx_test.txt，方便在打包版里排查。"""
    app = QApplication(sys.argv)
    w = ShirokoPet()
    out = []

    e = w.sfx.effects.get("happy")

    def probe():
        if e is not None:
            out.append("t=%dms status=%s playing=%s"
                       % (probe.t, e.status(), e.isPlaying()))
        probe.t += 250
        if probe.t < 2000:
            QTimer.singleShot(250, probe)
        else:
            with open(os.path.join(BASE, "sfx_test.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
            app.quit()

    probe.t = 0
    out.append("backend=" + w.sfx.backend)
    out.append("sfx_dir=" + SFX_DIR)
    out.append("level=%d effects=%d" % (w.sfx.level, len(w.sfx.effects)))
    w.sfx.play("happy")
    QTimer.singleShot(50, probe)
    app.exec()


def main():
    if "--sfx-test" in sys.argv:
        sfx_selftest()
        return
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    w = ShirokoPet()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
