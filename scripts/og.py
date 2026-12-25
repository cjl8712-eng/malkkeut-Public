#!/usr/bin/env python3
"""공유 그림(og:image, 1200×630). 저장소에 든 글꼴만 쓴다."""
from __future__ import annotations

import os
import re

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "assets", "fonts-src")
PAPER, INK, SOFT, PEN, SEAL = (243, 238, 221), (25, 24, 19), (91, 84, 67), (184, 52, 31), (30, 74, 62)
W, H, X = 1200, 630, 72
LEAD, BIG_TOP, BIG_H = 1.36, 192, 272
_fonts = {}


def font(name: str, size: int):
    if (name, size) not in _fonts:
        _fonts[(name, size)] = ImageFont.truetype(os.path.join(FONT_DIR, name), size)
    return _fonts[(name, size)]


def serif(size): return font("NanumMyeongjo-Bold.ttf", size)
def sans(size): return font("NotoSansKR-Regular.otf", size)


def wrap(text: str, f, width: int) -> list[str]:
    """낱말 단위로 줄을 바꾼다. 한 낱말이 한 줄보다 길 때만 글자에서 자른다."""
    lines, cur = [], ""
    for token in text.split(" "):
        trial = f"{cur} {token}".strip()
        if f.getlength(trial) <= width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        while f.getlength(token) > width:
            cut = next(i for i in range(len(token), 0, -1) if f.getlength(token[:i]) <= width)
            lines.append(token[:cut])
            token = token[cut:]
        cur = token
    return lines + ([cur] if cur else [])


def fit(text: str, make, sizes, width: int, max_lines: int, height: int = 10 ** 6):
    """들어가는 크기 가운데 가장 큰 것. 마지막 줄에 한두 글자만 남으면 더 줄여 본다."""
    keep = None
    for size in sizes:
        lines = wrap(text, make(size), width)
        if len(lines) > max_lines or len(lines) * int(size * LEAD) > height:
            continue
        keep = keep or (size, lines)
        if len(lines) == 1 or make(size).getlength(lines[-1]) > width * .22:
            return size, lines
    if keep:
        return keep
    lines = lines[:max_lines]
    lines[-1] = lines[-1][:-1] + "…"
    return size, lines


def balanced(text: str, make, sizes, width: int, max_lines: int, height: int):
    """쉼표로 나뉜 두 토막은 쉼표에서 줄을 바꾸는 편이 읽기 좋다."""
    if "’" in text and ", ‘" in text:
        a, b = re.split(r", (?=‘)", text, maxsplit=1)
        for size in sizes:
            if max(make(size).getlength(a + ","), make(size).getlength(b)) <= width:
                return size, [a + ",", b]
    return fit(text, make, sizes, width, max_lines, height)


def render(path: str, top: str, big: str, bottom: str, week: str):
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.text((X, 48), "말끝", font=serif(40), fill=INK)
    x = X + d.textlength("말끝", font=serif(40)) + 6
    d.ellipse([x, 76, x + 12, 88], fill=PEN)
    d.text((W - X, 58), f"측정 주 {week}", font=sans(24), fill=SEAL, anchor="ra")
    d.line([X, 112, W - X, 112], fill=INK, width=3)
    d.line([X, 118, W - X, 118], fill=INK, width=1)
    d.text((X, 140), top, font=sans(28), fill=SOFT)

    size, lines = balanced(big, serif, range(92, 43, -4), W - 2 * X, 3, BIG_H)
    lead = int(size * LEAD)
    y = BIG_TOP + max(0, (BIG_H - lead * len(lines)) // 2)
    for ln in lines:
        d.text((X, y), ln, font=serif(size), fill=INK)
        y += lead

    _, sub = fit(bottom, sans, (32, 29, 26), W - 2 * X, 2)
    y = 528 - 40 * len(sub)
    for ln in sub:
        d.text((X, y), ln, font=sans(32 if len(sub) == 1 and sans(32).getlength(ln) <= W - 2 * X else 26), fill=PEN)
        y += 40
    d.line([X, 552, W - X, 552], fill=INK, width=1)
    d.text((X, 568), "출처: GenRank.com", font=sans(24), fill=INK)
    d.text((W - X, 570), "AI 답변에 나온 횟수 · 품질·판매 순위 아님", font=sans(22), fill=SOFT, anchor="ra")
    img.quantize(24, dither=Image.Dither.NONE).save(path, "PNG")


def render_all(jobs, folder: str, week: str):
    os.makedirs(folder, exist_ok=True)
    done = set()
    for name, (top, big, bottom) in jobs:
        if name not in done:
            done.add(name)
            render(os.path.join(folder, name + ".png"), top, big, bottom, week)
    kb = sum(os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder)) // 1024
    print(f"[공유 그림] {len(done)}장, {kb}KB")
