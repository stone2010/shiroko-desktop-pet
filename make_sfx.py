# -*- coding: utf-8 -*-
"""合成桌宠的音效（不依赖任何素材包，纯 numpy 生成 16bit PCM WAV）。

为什么自己合成：
- 免费音效站要么要登录、要么授权不允许随仓库分发；
- 自己合成的每个音都能精确对上「动作 + 台词的情绪」，还能做得短、轻、不刺耳；
- 体积极小（20 个文件不到 1MB），离线可用。

音色统一用 C 大调五声音阶（C D E G A）的铃 / 马林巴质感，
怎么随机组合都不会难听；包络都是「快起 + 指数衰减」，听起来是「叮」而不是「哔」。

用法：
    python make_sfx.py                 # 输出到 assets/sfx/
    python make_sfx.py out_dir
"""
import math
import os
import sys
import wave

import numpy as np

SR = 44100

# 五声音阶（C5 起）
C5, D5, E5, G5, A5 = 523.25, 587.33, 659.25, 783.99, 880.00
C6, D6, E6 = 1046.50, 1174.66, 1318.51
F4, G4, A4, C4, E4 = 349.23, 392.00, 440.00, 261.63, 329.63
B3 = 246.94


# ---------------- 基础工具 ----------------
def t_axis(dur):
    return np.arange(int(SR * dur)) / SR


def env_ad(n, attack=0.006, decay=0.9, power=3.0):
    """快起 + 指数衰减的包络（0..1）。"""
    a = max(1, int(SR * attack))
    e = np.ones(n)
    e[:a] = np.linspace(0.0, 1.0, a) ** 0.6
    tail = np.linspace(0.0, 1.0, max(1, n - a))
    e[a:] = np.exp(-tail * decay * power)
    return e


def tone(freq, dur, harm=(1.0, 0.0, 0.0, 0.0), attack=0.005, decay=1.0,
         vib_hz=0.0, vib_depth=0.0, glide=1.0):
    """正弦叠加（harm 是 1~4 次谐波的相对音量），可选颤音和滑音。"""
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = freq * np.ones(n)
    if glide != 1.0:
        f = np.linspace(freq, freq * glide, n)
    if vib_hz > 0:
        f = f * (1.0 + vib_depth * np.sin(2 * np.pi * vib_hz * t))
    phase = 2 * np.pi * np.cumsum(f) / SR
    out = np.zeros(n)
    for i, amp in enumerate(harm):
        if amp:
            out += amp * np.sin(phase * (i + 1))
    return out * env_ad(n, attack, decay)


def bell(freq, dur, decay=1.0, attack=0.004):
    """铃音：基频 + 2 次 + 3 次泛音，高次衰减更快。"""
    n = int(SR * dur)
    t = np.arange(n) / SR
    phase = 2 * np.pi * freq * t
    out = (np.sin(phase) * np.exp(-t * 5.0 * decay)
           + 0.42 * np.sin(phase * 2.0) * np.exp(-t * 9.0 * decay)
           + 0.18 * np.sin(phase * 3.01) * np.exp(-t * 14.0 * decay)
           + 0.07 * np.sin(phase * 4.97) * np.exp(-t * 20.0 * decay))
    a = max(1, int(SR * attack))
    out[:a] *= np.linspace(0, 1, a) ** 0.5
    return out


def marimba(freq, dur, decay=1.0):
    n = int(SR * dur)
    t = np.arange(n) / SR
    ph = 2 * np.pi * freq * t
    out = (np.sin(ph) * np.exp(-t * 7.0 * decay)
           + 0.25 * np.sin(ph * 4.0) * np.exp(-t * 18.0 * decay))
    a = max(1, int(SR * 0.003))
    out[:a] *= np.linspace(0, 1, a)
    return out


def bandpass(x, lo, hi, soft=0.25):
    """FFT 带通（短片段够用，不需要 scipy）。"""
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    lo_w = max(1.0, lo * soft)
    hi_w = max(1.0, hi * soft)
    m = np.ones_like(f)
    m[f < lo - lo_w] = 0.0
    m[f > hi + hi_w] = 0.0
    ramp_lo = (f >= lo - lo_w) & (f < lo + lo_w)
    if ramp_lo.any():
        m[ramp_lo] = np.linspace(0, 1, ramp_lo.sum())
    ramp_hi = (f > hi - hi_w) & (f <= hi + hi_w)
    if ramp_hi.any():
        m[ramp_hi] = np.linspace(1, 0, ramp_hi.sum())
    return np.fft.irfft(X * m, n)


