"""화면에 쓰는 문장을 자료에서 만든다. 이름과 숫자가 들어가는 문장은 전부 여기를 거친다."""
from __future__ import annotations

import html
from urllib.parse import quote

import words as W

STAMP = {"missed": "흘려들음", "heard": "들었음", "none": "답 없음"}

# 하위 경로에 올릴 때(예: GitHub Pages https://<id>.github.io/malkkeut) 링크 앞에 붙이는 경로.
# 주소의 맨 위에 올리면 빈 문자열이다. build.py 가 SITE_URL 의 경로에서 정해 준다.
BASE = ""


def set_base(base: str) -> str:
    global BASE
    b = (base or "").strip("/")
    BASE = f"/{b}" if b else ""
    return BASE


def link(path: str) -> str:
    return BASE + path


def strip_base(u: str) -> str:
    if BASE and (u == BASE or u.startswith(BASE + "/")):
        return u[len(BASE):] or "/"
    return u


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def q_url(slug): return link(f"/q/{quote(slug)}/")
def c_url(key): return link(f"/c/{quote(key)}/")
def w_url(wid): return link(f"/word/{quote(wid)}/")
def e_url(slug): return link(f"/e/{quote(slug)}/")
def p_url(a, b): return link(f"/pair/{quote(a)}--{quote(b)}/")
def h_url(): return link("/heatmap/")

def pct(h: int, n: int) -> int:
    """반올림한 퍼센트. 답이 없으면 0."""
    return int(round(100 * h / n)) if n else 0


def count_line(check: str, hits: int, total: int, bold: bool = False) -> str:
    """'값을 적은 답은 24개 가운데 5개입니다.'"""
    yes = W.CHECKS[check]["yes"]
    b = (lambda x: f"<b>{esc(x)}</b>") if bold else str
    if not total:
        return "읽을 답이 없습니다."
    if hits == 0:
        return f"{b(yes)}은 {total}개 가운데 {b('하나도 없습니다')}."
    if hits == total:
        return f"답 {total}개가 {b('모두')} {W.CHECKS[check]['ask']} 이야기를 담았습니다."
    return f"{b(yes)}은 {total}개 가운데 {b(str(hits) + '개')}입니다."


def mark(text: str, span) -> str:
    """질문에서 붙인 말에 빨간 밑줄."""
    if not span:
        return esc(text)
    a, z = span
    return f"{esc(text[:a])}<mark>{esc(text[a:z])}</mark>{esc(text[z:])}"


def ask_links(text: str) -> dict:
    t = quote(text, safe="")
    return {"chatgpt": f"https://chatgpt.com/?q={t}", "claude": f"https://claude.ai/new?q={t}"}


def full_question(q: dict, a: dict) -> str:
    return q["text"] if a["state"] == "heard" else f"{q['text']} {W.CHECKS[a['check']]['tail']}"


def verdict(q: dict, a: dict) -> dict:
    c = W.CHECKS[a["check"]]
    heard = a["state"] == "heard"
    full = full_question(q, a)
    return {
        "state": a["state"], "stamp": STAMP[a["state"]], "html": count_line(a["check"], a["hits"], a["total"], bold=True),
        "plain": count_line(a["check"], a["hits"], a["total"]), "yes": c["yes"], "ask": c["ask"], "looked": c["looked"], "total": a["total"], "hits": a["hits"],
        "tail": c["tail"], "full": full, "question_html": esc(q["text"]),
        "fix_title": "이 질문은 그대로 물어도 됩니다" if heard else "이렇게 고쳐 물어보세요",
        "copy_label": "질문 복사" if heard else "고친 질문 복사", **ask_links(full),
    }


def rest_line(q: dict) -> str:
    return ", ".join(f"{t['name']} {t['mentions']}개" for t in q["top"][1:3])


def share_text(q: dict, a: dict) -> str:
    label = W.BY_ID[a["word"]]["label"]
    return f"‘{label}’ 붙여서 AI에게 물었더니: {count_line(a['check'], a['hits'], a['total'])}"


def row(q: dict, a: dict) -> dict:
    return {"url": q_url(q["slug"]), "html": mark(q["text"], a["span"]), "state": a["state"], "stamp": STAMP[a["state"]],
            "count": f"{W.CHECKS[a['check']]['yes']} {a['total']}개 중 {a['hits']}개", "name": q["top"][0]["name"], "tail": "" if a["state"] == "heard" else W.CHECKS[a["check"]]["tail"], "genrank_url": q["genrank_url"]}


def word_line(w: dict) -> str:
    """말 하나를 한 줄로. 검사가 두 가지면 질문이 많은 쪽을 쓴다."""
    c = w["checks"][0]
    return f"{W.CHECKS[c['check']]['yes']} {c['total']:,}개 중 {c['hits']:,}개"
