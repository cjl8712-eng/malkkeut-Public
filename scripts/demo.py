#!/usr/bin/env python3
"""올린 사이트를 실제로 눌러 보는 시연 영상(1080×1920, 약 45초)을 만든다.

  python3 scripts/demo.py                      # .env.local 의 SITE_URL 을 찍는다
  python3 scripts/demo.py --url http://...     # 다른 주소
  결과: out/demo.mp4

자막의 이름과 숫자는 화면에서 읽는다. 소리는 누르는 소리뿐이라, 목소리를 얹으려면 out/demo.mp4 에 더빙한다.
필요한 것: ffmpeg, pip install playwright && playwright install chromium
"""
from __future__ import annotations

import argparse
import io
import math
import os
import struct
import subprocess
import sys
import wave

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import normalize as N  # noqa: E402
import og  # noqa: E402
from fetch_genrank import load_env_file  # noqa: E402

FPS, W, H, TOP = 30, 1080, 1920, 330
VW, VH = 390, (H - TOP) * 390 // W


class Film:
    def __init__(self, page, path):
        self.p, self.n, self.taps, self.cap, self.last = page, 0, [], "", None
        self.wav = path + ".wav"
        self.ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                    "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", path + ".v.mp4"], stdin=subprocess.PIPE)

    def caption(self, text):
        """줄바꿈은 \\n 으로 직접 준다. 두 줄까지."""
        img = Image.new("RGB", (W, TOP), og.INK)
        d = ImageDraw.Draw(img)
        lines = text.split("\n")
        size = 62
        while max(og.serif(size).getlength(x) for x in lines) > W - 110:
            size -= 2
        y = (TOP - len(lines) * size * 1.42) / 2 + 26
        for ln in lines:
            d.text((55, y), ln, font=og.serif(size), fill=og.PAPER)
            y += size * 1.42
        self.cap, self.last = img, None

    def _shot(self):
        raw = self.p.screenshot(type="jpeg", quality=95)
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        if im.size != (W, H - TOP):
            im = im.resize((W, H - TOP), Image.LANCZOS)
        frame = Image.new("RGB", (W, H))
        frame.paste(self.cap, (0, 0))
        frame.paste(im, (0, TOP))
        self.last = frame.tobytes()

    def frame(self, moving=True):
        """moving 이면 화면을 한 장 새로 찍는다. 움직임은 프레임 시간만큼만 앞으로 돌린다."""
        if moving or self.last is None:
            self.p.evaluate("""dt=>{for(const a of document.getAnimations()){if(a.playState==='finished')continue;a.pause();a._t=(a._t||0)+dt;
              const e=a.effect.getComputedTiming().endTime;if(a._t>=e)a.finish();else a.currentTime=a._t;}}""", 1000 / FPS)
            self._shot()
        self.ff.stdin.write(self.last)
        self.n += 1

    def hold(self, sec, moving_first=0.0):
        k = int(moving_first * FPS)
        for i in range(int(sec * FPS)):
            self.frame(moving=i < k or self.last is None)

    def tap(self, sel, act=True):
        """손가락 자리를 동그라미로 보이고 누른다."""
        el = self.p.locator(sel).first
        b = el.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self.p.evaluate("""([x,y])=>{const d=document.createElement('div');d.id='tap';d.style.cssText=`position:fixed;z-index:99;left:${x-24}px;top:${y-24}px;width:48px;height:48px;border-radius:50%;background:rgba(184,52,31,.28);border:2px solid #B8341F;pointer-events:none`;document.body.appendChild(d)}""", [x, y])
        for i in range(9):
            s = 1.5 - .5 * min(1, i / 5)
            self.p.evaluate("s=>{document.getElementById('tap').style.transform=`scale(${s})`}", s)
            self.frame()
        self.taps.append(self.n / FPS)
        self.p.evaluate("document.getElementById('tap').remove()")
        if act:
            el.click()

    def type(self, sel, text, per=1.6):
        """글자를 나눠 넣는다. 붙여 넣기처럼 보이면 되는 긴 글은 per 를 크게 준다."""
        self.p.locator(sel).focus()
        i = 0.0
        while i < len(text):
            i += per
            self.p.evaluate("([s,t])=>{const e=document.querySelector(s);e.value=t;e.scrollTop=e.scrollHeight}", [sel, text[:int(i)]])
            self.frame()
        self.p.evaluate("s=>document.querySelector(s).dispatchEvent(new Event('input',{bubbles:true}))", sel)

    def scroll(self, sel, sec=.8, gap=14):
        start = self.p.evaluate("scrollY")
        end = self.p.evaluate("([s,g])=>Math.max(0,Math.min(document.documentElement.scrollHeight-innerHeight,document.querySelector(s).getBoundingClientRect().top+scrollY-g))", [sel, gap])
        self.glide(start, end, sec)

    def glide(self, start, end, sec):
        k = max(1, int(sec * FPS))
        for i in range(1, k + 1):
            t = i / k
            self.p.evaluate("y=>scrollTo({top:y,behavior:'instant'})", start + (end - start) * (1 - math.cos(math.pi * t)) / 2)
            self.frame()

    def close(self, path):
        self.ff.stdin.close()
        self.ff.wait()
        sr, total = 44100, int(self.n / FPS * 44100) + 1
        buf = [0.0] * total
        for t in self.taps:                              # 짧게 '톡'
            s = int(t * sr)
            for i in range(int(.05 * sr)):
                if s + i < total:
                    buf[s + i] += .32 * math.exp(-i / sr * 95) * math.sin(2 * math.pi * (620 - 2600 * i / sr) * i / sr)
        with wave.open(self.wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in buf))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path + ".v.mp4", "-i", self.wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", path], check=True)
        os.remove(self.wav)
        os.remove(path + ".v.mp4")