def noise(dur, lo=800, hi=4200, attack=0.002, decay=3.0):
    n = int(SR * dur)
    x = np.random.RandomState(7).randn(n)
    x = bandpass(x, lo, hi)
    return x * env_ad(n, attack, 1.0, decay)


def sweep_noise(dur, f0, f1, lo=400, hi=6000, decay=1.4):
    """噪声扫频：做「唰」「呼」这类气声。"""
    n = int(SR * dur)
    x = np.random.RandomState(11).randn(n)
    # 分 8 段各自带通再交叉淡化，近似扫频
    seg = 8
    out = np.zeros(n)
    edges = np.linspace(0, n, seg + 1).astype(int)
    for i in range(seg):
        a, b = edges[i], edges[i + 1]
        if b <= a:
            continue
        c = f0 * (f1 / f0) ** (i / (seg - 1.0))
        part = bandpass(x[a:b], c * 0.7, c * 1.4)
        w = np.hanning(b - a + 2)[1:-1]
        out[a:b] += part * (w if len(w) == b - a else 1.0)
    return out * env_ad(n, 0.004, 1.0, decay)


def mix(*parts, offset=0.0):
    """把若干片段按时间叠加（offset 单位秒，负数表示提前）。"""
    n = max(int(SR * offset) + len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def place(base, sig, at):
    """把 sig 放到 base 的 at 秒处（就地扩展）。"""
    i = int(SR * at)
    need = i + len(sig)
    if need > len(base):
        base = np.concatenate([base, np.zeros(need - len(base))])
    base[i:i + len(sig)] += sig
    return base


def seq(*sigs, gap=0.0):
    parts = []
    for i, s in enumerate(sigs):
        parts.append(s)
        if i < len(sigs) - 1 and gap:
            parts.append(np.zeros(int(SR * gap)))
    return np.concatenate(parts)


def normalize(x, peak=0.72):
    m = float(np.max(np.abs(x))) or 1.0
    return x / m * peak


def fade_out(x, ms=8):
    n = min(len(x), int(SR * ms / 1000.0))
    if n > 1:
        x = x.copy()
        x[-n:] *= np.linspace(1, 0, n)
    return x


def save(path, x):
    x = fade_out(normalize(x))
    pcm = np.clip(x * 32767.0, -32768, 32767).astype("<i2")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return len(pcm) / float(SR)


# ---------------- 具体音效 ----------------
def s_click(freq):
    """点一下：短促的木质「嗒」，带一点气声。"""
    return mix(marimba(freq, 0.13, decay=1.5) * 0.9,
               noise(0.03, 1500, 6000, decay=5.0) * 0.18)


def s_pat():
    """摸头：两下闷闷的「噗」，加一点亮亮的尾音。"""
    thump = tone(150, 0.09, harm=(1.0, 0.3, 0.1), decay=2.2, glide=0.8) * 0.9
    out = mix(thump, noise(0.05, 200, 1200, decay=5.0) * 0.25)
    out = place(out, thump * 0.7, 0.11)
    out = place(out, bell(C6, 0.22, decay=1.4) * 0.22, 0.14)
    return out


def s_happy():
    """开心：三个音往上跳，马林巴。"""
    return seq(marimba(C5, 0.10) * 0.85,
               marimba(E5, 0.10) * 0.85,
               marimba(G5, 0.26, decay=0.8) * 0.9, gap=0.045)


def s_shy():
    """害羞：软软的两音，带颤音，尾巴拖一点。"""
    a = tone(E5, 0.20, harm=(1.0, 0.18), decay=1.4, vib_hz=5.5, vib_depth=0.006) * 0.7
    b = tone(G5, 0.34, harm=(1.0, 0.15), decay=1.1, vib_hz=5.0, vib_depth=0.007) * 0.65
    return seq(a, b, gap=0.05)


def s_sad():
    """难过：往下掉的两音，音色暗一点。"""
    a = tone(A4, 0.20, harm=(1.0, 0.12), decay=1.5) * 0.6
    b = tone(F4, 0.40, harm=(1.0, 0.10), decay=1.1) * 0.55
    return seq(a, b, gap=0.04)


def s_angry():
    """生气：低音 + 轻微粗糙感，很短。"""
    base = tone(196, 0.22, harm=(1.0, 0.45, 0.25, 0.12), decay=1.8, glide=0.88)
    grit = bandpass(np.random.RandomState(3).randn(len(base)), 120, 900) * 0.25
    return mix(base * 0.8, grit * env_ad(len(base), 0.003, 1.0, 2.5))


def s_cry():
    """哭：下行三音 + 颤音，收得软。"""
    parts = []
    for f, d, v in ((G4, 0.16, 0.6), (E4, 0.18, 0.65), (C4, 0.34, 0.7)):
        parts.append(tone(f, d, harm=(1.0, 0.2), decay=1.2,
                          vib_hz=7.5, vib_depth=0.012) * v)
    return seq(*parts, gap=0.02)


def s_surprised():
    """惊讶：快速上滑的「咦」。"""
    return tone(520, 0.13, harm=(1.0, 0.3), decay=1.6, glide=2.1) * 0.75


def s_eat():
    """吃东西：三下短促的脆响。"""
    out = np.zeros(int(SR * 0.02))
    for i, at in enumerate((0.0, 0.075, 0.15)):
        out = place(out, noise(0.045, 1200, 5200, attack=0.001, decay=6.0)
                    * (0.9 - i * 0.18), at)
    return out


def s_drink():
    """喝水：一声闷闷的吞咽。"""
    return mix(tone(210, 0.16, harm=(1.0, 0.25), decay=2.0, glide=1.25) * 0.7,
               noise(0.10, 150, 900, decay=4.0) * 0.22)


def s_level():
    """好感升级：四音上行 + 高频闪光。"""
    out = seq(marimba(C5, 0.11) * 0.8, marimba(E5, 0.11) * 0.82,
              marimba(G5, 0.12) * 0.85, marimba(C6, 0.40, decay=0.7) * 0.9,
              gap=0.055)
    for i, f in enumerate((C6, E6, D6)):
        out = place(out, bell(f, 0.30, decay=1.6) * 0.18, 0.42 + i * 0.07)
    return out


def s_hat():
    """换帽子：布料摩擦的「唰」。"""
    return mix(sweep_noise(0.20, 700, 3800, decay=2.6) * 0.55,
               bell(G5, 0.18, decay=1.8) * 0.16)


def s_sleep():
    """睡着：慢慢下沉的呼气。"""
    return mix(tone(320, 0.55, harm=(1.0, 0.12), decay=0.9, glide=0.62) * 0.42,
               noise(0.55, 200, 1400, attack=0.06, decay=1.6) * 0.18)


def s_wake():
    """醒来：轻轻往上一挑。"""
    return mix(tone(480, 0.14, harm=(1.0, 0.25), decay=1.8, glide=1.5) * 0.5,
               bell(E5, 0.20, decay=1.8) * 0.2)


def s_dash():
    """雪橇冲刺：一段气声呼啸。"""
    return mix(sweep_noise(0.55, 500, 2600, decay=1.2) * 0.6,
               tone(140, 0.5, harm=(1.0, 0.2), decay=1.0, glide=1.6) * 0.18)


def s_win():
    """猜拳赢：明亮的两音。"""
    return seq(bell(G5, 0.16, decay=1.3) * 0.7, bell(C6, 0.34, decay=0.9) * 0.8,
               gap=0.06)


def s_lose():
    """猜拳输：闷闷的下行。"""
    return seq(marimba(G4, 0.14) * 0.6, marimba(E4, 0.30, decay=0.8) * 0.55,
               gap=0.05)


def s_error():
    """吃不下了：两声「不」。"""
    a = tone(330, 0.09, harm=(1.0, 0.4), decay=2.4) * 0.45
    return seq(a, a * 0.9, gap=0.06)


def s_blip():
    """只是说话：极轻的一声，当作「她出了个声」。"""
    return mix(marimba(A5, 0.07, decay=2.2) * 0.5,
               noise(0.02, 2000, 7000, decay=6.0) * 0.10)


BUILD = {
    "click1": lambda: s_click(C6),
    "click2": lambda: s_click(A5),
    "click3": lambda: s_click(G5),
    "pat": s_pat,
    "happy": s_happy,
    "shy": s_shy,
    "sad": s_sad,
    "angry": s_angry,
    "cry": s_cry,
    "surprised": s_surprised,
    "eat": s_eat,
    "drink": s_drink,
    "level": s_level,
    "hat": s_hat,
    "sleep": s_sleep,
    "wake": s_wake,
    "dash": s_dash,
    "win": s_win,
    "lose": s_lose,
    "error": s_error,
    "blip": s_blip,
}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "assets", "sfx")
    os.makedirs(out, exist_ok=True)
    total = 0
    for name, fn in BUILD.items():
        x = fn()
        d = save(os.path.join(out, name + ".wav"), x)
        total += os.path.getsize(os.path.join(out, name + ".wav"))
        print("%-11s %5.2fs" % (name, d))
    print("输出 %d 个音效 -> %s（共 %.1f KB）"
          % (len(BUILD), out, total / 1024.0))


if __name__ == "__main__":
    main()
