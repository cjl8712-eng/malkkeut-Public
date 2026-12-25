#!/usr/bin/env python3
"""제출 화면에 붙여 넣을 글을 실제 자료에서 만든다 → out/SUBMISSION.md (저장소에는 올리지 않는다)

  python3 scripts/submission.py

시험용 자료로는 만들지 않는다. 숫자를 손으로 고치지 말고, 자료가 바뀌면 다시 돌린다.
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import normalize as N  # noqa: E402
import views as V  # noqa: E402
import words as W  # noqa: E402
from fetch_genrank import load_env_file  # noqa: E402


def main(snap=None, out=None) -> int:
    load_env_file(os.path.join(N.ROOT, ".env.local"))
    snap = snap or N.read_json(N.SNAPSHOT)
    site, repo = os.environ.get("SITE_URL", "").rstrip("/"), os.environ.get("REPO_URL", "").rstrip("/")
    if not snap or snap["meta"]["source"] != "live":
        print("실제 자료로 만든 data/snapshot.json 이 없습니다.", file=sys.stderr)
        return 1
    if not site or not repo:
        print(".env.local 에 SITE_URL 과 REPO_URL 을 적어 주세요.", file=sys.stderr)
        return 1
    m, st, Q = snap["meta"], snap["stats"], snap["questions"]
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=N.ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        head = ""
    solid = sorted((w for w in snap["words"] if w["checks"][0]["total"] >= 24), key=lambda w: w["checks"][0]["hits"] / w["checks"][0]["total"]) or snap["words"]
    price = next((w for w in snap["words"] if w["id"] == "gaseongbi"), solid[0])
    lines = [price] + [w for w in solid if w is not price][:3]

    def fact(w):
        c = w["checks"][0]
        return f"‘{w['label']}’ 질문: {V.count_line(c['check'], c['hits'], c['total'])}"
    home = N.read_json(os.path.join(N.ROOT, "data", "home.json"), {})
    pairs = sorted(snap["pairs"], key=lambda p: (not {p["a"], p["b"]} == {home.get("from"), home.get("to")}, -(Q[p["a"]]["score"] + Q[p["b"]]["score"])))
    pair_line, pair_url = "", ""
    if pairs:
        p = pairs[0]
        la, lb = W.BY_ID[p["word_a"]]["label"], W.BY_ID[p["word_b"]]["label"]
        a, b = Q[p["a"]]["top"][0], Q[p["b"]]["top"][0]
        pair_line = (f"{p['thing']}: ‘{la}’ 질문에서는 {a['name']}(답 {Q[p['a']]['trials']}개 중 {a['mentions']}개), "
                     f"‘{lb}’ 질문에서는 {b['name']}({Q[p['b']]['trials']}개 중 {b['mentions']}개)의 이름이 가장 많이 나왔습니다.")
        pair_url = site + V.strip_base(V.p_url(p["a"], p["b"]))
    c0 = price["checks"][0]
    one = f"‘가성비’로 물은 답 {c0['total']:,}개 가운데 값을 적은 답은 {c0['hits']:,}개였습니다."
    tail = W.CHECKS["price_buy"]["tail"]
    note = f"출처: GenRank.com · 측정 주 {m['week_label']}({m['week_start']} 측정) · AI 답변에 이름이 나온 횟수이며 품질·판매 순위가 아닙니다."
    text = f"""# 말끝 제출 글

{m['week_label']}주 자료로 만들었습니다. 숫자는 모두 `data/snapshot.json` 에서 나왔습니다. 새 자료를 받으면 `python3 scripts/submission.py` 를 다시 돌리세요.

## 제출 칸

**작품 이름**

말끝: AI가 흘려듣는 말을 찾아 질문을 고쳐 드립니다

**배포 주소**

{site}/

**GitHub 커밋 주소**

{f"{repo}/commit/{head}" if head else f"{repo}/commit/(마지막으로 올린 커밋)"}

올린 뒤 커밋이 하나라도 더 생기면 이 주소도 새 커밋으로 바꿉니다.

**시연 영상 주소**

(YouTube 에 공개로 올린 주소)

**작품 설명**

물건을 사기 전날 밤 AI에게 추천을 받는 사람이 씁니다. ‘가성비 좋은’이라고 물었는데 값이 하나도 없는 답을 받을 때가 있습니다. 말끝은 GenRank.com이 AI 서비스 {len(m['panel'])}곳에 물어 기록한 답 {st['answers']:,}개를 읽고, 질문에 붙인 말이 답에 담겼는지 셉니다. 빠진 것이 있으면 질문 끝에 붙일 한마디를 알려 줍니다.

이번 주에 찾은 것

{chr(10).join('- ' + fact(w) for w in lines)}
{('- ' + pair_line) if pair_line else ''}

