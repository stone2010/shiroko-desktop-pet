# 砂狼白子 Q版桌面宠物

《蔚蓝档案》砂狼白子（Sunaookami Shiroko）的 Q 版桌面宠物，基于 PySide6 实现的独立窗口程序。

透明无边框、始终置顶，贴在任务栏上方。会呼吸、眨眼、自己做小动作，还能摸头、拖拽、说话。

![screenshot](docs/screenshot.png)

四套表情帧（睁眼 / 眨眼 / 困倦 / 弯眼笑）：

![expressions](docs/expressions.png)

## 特性

- **贴纸化渲染**：白描边 + 灰蓝细边 + 投影，白头发也不会糊在背景里
- **表情帧**：睁眼 / 眨眼 / 困倦 / 弯眼笑，四套贴图，睡觉和开心时自动切换，还会叠一层腮红
- **动作系统**：摇摆 / 张望 / 伸懒腰 / 歪头 / 小跳，随机触发，不是死循环
- **走路溜达**：沿屏幕横移，走完自动回到默认位置
- **物理手感**：拖拽随速度倾斜拉伸，松手带惯性，落地挤压回弹（弹簧模拟，有过冲）
- **互动**：单击说话、双击抱抱、摸头会开心（飘心 + 弹跳）
- **视线跟随**：头会朝鼠标方向轻微转动
- **待机睡觉**：60 秒无操作眼皮下垂 + 飘 Zzz
- **默认位置可自定义**：拖到哪，右键「把当前位置设为默认位置」即可

## 快速开始（Windows）

1. 安装 [Python 3.9+](https://www.python.org/downloads/)（安装时勾选 **Add Python to PATH**）
2. 双击 **`setup.bat`**

首次运行会自动创建 `.venv` 并安装 PySide6（约 100MB，只需一次），然后桌宠就出现在右下角。
之后双击 **`start.vbs`** 即可静默启动（不弹黑窗口）。

## 手动安装

```bash
python -m venv .venv
.venv\Scripts\activate          # PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python pet.py
```

想一次看全所有动作：

```bash
python pet.py --demo            # 每 2.4 秒自动切换一个动作
```

## 操作

| 操作 | 反应 |
|---|---|
| 单击 | 说一句随机台词（气泡） |
| 双击 | 弹跳 + 飘心 +「诶？要抱抱吗……」 |
| 鼠标停在头顶 0.5 秒 | 摸头 → 开心（飘心 + 弹跳），偶尔说「唔…嗯。」 |
| 按住拖动 | 随速度倾斜 / 拉伸，被拎着时会小幅挣扎 |
| 松手 | 带惯性甩出去，落地挤压回弹 |
| 鼠标靠近 | 头朝鼠标方向轻转 |
| 打字 | 轻微跳动 + 歪头 |
| 右键点她 | 弹出菜单 |
| 托盘图标右键 | 置顶 / 溜达 / 开心 / 设默认位置 / 回默认位置 / 说句话 / 隐藏 / 退出 |

## 自定义默认位置

出厂在**右下角**。

1. 把她拖到喜欢的位置
2. 右键 →「把当前位置设为默认位置」
3. 坐标存进 `pet_config.json`，下次启动也在那儿

溜达出去后会自动走回这个位置；手动拎起来会取消这次自动回位。

## 调参

| 想改什么 | 改哪里 |
|---|---|
| 大小 | `pet.py` 的 `self.scale = 0.30`（0.22~0.5） |
| 离任务栏高度 | `self.pad_bottom = 8`（越小越贴） |
| 台词 | `LINES` / `PAT_LINES` / `WALK_LINES` |
| 动作频率 | `next_action_ms` 的 `random.randint(3500, 8000)` |
| 溜达冷却 | `start_walk` 里的 `self.walk_cd = 90000` |
| 走路速度 | `step_walk` 里的 `d * 2.6` |
| 待机睡觉时间 | `self.idle_ms > 60000` |

## 重新生成素材

素材是从 `assets/source.png` 抠出来的。想调抠图 / 描边 / 表情：

```bash
pip install -r requirements-dev.txt
python make_assets.py      # 抠图 + 贴纸化（重做底图时用）
python make_eyes.py        # 由贴纸底图生成 眨眼 / 困倦 / 弯眼笑 三帧
python fix_edge.py         # 修掉左侧被原图画布切断的直边
```

`make_eyes.py` 的原理不是「擦掉眼睛再画一条线」，而是像真实眼皮一样**从上往下盖住**，
所以不会出现白斑、灰块或涂抹条纹；`fix_edge.py` 把原图切出来的竖直断口削成带发缝的轮廓。

## 目录结构

```
shiroko_pet/
├─ pet.py                    主程序
├─ make_assets.py            素材生成（抠图 / 贴纸化）
├─ make_eyes.py              表情帧生成（眼皮覆盖）
├─ fix_edge.py               左侧断口修形
├─ setup.bat                 一键安装依赖并启动
├─ start.vbs                 静默启动
├─ requirements.txt          运行依赖
├─ requirements-dev.txt      素材生成依赖
├─ assets/
│  ├─ source.png                     原始插画
│  ├─ shiroko_sticker.png            贴纸版 · 睁眼
│  ├─ shiroko_sticker_blink.png      贴纸版 · 眨眼
│  ├─ shiroko_sticker_sleepy.png     贴纸版 · 困倦（睡觉用）
│  └─ shiroko_sticker_happy.png      贴纸版 · 弯眼笑
├─ docs/screenshot.png       预览图
└─ README.md
```

## 已知限制

- 仅支持 **Windows**（用了 `ctypes.windll.user32` 做按键轮询和窗口操作）
- 透明窗口的整个矩形区域都会接收鼠标事件，所以她周围有一圈不可见的「死区」，宽度约等于描边留白
- 窗口是 `Tool` 类型，不会出现在任务栏和 Alt+Tab 里

## 版权

角色「砂狼白子」及原始插画版权归 **NEXON Games / Yostar / 蔚蓝档案** 及相关画师所有。

本项目是非官方粉丝作品，仅供**个人学习与本地使用**，请勿商用或二次分发素材。
