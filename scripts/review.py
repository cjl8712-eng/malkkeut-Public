#!/usr/bin/env python3
"""세는 규칙이 맞는지 사람이 확인하는 쪽을 만든다.

  python3 scripts/review.py                 # 답 30개를 뽑아 out/review.html 을 만든다. 열어서 하나씩 누른다
  python3 scripts/review.py --same 28       # 사람이 30개를 다 읽고 28개가 같았다면. '세는 법'에 그대로 적힌다

out/ 은 저장소에 올라가지 않는다. 사람이 읽지 않은 숫자를 넣지 않는다.
"""
from __future__ import annotations

import argparse
import html
import os
import random
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import normalize as N  # noqa: E402
import words as W  # noqa: E402

COUNT = 30
PAGE = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>말끝 규칙 확인</title>
<style>body{max-width:640px;margin:0 auto;padding:16px;font:16px/1.7 sans-serif;background:#F3EEDD;color:#191813;word-break:keep-all}section{padding:18px 0;border-top:1px solid}
h2{font-size:18px;margin:0}.a{max-height:300px;overflow:auto;white-space:pre-wrap;padding:12px;background:#FBF8EE;border:1px solid #CFC6AC}mark{background:#f6d5c9}
button{min-height:48px;width:48%%;font-size:16px;border:1px solid;background:none}button[aria-pressed=true]{background:#191813;color:#F3EEDD}#sum{position:sticky;bottom:0;padding:12px;background:#191813;color:#F3EEDD}</style>
<h1>답 %(n)d개, 규칙이 맞게 봤나요?</h1><p>답을 읽고 ‘%(ask)s’처럼 찾는 것이 정말 있는지 보세요. 규칙의 판단과 같으면 ‘같음’, 다르면 ‘다름’을 누르세요.</p>%(rows)s<p id="sum">0 / %(n)d</p>
<script>const r={};document.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;r[b.dataset.i]=b.dataset.v;b.parentNode.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));
const v=Object.values(r),s=v.filter(x=>x==='1').length;document.getElementById('sum').textContent=v.length<%(n)d?v.length+' / %(n)d':'다 읽었습니다. 같음 '+s+'개. 이 숫자를 알려 주세요: python3 scripts/review.py --same '+s});</script></html>"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--same", type=int, default=None)
    args = ap.parse_args()
    if args.same is not None:
        if not 0 <= args.same <= COUNT:
            print(f"0에서 {COUNT} 사이로 적어 주세요.", file=sys.stderr)
            return 1
        N.dump(os.path.join(N.ROOT, "data", "review.json"), {"total": COUNT, "same": args.same, "date": datetime.now(N.KST).strftime("%Y-%m-%d")})
        print("data/review.json 에 적었습니다. bash build.sh --offline 으로 다시 만드세요.")
        return 0

    snap = N.read_json(N.SNAPSHOT)
    if not snap or snap["meta"]["source"] != "live":
        print("실제 자료로 먼저 만들어 주세요.", file=sys.stderr)
        return 1
    raw = os.path.join(N.CACHE, snap["meta"]["week_start"])
    results = N.load_results(raw)
    pool = []
    for q in snap["questions"].values():
        for a in q["asks"]:
            for ans in N.load_answers(raw, q["slug"], results[q["slug"]]) if q["slug"] in results else []:
                pool.append((q, a["check"], ans))
    if len(pool) < COUNT:
        print("받아 둔 답(data/cache)이 모자랍니다. 자료를 받은 컴퓨터에서 돌려 주세요.", file=sys.stderr)
        return 1
    rng = random.Random(snap["meta"]["week_start"])     # 같은 주에는 늘 같은 30개가 뽑힌다
    yes = [x for x in pool if W.heard(x[1], x[2]["text"])[0]]
    no = [x for x in pool if not W.heard(x[1], x[2]["text"])[0]]
    half = min(COUNT // 2, len(yes))
    picked = rng.sample(yes, half) + rng.sample(no, COUNT - half)
    rng.shuffle(picked)
    rows = []
    for i, (q, cid, ans) in enumerate(picked):
        t = W.clean_answer(ans["text"])
        m = re.search(W.CHECKS[cid]["pattern"], t)
        shown = html.escape(t[:m.start()]) + "<mark>" + html.escape(m.group(0)) + "</mark>" + html.escape(t[m.end():]) if m else html.escape(t)
        rows.append(f'<section><h2>{i + 1}. {html.escape(q["text"])}</h2><p>{html.escape(ans["model"])} · {ans["week"]} 주</p><div class="a">{shown}</div>'
                    f'<p>찾는 것: <b>{html.escape(W.CHECKS[cid]["ask"])}</b> → 규칙은 <b>{"있다" if m else "없다"}</b>고 봤습니다.</p>'
                    f'<div><button data-i="{i}" data-v="1">같음</button> <button data-i="{i}" data-v="0">다름</button></div></section>')
    out = os.path.join(N.ROOT, "out", "review.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(PAGE % {"n": COUNT, "ask": "값", "rows": "".join(rows)})
    print("out/review.html 을 열어 30개를 읽어 주세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
