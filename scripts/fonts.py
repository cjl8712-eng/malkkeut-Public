#!/usr/bin/env python3
"""화면에 쓴 글자만 남겨 글꼴을 WOFF2 로 줄인다. 원본은 assets/fonts-src (SIL OFL 1.1)."""
from __future__ import annotations

import glob
import os

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = [("serif-regular", "NanumMyeongjo-Regular.ttf"), ("serif-bold", "NanumMyeongjo-Bold.ttf"),
         ("sans-regular", "NotoSansKR-Regular.otf"), ("sans-bold", "NotoSansKR-Bold.otf")]
# 붙여 넣은 답과 직접 적은 질문도 같은 글꼴로 보이게 자주 쓰는 글자를 더한다.
COMMON = ("가각간감갑값강같개거걱건걸검것게겠격견결경계고곡곤골곰곳공과관광괜교구국군권귀규그근글금급기긴길김까깨꼭끝나난날남낮내너널넣네녀년노녹놀높누눈뉴능니다단달담당대더덕덜데도독돈돌동되된두드든들등디따때또"
          "라락란람래량러런럽레려력련령로록론료루류르른름리린림립마막만많말맛망맞매먹먼메며면명모목몰몸못무문물미민밀바박반받발밤방배백버번벌법베벨변별병보복본볼봉부북분불브블비빈빌빠사산살삼상새색생서석선설성세셀소속손솔송수순"
          "숙술쉬스슬습시식신실심싱싸쓰쓸씨아악안않알압앞애야약양어언얼업없었에여역연열염영예오온올와완외요용우운울웃워원월위유육율으은을음응의이인일임입있자작잔잘잠장재저적전절점접정제져조족존좀종좋죄주준줄중즈증지직진질집짜쪽"
          "차착찬찮참창찾채책처천청체초촌최추축출충취치친칠침카칸캐캠커컴케코콜크큰클키타탁탈태택터털텐템토통투트특튼틀티파판팔패팩퍼페편평포폭폰표품풍프플피필하학한할함합항해했행향허험현형혜호혼홈화환활황회획효후훈휴흔희히힌")


def used_chars(dist: str) -> str:
    chars = set("".join(chr(c) for c in range(0x20, 0x7F)) + "·…‘’“”–—×₩↗㎡℃" + COMMON)
    for pat in ("**/*.html", "**/*.json", "static/app.js"):
        for p in glob.glob(os.path.join(dist, pat), recursive=True):
            with open(p, encoding="utf-8") as f:
                chars.update(f.read())
    return "".join(sorted(c for c in chars if c >= " "))


def build_fonts(dist: str):
    out = os.path.join(dist, "static", "fonts")
    os.makedirs(out, exist_ok=True)
    text, sizes, missing = used_chars(dist), [], set()
    for name, src in FONTS:
        font = TTFont(os.path.join(ROOT, "assets", "fonts-src", src))
        cmap = font.getBestCmap()
        missing |= {c for c in text if ord(c) not in cmap and "가" <= c <= "힣"} if name == "sans-regular" else set()
        opt = subset.Options()
        opt.flavor, opt.layout_features, opt.notdef_outline = "woff2", ["kern", "liga"], True
        opt.hinting = False
        s = subset.Subsetter(opt)
        s.populate(text=text)
        s.subset(font)
        path = os.path.join(out, name + ".woff2")
        subset.save_font(font, path, opt)
        sizes.append(f"{name} {os.path.getsize(path) // 1024}KB")
    print("[글꼴] " + ", ".join(sizes) + (f" · 글꼴에 없는 글자 {''.join(sorted(missing))[:30]}" if missing else ""))