def main() -> int:
    load_env_file(os.path.join(N.ROOT, ".env.local"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("SITE_URL", ""))
    ap.add_argument("--allow-fixture", action="store_true", help="시험용 화면도 찍는다. 화면 위의 시험용 알림은 지우지 않는다")
    args = ap.parse_args()
    url = args.url.rstrip("/")
    if not url:
        print("찍을 주소가 없습니다. .env.local 에 SITE_URL 을 적거나 --url 을 주세요.", file=sys.stderr)
        return 1
    out = os.path.join(N.ROOT, "out", "demo.mp4")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        c = b.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=W / VW, permissions=["clipboard-read", "clipboard-write"], has_touch=True, locale="ko-KR")
        g = c.new_page()
        g.goto(url + "/")
        g.wait_for_load_state("networkidle")
        if g.locator(".notice").count() and "시험용" in g.inner_text(".notice") and not args.allow_fixture:
            print("시험용 자료로 만든 화면입니다. 실제 자료로 만든 사이트를 찍어 주세요.", file=sys.stderr)
            return 1
        board = g.evaluate("fetch('/data/board.json').then(r=>r.json())")
        slug, wid = board["home"]
        pair = next((x for x in board["pairs"] if slug in x[:2]), None)
        a_slug, a_w = (pair[1], pair[3]) if pair and pair[0] == slug else (pair[0], pair[2]) if pair else (slug, wid)
        qb = board["q"][slug]
        ask = next(x for x in qb["a"] if x["w"] == wid)
        chk = board["checks"][ask["c"]]
        la, lb = board["labels"][a_w], board["labels"][wid]
        g.goto(f"{url}/?q={a_slug}&w={a_w}")
        g.wait_for_load_state("networkidle")
        g.evaluate("document.fonts.ready")
        g.wait_for_timeout(1500)
        g.add_style_tag(content="html{scroll-behavior:auto!important}::-webkit-scrollbar{display:none}*{caret-color:transparent!important}")
        g.evaluate("document.getAnimations().forEach(a=>a.finish())")

        f = Film(g, out)
        thing = qb["th"]
        # 1) 첫 1초에 빈칸을 바꾼다
        f.caption(f"AI에게 {thing} 물을 때\n‘{la}’ 대신")
        f.hold(.5)
        f.tap('[data-open="word"]')
        g.wait_for_selector("[data-word]")
        f.hold(.35, .1)
        f.tap(f'[data-word="{wid}"]')
        f.caption(f"‘{lb}’라고 물으면" if not (ord(lb[-1]) - 0xAC00) % 28 else f"‘{lb}’이라고 물으면")
        f.hold(2.6, 1.1)
        if pair:
            f.caption("가장 많이 나온 이름이\n바뀝니다")
            f.hold(2.4)
        # 2) 흘려들은 말
        if ask["s"] == "missed":
            f.caption(f"그런데 {chk['yes']}은\n{ask['n']}개 중 {ask['h']}개뿐입니다" if ask["h"] else f"그런데 {chk['yes']}은\n하나도 없습니다")
        else:
            f.caption(f"{chk['yes']}은\n{ask['n']}개 중 {ask['h']}개입니다")
        f.scroll(".verdict", .6, 150)
        f.hold(2.6)
        f.caption("질문 끝에 한마디를 붙여\n고쳐 드립니다")
        f.hold(1.8)
        f.tap('[data-slot="fix"] [data-copy]')
        f.hold(1.7, .2)
        # 3) 받은 답 검사
        f.caption("AI가 준 답을 붙여 넣으면")
        f.scroll("#check", .9)
        f.hold(.5)
        sample = g.evaluate("s=>{const q=window.__MK__.q[s];const a=q&&q.a.find(x=>x.x);return a?a.x:''}", slug)
        if sample:
            f.tap("[data-paste-sample]")
        else:
            f.type("#paste", f"{qb['n']} 제품을 추천합니다. 오래 쓰는 분이 많고 파는 곳도 많습니다.", 2)
            g.wait_for_timeout(350)
        f.hold(.5, .1)
        f.caption("빠진 것을 짚고\n이어 물을 말을 줍니다")
        f.scroll("[data-paste-out]", .8, 40)
        f.hold(2.8)
        if g.locator("[data-paste-out] .names").count():
            f.caption("기록에는 많이 나왔는데\n이 답에 없는 이름도 봅니다")
            f.scroll("[data-paste-out] .names", .7, 60)
            f.hold(2.6)
        # 4) 내 질문
        f.caption("내 질문도 적으면")
        f.scroll("#mine-s", .9)
        f.type("#mine", "가성비 좋은 아기 침대 추천해 줘", .55)
        f.tap("[data-mine] button[class*=btn]")
        g.wait_for_selector("[data-mine-out] ins")
        f.caption("찾던 것이 답에 담기게\n고쳐 드립니다")
        f.hold(3, .1)
        # 5) 근거
        g.goto(f"{url}{qb['u']}")
        g.wait_for_load_state("networkidle")
        g.add_style_tag(content="html{scroll-behavior:auto!important}::-webkit-scrollbar{display:none}")
        f.caption("GenRank.com API로 읽은\nAI 답의 근거를 보여 줍니다")
        f.last = None
        f.hold(.7)
        f.scroll("#ev-t", .9, 30)
        f.hold(2.6)
        g.goto(url + "/words/")
        g.wait_for_load_state("networkidle")
        g.add_style_tag(content="::-webkit-scrollbar{display:none}")
        f.caption(f"붙이는 말 {len(board['words'])}개를 세어 두었습니다" if g.locator(".miss li").count() == len(board["words"]) else f"붙이는 말 {g.locator('.miss li').count()}개를 세어 두었습니다")
        f.last = None
        f.hold(.8)
        f.glide(0, min(520, g.evaluate("document.documentElement.scrollHeight-innerHeight")), 2.4)
        f.hold(.8)
        # 6) 끝
        g.goto(f"{url}/?q={slug}&w={wid}")
        g.wait_for_load_state("networkidle")
        g.wait_for_timeout(900)
        g.add_style_tag(content="::-webkit-scrollbar{display:none}")
        g.evaluate("document.getAnimations().forEach(a=>a.finish())")
        f.caption(f"말끝  {url.split('//')[1]}\n출처: GenRank.com {board['week']}주")
        f.last = None
        f.hold(3)
        f.close(out)
        b.close()
    print(f"[시연 영상] out/demo.mp4 · {f.n / FPS:.1f}초")
    return 0


if __name__ == "__main__":
    sys.exit(main())
