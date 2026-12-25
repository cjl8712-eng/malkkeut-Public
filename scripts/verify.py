#!/usr/bin/env python3
"""만든 결과를 스스로 점검한다. 하나라도 틀리면 1로 끝난다.

  python3 scripts/verify.py               # dist/ 를 올리기 전에. 시험용 자료가 섞여 있으면 막는다
  python3 scripts/verify.py --preview     # preview/ 를 볼 때
"""
from __future__ import annotations

import argparse
import glob
import html
import json
import os
import re
import sys
from urllib.parse import quote, unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANNED = ["AI 기반", "한눈에", "인사이트", "스마트한", "undefined", "None", "NaN"]
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
KEY = re.compile(r"grk_[A-Za-z0-9_\-]{12,}")


def read(p):
    with open(p, encoding="utf-8", errors="ignore") as f:
        return f.read()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args(argv)
    dist = os.path.join(ROOT, "preview" if args.preview else "dist")
    snap = json.loads(read(os.path.join(dist, "snapshot.json") if args.preview else os.path.join(ROOT, "data", "snapshot.json")))
    meta, fails, warns = snap["meta"], [], []
    pages = sorted(glob.glob(os.path.join(dist, "**", "*.html"), recursive=True))
    if not pages:
        print("[점검] 만든 화면이 없습니다.")
        return 1

    if not args.preview:
        if meta["source"] != "live":
            fails.append("시험용 자료로 만든 화면입니다. 실제 자료로 다시 만들어야 합니다")
        if meta["notice"]:
            warns.append("지난 자료를 보여 주는 중입니다: " + meta["notice"])

    links, titles, site, base = set(), {}, None, ""
    for p in pages:
        rel = os.path.relpath(p, dist).replace(os.sep, "/")
        loc = "/" + (rel[:-10] if rel.endswith("index.html") else rel)
        s = read(p)
        title = html.unescape((re.search(r"<title>(.*?)</title>", s, re.S) or [None, ""])[1])
        desc = html.unescape((re.search(r'<meta name="description" content="([^"]*)"', s) or [None, ""])[1])
        canon = (re.search(r'<link rel="canonical" href="([^"]+)"', s) or [None, ""])[1]
        og = (re.search(r'<meta property="og:image" content="([^"]+)"', s) or [None, ""])[1]
        origin = (re.match(r"https?://[^/]+", canon or "") or [None, ""])[0]
        # 대표 주소에서 쪽 경로를 빼면 사이트 뿌리(하위 경로 포함, 예: https://id.github.io/malkkeut)다
        loc_q = quote(loc)
        if canon and canon.endswith(loc_q) and loc != "/":
            page_site = canon[:-len(loc_q)]
        elif canon.endswith("/") and loc == "/":
            page_site = canon[:-1]
        else:
            page_site = origin
        if site is None:
            site = page_site
            base = site[len(origin):] if origin and site.startswith(origin) else ""
        elif page_site != site:
            fails.append(f"{loc}: 대표 주소의 사이트 뿌리가 다름({page_site})")
        body = re.sub(r"<script.*?</script>", " ", s, flags=re.S)
        main_html = body[body.find("<main"):body.find("</main>")]
        text = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", main_html))).strip()
        ours = text                                   # 답에서 옮긴 구절은 우리가 쓴 글이 아니다
        for q in re.findall(r"<q>(.*?)</q>", main_html, re.S):
            ours = ours.replace(html.unescape(q), " ")

        def bad(msg):
            fails.append(f"{loc}: {msg}")
        if not title or title in titles:
            bad(f"제목이 없거나 {titles.get(title)} 와 같음")
        titles[title] = loc
        if len(desc) < 40:
            bad("설명이 짧음")
        if not canon.startswith(site + "/") or "noindex" in s.lower() or '<html lang="ko">' not in s:
            bad("대표 주소·검색 노출·언어 설정 문제")
        if not og.startswith(site + "/og/") or not os.path.exists(os.path.join(dist, unquote(og[len(site):]).lstrip("/"))):
            bad("공유 그림 없음")
        for w in BANNED:
            if w in ours:
                bad(f"쓰면 안 되는 말 '{w}'")
        if EMOJI.search(ours):
            bad("이모지가 있음")
        if "출처: <a" not in s or "품질이나 판매 순위가 아닙니다" not in s:
            bad("출처나 '순위 아님' 안내가 없음")
        if loc != "/404.html":
            if len(text) < 180:
                bad(f"자바스크립트 없이 보이는 글이 {len(text)}자뿐임")
            if "https://www.genrank.com/ko-kr" not in main_html or meta["week_label"] not in main_html:
                bad("원문 링크나 측정 주가 본문에 없음")
        if loc.startswith("/q/") and 'class="stamp"' not in s:
            bad("들었는지 판정이 첫 HTML 에 없음")
        links |= {html.unescape(h) for h in re.findall(r'href="(/[^"#?]*)', s)}
        for h in re.findall(r'(?:href|src)="(/[^"#?]*)', s):
            if base and not (h == base or h.startswith(base + "/")):
                bad(f"하위 경로({base})가 빠진 주소: {h}")

    home = read(os.path.join(dist, "index.html"))
    for need, what in ((r'class="said__n', "가장 많이 나온 이름"), (r'class="fix__q', "고친 질문"), (r"data-copy=", "복사 단추")):
        if not re.search(need, home):
            fails.append(f"첫 화면 HTML 에 {what}이 없음")
    for h in sorted(links):
        path = h[len(base):] if base and (h == base or h.startswith(base + "/")) else h
        path = path or "/"
        f = os.path.join(dist, unquote(path).lstrip("/"))
        if not os.path.exists(os.path.join(f, "index.html") if path.endswith("/") else f):
            fails.append(f"끊긴 링크: {h}")
    locs = re.findall(r"<loc>([^<]+)</loc>", read(os.path.join(dist, "sitemap.xml")))
    if len(locs) != len(pages) - 1:
        fails.append(f"사이트맵 {len(locs)}개, 쪽 {len(pages) - 1}개로 다름")
    if any(not u.startswith(site + "/") for u in locs):
        fails.append("사이트맵 주소가 대표 주소와 다름")
    if "Allow: /" not in read(os.path.join(dist, "robots.txt")):
        fails.append("robots.txt 가 검색을 막음")

    # 키가 새지 않았는지, 답 원문을 통째로 싣지 않았는지
    leaks = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ("cache", ".git", "__pycache__", "node_modules", "fonts-src")]
        leaks += [os.path.relpath(os.path.join(base, f), ROOT) for f in files
                  if not f.startswith(".env.local") and not f.endswith((".png", ".woff2", ".mp4", ".pyc")) and KEY.search(read(os.path.join(base, f)))]
    if leaks:
        fails.append("API 키로 보이는 글자가 있음: " + ", ".join(leaks[:5]))
    longest = max((len(a["sample"]["text"]) for q in snap["questions"].values() for a in q["asks"] if a["sample"]), default=0)
    if longest > 430:
        fails.append(f"답 원문을 너무 길게 실음({longest}자)")

    # 숫자가 말이 되는지
    for q in snap["questions"].values():
        for a in q["asks"]:
            if not 0 <= a["hits"] <= a["total"] or sum(w["total"] for w in a["weeks"]) != a["total"]:
                fails.append(f"{q['slug']}: 센 수가 맞지 않음")
        if q["top"][0]["mentions"] > q["trials"]:
            fails.append(f"{q['slug']}: 나온 횟수가 답 수보다 많음")

    st = snap["stats"]
    print(f"[점검] {meta['week_label']}주 · 쪽 {len(pages)}개 · 질문 {st['questions']}개 · 답 {st['answers']}개 · 짝 {st['pairs']}개 · {site}")
    for w in warns:
        print("  주의:", w)
    if fails:
        print(f"[점검] 틀린 것 {len(fails)}개")
        for f in fails[:30]:
            print("  -", f)
        return 1
    print("[점검] 모두 맞음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