할 수 있는 일

- 첫 화면의 빈칸 두 개(붙일 말, 물건)를 바꾸면 가장 많이 나온 이름, 들었는지 여부, 고친 질문이 바뀝니다.
- 고친 질문을 복사하거나 ChatGPT에 바로 묻습니다. 빠진 값은 다나와에서, 인증과 리콜은 제품안전정보센터에서, 가게는 네이버 지도에서 이어서 찾습니다.
- 내 질문을 직접 적어도 고쳐 줍니다.
- AI가 준 답을 붙여 넣으면 빠진 것을 짚어 이어 물을 말을 주고, GenRank.com 기록에서 많이 나온 이름 가운데 그 답에 없는 이름을 알려 줍니다. 답은 기기 밖으로 나가지 않습니다.
- 질문을 담아 두면 다음 측정 뒤 이름이나 답이 바뀌었을 때 알려 줍니다.

쓴 API: `/runs` `/models` `/categories` `/categories/{{key}}/questions` `/questions/results` `/questions/{{slug}}/results`. 매주 월요일 새 측정이 끝났는지 보고 다시 받습니다.

{note}

**쓴 도구**

코드와 문구 대부분을 AI 도구 Claude와 Pickle로 썼습니다. 만든 사람은 주제를 고르고, 결과를 보며 고칠 곳을 정했습니다. 만들 때 Python, Jinja2, Pillow, fontTools, brotli를 썼고 화면에는 외부 스크립트가 없습니다. 글꼴은 나눔명조와 Noto Sans KR(SIL OFL 1.1)입니다. 협찬과 광고는 없습니다.

## 시연 영상 올릴 때

제목: ‘가성비’로 물었는데 AI가 값을 안 알려 줄 때

설명:

{one} GenRank.com API로 AI 답을 읽고, 빠진 것을 덧붙여 질문을 고쳐 주는 말끝을 써 보는 영상입니다.
써 보기: {site}/
코드: {repo}
{note}
#젠랭크 #GenRank

## 소개 글 세 편

올리는 곳의 규칙을 먼저 보고, 홍보 글을 막는 곳에는 올리지 않습니다. 직접 만든 사람이라고 밝힙니다.

**블로그**

제목: AI에게 ‘가성비’로 물었더니 값이 없었습니다

AI에게 가성비 좋은 것을 물으면 이름은 여럿 나오는데 정작 얼마인지는 없을 때가 있습니다. 얼마나 그런지 세어 봤습니다.

GenRank.com은 매주 AI 서비스 {len(m['panel'])}곳에 같은 질문을 하고 답을 공개합니다. 그 API로 답 {st['answers']:,}개를 읽었습니다. {one}

그래서 질문 끝에 한마디를 붙여 주는 말끝을 만들었습니다. 예를 들면 이렇습니다. “{tail}” 받은 답을 붙여 넣으면 무엇이 빠졌는지도 봅니다. 무료이고 가입은 없습니다.

{site}/

{note}

**스레드, X**

AI한테 ‘가성비’로 물은 답 {c0['total']:,}개를 읽어 봤습니다. 값을 적은 답은 {c0['hits']:,}개.
질문 끝에 이 한마디만 붙여 보세요. “{tail}”
GenRank.com API로 만든 말끝에서 다른 말도 고쳐 줍니다.
{pair_url or site + '/'}
출처: GenRank.com ({m['week_label']}주) #젠랭크 #GenRank

**커뮤니티**

제목: AI에게 추천받을 때 끝에 붙이면 좋은 한마디 (직접 만들었습니다)

‘가성비’, ‘믿을 만한’, ‘부모님’ 같은 말을 붙여 물어도 AI가 그 말을 답에 안 담을 때가 있습니다. GenRank.com API로 답을 읽어서 말마다 얼마나 빠지는지 세어 봤습니다.
{chr(10).join('- ' + fact(w) for w in lines[:3])}
빠진 것을 채우는 한마디를 말마다 정리해 두었고, 받은 답을 붙여 넣으면 검사도 해 줍니다. 광고나 가입은 없습니다.
{site}/words/
{note}
"""
    out = out or os.path.join(N.ROOT, "out", "SUBMISSION.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    if c0["hits"] / c0["total"] > 0.6:
        print(f"[제출 글] 주의: ‘가성비’ 답의 {c0['hits'] / c0['total']:.0%}가 이미 값을 적었습니다. 머리글로 약합니다. 가장 많이 빠진 말은 ‘{solid[0]['label']}’입니다. 제목과 소개 글을 그 말로 바꾸세요.")
    print(f"[제출 글] {os.path.relpath(out, N.ROOT)} 를 만들었습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
