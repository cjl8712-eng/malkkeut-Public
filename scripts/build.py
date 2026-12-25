#!/usr/bin/env python3
"""data/snapshot.json → dist/ 정적 사이트. 첫 HTML 에 내용이 모두 들어 있다.

  python3 scripts/build.py
  python3 scripts/build.py --snapshot F --out DIR --quick    # 시험용
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import time
from urllib.parse import unquote, urlsplit

from jinja2 import Environment, FileSystemLoader, select_autoescape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import normalize as N  # noqa: E402
import views as V  # noqa: E402
import words as W  # noqa: E402

THINGS_PER_WORD = 24


def safe_name(s: str) -> str:
    return re.sub(r"[^\w가-힣.-]", "_", s)[:40] + "-" + hashlib.sha1(s.encode()).hexdigest()[:6]


def script_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


class Site:
    def __init__(self, snap: dict, out: str, site_url: str, repo_url: str = "", quick: bool = False, base: str = ""):
        self.s, self.meta, self.out, self.quick = snap, snap["meta"], out, quick
        self.url, self.repo = site_url.rstrip("/"), repo_url
        self.base = V.set_base(base)
        self.Q, self.pages, self.og_jobs = snap["questions"], [], []
        self.pair_of = {}
        for p in snap["pairs"]:
            self.pair_of[(p["a"], p["b"])] = self.pair_of[(p["b"], p["a"])] = p
        env = Environment(loader=FileSystemLoader(os.path.join(ROOT, "templates")), autoescape=select_autoescape(["html"]),
                          trim_blocks=True, lstrip_blocks=True)
        env.globals.update(meta=self.meta, stats=snap["stats"], repo_url=repo_url, base=self.base,
                           day=f"{int(self.meta['week_start'][5:7])}월 {int(self.meta['week_start'][8:])}일")
        self.env = env

    def rel(self, u: str) -> str:
        """V.*_url 은 base 가 붙어 있다. 파일 경로와 대표 주소에는 base 를 뺀 경로를 쓴다."""
        return V.strip_base(u) if self.base else u

    def full(self, u: str) -> str:
        return self.url + self.rel(u)

    # ---- 공통 ----
    def ask(self, q, wid=None):
        if wid:
            return next((a for a in q["asks"] if a["word"] == wid), q["asks"][0])
        return q["asks"][0]

    def name_url(self, slug):
        return V.e_url(slug) if slug in self.s["names"] else f"https://www.genrank.com/ko-kr/e/{slug}"

    def write(self, rel, text):
        path = os.path.join(self.out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def page(self, tpl, loc, og, title, desc, og_text, priority="0.6", **ctx):
        """og_text: (윗줄, 큰 글, 아랫줄). None 이면 이미 만든 그림 og 를 같이 쓴다."""
        loc = self.rel(loc)
        rel = loc.strip("/")
        rel = unquote(rel) + "/index.html" if rel else "index.html"
        ctx.setdefault("jsonld", script_json({"@context": "https://schema.org", "@type": "WebPage", "name": title, "description": desc,
                                              "url": self.url + loc, "inLanguage": "ko", "isPartOf": {"@type": "WebSite", "name": "말끝", "url": self.url + "/"}}))
        self.write(rel, self.env.get_template(tpl).render(title=title, description=desc, canonical=self.url + loc,
                                                         og_image=f"{self.url}/og/{og}.png", **ctx))
        self.pages.append((self.url + loc, priority))
        if og_text:
            self.og_jobs.append((og, og_text))

    def boot(self, slugs, fixed="") -> str:
        """화면이 뜨자마자 필요한 만큼만 HTML 에 넣는다. 나머지는 /data/board.json 에서 읽는다."""
        checks = {a["check"] for s in slugs for a in self.Q[s]["asks"]}
        return script_json({"week": self.meta["week_label"], "next": self.meta["next_week"], "fixed": fixed,
                            "q": {s: self.board_q(self.Q[s]) for s in slugs}, "checks": {c: self.board_check(c) for c in checks}})

    @staticmethod
    def board_check(cid):
        c = W.CHECKS[cid]
        return {"yes": c["yes"], "ask": c["ask"], "re": c["pattern"], "tail": c["tail"], "again": c["again"]}

    def board_q(self, q, sample=True):
        """sample: 기록된 답 앞부분. 그 질문을 바로 보여 주는 쪽에만 넣고, 모아 둔 board.json 에는 넣지 않는다."""
        return {"t": q["text"], "th": q["thing"], "k": q["kind"], "n": q["top"][0]["name"], "nu": self.name_url(q["top"][0]["slug"]),
                "m": q["top"][0]["mentions"], "tt": q["trials"], "o": [[t["name"], t["mentions"]] for t in q["top"][1:]], "u": V.q_url(q["slug"]), "g": q["genrank_url"],
                "a": [{"w": a["word"], "c": a["check"], "h": a["hits"], "n": a["total"], "s": a["state"],
                       "f": W.lookup(a["check"], q["kind"], q["top"][0]["name"], q["thing"]),
                       **({"x": a["sample"]["text"], "xm": a["sample"]["model"]} if sample and a["sample"] else {})} for a in q["asks"]]}

    # ---- 첫 화면에서 고를 수 있는 것 ----
    def board_words(self):
        out = []
        for w in self.s["words"]:
            things, seen = [], set()
            for slug in w["questions"]:
                q = self.Q[slug]
                ph = W.phrase(w["id"], q["kind"])
                if not q["thing"] or not ph or q["thing"] in seen:
                    continue
                seen.add(q["thing"])
                things.append([q["thing"], slug])
            if len(things) >= 2:
                out.append({"id": w["id"], "label": w["label"], "things": things[:THINGS_PER_WORD], "more": max(0, len(things) - THINGS_PER_WORD)})
        order = {w["id"]: i for i, w in enumerate(W.WORDS)}
        out.sort(key=lambda w: order[w["id"]])
        return out

    def pick_home(self, words):
        """첫 화면에 먼저 보일 질문. 정해 둔 것이 없으면 이름이 바뀐 짝 가운데 답이 가장 많이 빠진 것."""
        cfg = N.read_json(os.path.join(ROOT, "data", "home.json"), {}) or {}
        usable = {(t[1], w["id"]) for w in words for t in w["things"]}
        a, b = cfg.get("from"), cfg.get("to")
        if (a, b) in self.pair_of:
            p = self.pair_of[(a, b)]
            wid = p["word_b"] if p["b"] == b else p["word_a"]
            if (b, wid) in usable:
                return b, wid, a
        best = None
        for p in self.s["pairs"]:
            for me, other, wid in ((p["b"], p["a"], p["word_b"]), (p["a"], p["b"], p["word_a"])):
                k = self.ask(self.Q[me], wid)
                if (me, wid) in usable and k["state"] == "missed":
                    key = (1 - k["hits"] / k["total"], self.Q[me]["score"])
                    if best is None or key > best[0]:
                        best = (key, me, wid, other)
        if best:
            return best[1], best[2], best[3]
        w = words[0]
        return w["things"][0][1], w["id"], None

    # ---- AI별 누락률 ----
    @staticmethod
    def short_model(name: str) -> str:
        return (name.replace("Naver AI Briefing", "네이버 브리핑").replace("Naver AI Tab", "네이버 AI탭")
                .replace("Google AI Overviews", "구글 AI 개요").replace("Claude Haiku 5.5", "Claude Haiku")
                .replace("Gemini 3.5 Flash-Lite", "Gemini Flash"))

    def heat_rows(self):
        """말마다 질문이 많은 검사(checks[0])를 기준으로 AI별 들은 비율을 모은다."""
        panel = self.meta["panel"]
        rows = []
        for w in self.s["words"]:
            c = w["checks"][0]
            mm = c.get("models") or {}
            cells, th, tn, valid = [], 0, 0, []
            for name in panel:
                h, n = mm.get(name, [0, 0])
                if not n:
                    cells.append(None)
                    continue
                th += h
                tn += n
                rate = h / n
                om = 1 - rate
                if rate >= N.HEARD_LINE:
                    bg = f"rgba(30,74,62,{0.08 + 0.34 * ((rate - N.HEARD_LINE) / (1 - N.HEARD_LINE)):.2f})"
                else:
                    bg = f"rgba(184,52,31,{0.10 + 0.55 * om:.2f})"
                p = int(round(100 * rate))
                cell = {"h": h, "n": n, "heard": p, "missed": 100 - p, "bg": bg, "rate": rate,
                        "label": f"‘{w['label']}’ · {name}: 답 {n}개 가운데 {h}개({p}%)"}
                cells.append(cell)
                valid.append((name, rate, cell))
            if not tn:
                continue
            rate = th / tn
            best = max(valid, key=lambda x: x[1])
            worst = min(valid, key=lambda x: x[1])
            rows.append({"id": w["id"], "label": w["label"], "gloss": w["gloss"], "url": V.w_url(w["id"]),
                         "genrank_url": self.Q[w["questions"][0]]["genrank_url"], "cells": cells, "hits": th, "total": tn,
                         "pct": int(round(100 * rate)), "missed": 100 - int(round(100 * rate)), "rate": rate,
                         "best": {"name": best[0], "short": self.short_model(best[0]), "pct": best[2]["heard"]},
                         "worst": {"name": worst[0], "short": self.short_model(worst[0]), "pct": worst[2]["heard"]},
                         "gap": best[2]["heard"] - worst[2]["heard"], "min_n": min(x[2]["n"] for x in valid),
                         "questions": c.get("questions", 0), "question": self.Q[w["questions"][0]]["text"]})
        rows.sort(key=lambda r: (r["rate"], -r["total"], r["label"]))
        return rows

    def heat_cols(self, rows):
        cols = []
        for i, name in enumerate(self.meta["panel"]):
            h = n = 0
            for r in rows:
                c = r["cells"][i]
                if c:
                    h += c["h"]
                    n += c["n"]
            cols.append({"name": name, "short": self.short_model(name), "hits": h, "total": n,
                         "pct": V.pct(h, n), "missed": 100 - V.pct(h, n), "rate": h / n if n else 0})
        return cols

    def heat_parts(self):
        rows = self.heat_rows()
        cols = self.heat_cols(rows)
        by_rate = sorted(cols, key=lambda c: (c["rate"], c["name"]))
        # 비교 카드는 답이 넉넉한 말만 쓴다. 시험용 자료처럼 모든 말의 답이 적으면 있는 것만 쓴다
        need = 40 if max((r["min_n"] for r in rows), default=0) >= 100 else 4
        gaps = sorted((r for r in rows if r["min_n"] >= need), key=lambda r: (-r["gap"], r["total"] * -1, r["label"]))[:3]
        for g in gaps:
            g["josa"] = W.josa(g["label"], "은/는")[len(g["label"]):]
            g["bars"] = [{"short": cols[i]["short"], "name": cols[i]["name"], "pct": c["heard"], "bg": c["bg"], "heard": c["heard"] >= 75}
                         for i, c in enumerate(g["cells"]) if c]
        return rows, cols, by_rate, gaps

    # ---- 쪽 ----
    def pair_view(self, p):
        a, b = self.Q[p["a"]], self.Q[p["b"]]
        return {"url": V.p_url(p["a"], p["b"]), "thing": p["thing"], "label_a": W.BY_ID[p["word_a"]]["label"], "label_b": W.BY_ID[p["word_b"]]["label"],
                "name_a": a["top"][0]["name"], "name_b": b["top"][0]["name"], "a": p["a"], "b": p["b"]}

    def changes(self):
        """저장해 둔 바로 앞 측정과 견줘 이름이 바뀐 질문. 앞 자료가 없으면 빈 목록."""
        files = [p for p in sorted(glob.glob(os.path.join(N.HISTORY, "????-??-??.json"))) if os.path.basename(p)[:10] < self.meta["week_start"]]
        if not files or self.meta["source"] != "live":
            return None
        old = N.read_json(files[-1], {}) or {}
        both = [s for s in self.Q if s in old.get("questions", {})]
        moved = sorted((s for s in both if old["questions"][s]["n"] != self.Q[s]["top"][0]["name"]), key=lambda s: (-self.Q[s]["score"], s))
        rows = [{"url": V.q_url(s), "html": V.mark(self.Q[s]["text"], self.Q[s]["asks"][0]["span"]), "was": old["questions"][s]["n"], "now": self.Q[s]["top"][0]["name"]} for s in moved]
        return {"week": old.get("week_label", ""), "both": len(both), "n": len(rows), "rows": rows[:6]}

    def home(self):
        words = self.board_words()
        slug, wid, was = self.pick_home(words)
        q = self.Q[slug]
        a = self.ask(q, wid)
        p = self.pair_of.get((slug, was)) if was else None
        was_label = W.BY_ID[p["word_a"] if p["a"] == was else p["word_b"]]["label"] if p else ""
        share = self.full(V.p_url(p["a"], p["b"]) if p else V.q_url(slug))
        b = {"slug": slug, "phrase": W.phrase(wid, q["kind"]), "thing": q["thing"], "name": q["top"][0]["name"], "name_url": self.name_url(q["top"][0]["slug"]),
             "was": self.Q[was]["top"][0]["name"] if was else "", "was_label": was_label, "was_ro": W.josa(was_label, "으로/로")[len(was_label):],
             "pair_url": V.p_url(p["a"], p["b"]) if p else "", "trials": q["trials"], "mentions": q["top"][0]["mentions"], "rest": V.rest_line(q),
             "url": V.q_url(slug), "genrank_url": q["genrank_url"], "lookup": W.lookup(a["check"], q["kind"], q["top"][0]["name"], q["thing"]), "v": V.verdict(q, a), "sample": a["sample"], "share_url": share, "share_text": V.share_text(q, a)}

        solid = [w for w in self.s["words"] if w["checks"][0]["total"] >= min(24, max(x["checks"][0]["total"] for x in self.s["words"]))]
        solid.sort(key=lambda w: w["checks"][0]["hits"] / w["checks"][0]["total"])
        # 누구나 바로 알아듣는 '가성비 → 값'이 절반도 안 담겼으면 그 말로, 아니면 가장 많이 흘려들은 말로 머리글을 쓴다.
        price = next((w for w in solid if w["id"] == "gaseongbi" and w["checks"][0]["hits"] < w["checks"][0]["total"] / 2), None)
        top = price or solid[0]
        c = top["checks"][0]
        rate = c["hits"] / c["total"]
        if rate < N.HEARD_LINE:
            title = f"‘{top['label']}’{W.josa(top['label'], '이라고/라고')[len(top['label']):]} 물었는데 {W.CHECKS[c['check']]['yes']}은 {c['total']:,}개 가운데 {c['hits']:,}개였습니다"
        else:
            title = "붙인 말이 답에 얼마나 담겼는지 세었습니다"
        finding = {"title": title, "lead": "질문에 붙인 말이 바라는 것을 정해 두고, 답을 하나씩 읽어 들어 있는지 셌습니다. 많이 빠진 말부터입니다."}
        order = sorted(self.s["categories"].values(), key=lambda c: (-len(c["questions"]), c["name"]))
        pairs, things = [], set()
        for p in sorted(self.s["pairs"], key=lambda p: (not (p["a"] in (slug, was) and p["b"] in (slug, was)), -(self.Q[p["a"]]["score"] + self.Q[p["b"]]["score"]))):
            if p["thing"] not in things:
                things.add(p["thing"])
                pairs.append(p)
        first = [slug] + ([was] if was else [])
        self.board = {"words": words, "pairs": [[p["a"], p["b"], p["word_a"], p["word_b"]] for p in self.s["pairs"]], "home": [slug, wid],
                      "phrases": {w["id"]: w["phrase"] for w in W.WORDS}, "labels": {w["id"]: w["label"] for w in W.WORDS},
                      "match": {w["id"]: w["match"] for w in W.WORDS}, "wc": {w["id"]: w["check"] for w in W.WORDS},
                      "ws": {f"{w['id']}:{c['check']}": [c["hits"], c["total"]] for w in self.s["words"] for c in w["checks"]},
                      "wq": {f"{w['id']}:{c['check']}": [c["hits"], c["total"], c["questions"]] for w in self.s["words"] for c in w["checks"]},
                      "panel": self.meta["panel"], "week_start": self.meta["week_start"], "heat": V.h_url(),
                      "stats": {k: self.s["stats"][k] for k in ("questions", "words", "names")}}
        desc = (f"‘가성비’, ‘믿을 만한’ 같은 말을 붙여 물어도 AI가 그 말을 답에 담지 않을 때가 있습니다. GenRank.com이 {self.meta['week_label']}주에 기록한 답 "
                f"{self.s['stats']['answers']:,}개를 읽고 AI 6곳이 빠뜨린 것을 찾아, 붙일 한마디를 알려 드립니다. 출처: GenRank.com")
        boot = json.loads(self.boot(first))
        boot["home"] = [slug, wid]
        tiles = [{"label": w["label"], "url": V.w_url(w["id"]), "pct": V.pct(w["checks"][0]["hits"], w["checks"][0]["total"]),
                  "hits": w["checks"][0]["hits"], "total": w["checks"][0]["total"],
                  "yes": W.CHECKS[w["checks"][0]["check"]]["yes"], "gloss": w["gloss"]} for w in solid[:3]]
        rows, cols, by_rate, gaps = self.heat_parts()
        heat = {"url": V.h_url(), "n": len(rows), "panel": len(cols), "best": by_rate[-1], "hardest": by_rate[0], "gap": gaps[0] if gaps else None,
                "hardest_word": rows[0] if rows else None,
                "all_miss": [r["label"] for r in rows if all(c["heard"] < 50 for c in r["cells"] if c)]}
        self.page("index.html", "/", "home", "말끝 | AI가 흘려듣는 말을 찾아 질문을 고쳐 드립니다", desc,
                  (f"{self.meta['week_label']}주 · 답 {self.s['stats']['answers']:,}개를 읽었습니다", title, "AI가 흘려듣는 말을 찾아 질문을 고쳐 드립니다."),
                  priority="1.0", og_type="website", b=b, finding=finding, tiles=tiles, heat=heat,
                  top_words=[{"label": w["label"], "url": V.w_url(w["id"]), "line": V.word_line(w)} for w in solid[:6]],
                  pairs=[self.pair_view(p) for p in pairs[:6]], changes=self.changes(),
                  cats=[{"name": c["name"], "url": V.c_url(c["key"]), "n": len(c["questions"])} for c in order], boot=script_json(boot))
        self.finding = title

    def question(self, q):
        a = q["asks"][0]
        c = self.s["categories"][q["cat"]]
        v = V.verdict(q, a)
        near = [s for s in c["questions"] if s != q["slug"]][:5]
        sib_title = f"{c['name']}의 다른 질문"
        if not near:
            near = [s for s in next(w for w in self.s["words"] if w["id"] == a["word"])["questions"] if s != q["slug"]][:5]
            sib_title = f"‘{W.BY_ID[a['word']]['label']}’{W.josa(W.BY_ID[a['word']]['label'], '이/가')[-1]} 들어간 다른 질문"
        name = q["top"][0]
        self.page("question.html", V.q_url(q["slug"]), "q-" + safe_name(q["slug"]), f"{q['text']} | 말끝",
                  f"GenRank.com이 {self.meta['week_label']}주까지 AI에게 “{q['text']}”라고 물은 답 {v['total']}개를 읽었습니다. {v['plain']} 가장 많이 나온 이름은 {name['name']}({q['trials']}개 중 {name['mentions']}개). 출처: GenRank.com",
                  (c["name"], f"“{q['text']}”", v["plain"]), priority="0.7", cat={"name": c["name"], "url": V.c_url(c["key"]), "genrank_url": c["genrank_url"]},
                  q={"slug": q["slug"], "html": V.mark(q["text"], a["span"]), "name": name["name"], "name_url": self.name_url(name["slug"]), "trials": q["trials"],
                     "mentions": name["mentions"], "rest": V.rest_line(q), "v": v, "abs": self.full(V.q_url(q["slug"])), "share_text": V.share_text(q, a),
                     "lookup": W.lookup(a["check"], q["kind"], name["name"], q["thing"]), "quotes": a["quotes"], "weeks": a["weeks"], "sample": a["sample"], "genrank_url": q["genrank_url"],
                     "others": [{"label": W.BY_ID[o["word"]]["label"], "line": V.count_line(o["check"], o["hits"], o["total"])} for o in q["asks"][1:]]},
                  siblings=[V.row(self.Q[s], self.Q[s]["asks"][0]) for s in near], sib_title=sib_title, boot=self.boot([q["slug"]], fixed=q["slug"]))

    def category(self, c):
        qs = [self.Q[s] for s in c["questions"]]
        missed = sum(1 for q in qs if q["asks"][0]["state"] == "missed")
        rows = sorted((V.row(q, q["asks"][0]) for q in qs), key=lambda r: r["state"] != "missed")
        pairs = [p for p in self.s["pairs"] if self.Q[p["a"]]["cat"] == c["key"] or self.Q[p["b"]]["cat"] == c["key"]]
        lead = f"붙인 말이 있는 질문 {len(qs)}개 가운데 {missed}개에서 AI가 그 말을 흘려들었습니다." if missed else f"붙인 말이 있는 질문 {len(qs)}개에서 AI가 그 말을 대체로 담아 답했습니다."
        self.page("category.html", V.c_url(c["key"]), "c-" + safe_name(c["key"]), f"{c['name']} 물어볼 때 붙일 말 | 말끝",
                  f"{c['name']}: {lead} 질문마다 빠진 것과 덧붙일 한마디를 적었습니다. GenRank.com {self.meta['week_label']}주 자료. 출처: GenRank.com",
                  (c["field"], c["name"], lead), priority="0.8", cat=c, lead=lead, rows=rows, pairs=[self.pair_view(p) for p in pairs[:6]])

    def word(self, w):
        base = W.BY_ID[w["id"]]
        c0 = w["checks"][0]
        lead = V.count_line(c0["check"], c0["hits"], c0["total"])
        when = {"buy": "물건을 살 때", "go": "가게나 서비스를 찾을 때", "use": "가입하거나 구독할 때"}
        used = lambda cid: next(k for k in ("buy", "go", "use") if base["check"][k] == cid)  # noqa: E731
        checks = [{"when": when[used(c["check"])] if len(w["checks"]) > 1 else "", "title": V.count_line(c["check"], c["hits"], c["total"]), "looked": W.CHECKS[c["check"]]["looked"], "tail": W.CHECKS[c["check"]]["tail"]} for c in w["checks"]]
        rows = [V.row(self.Q[s], self.ask(self.Q[s], w["id"])) for s in w["questions"]]
        c0m = w["checks"][0].get("models") or {}
        model_bars = []
        for name in self.meta["panel"]:
            h, n = c0m.get(name, [0, 0])
            if n:
                model_bars.append({"name": name, "short": self.short_model(name), "pct": V.pct(h, n), "hits": h, "total": n})
        model_bars.sort(key=lambda x: (-x["pct"], x["name"]))
        self.page("word.html", V.w_url(w["id"]), "w-" + w["id"], f"‘{w['label']}’ 붙여 물으면 AI가 듣나 | 말끝",
                  f"‘{w['label']}’ 질문 {len(rows)}개의 답을 읽었습니다. {lead} 끝에 붙일 한마디: {checks[0]['tail']} 출처: GenRank.com {self.meta['week_label']}주",
                  ("붙이는 말", f"‘{w['label']}’", lead), priority="0.8",
                  w={"label": w["label"], "gloss": base["gloss"], "lead": "", "checks": checks, "josa": W.josa(w["label"], "이/가")[-1]}, rows=rows,
                  model_bars=model_bars, heat_url=V.h_url())

    def heatmap(self):
        rows, cols, by_rate, gaps = self.heat_parts()
        all_miss = [r["label"] for r in rows if all(c["heard"] < 50 for c in r["cells"] if c)]
        least = rows[0] if rows else None
        most = rows[-1] if rows else None
        lead = (f"GenRank.com이 {self.meta['week_label']}주({self.meta['week_start']} 측정)에 AI {len(cols)}곳에 물은 답을 말끝이 읽고, "
                "말마다 바라는 것이 답에 담겼는지 셌습니다. 칸은 그 AI의 답 가운데 그 말을 들은 비율이고, 빨간 칸일수록 많이 흘려들었습니다.")
        self.page("heatmap.html", V.h_url(), "heatmap", "AI별 누락률 히트맵: AI 6곳은 어떤 말을 흘려듣나 | 말끝",
                  f"GenRank.com {self.meta['week_label']}주 답을 AI {len(cols)}곳과 말 {len(rows)}개로 나눠 센 누락률 히트맵. "
                  f"가장 많이 흘려들은 말은 ‘{least['label']}’({least['pct']}% 들음)입니다. 출처: GenRank.com",
                  ("AI별 누락률", f"{len(cols)}곳 × 말 {len(rows)}개", f"가장 많이 흘려들은 말: ‘{least['label']}’ · {least['pct']}%"),
                  priority="0.9", rows=rows, cols=cols, by_rate=by_rate, gaps=gaps, lead=lead,
                  least=least, most=most, all_miss=all_miss, heard_line=int(N.HEARD_LINE * 100))

    def words_index(self):
        rows = [{"label": w["label"], "url": V.w_url(w["id"]), "line": V.word_line(w), "gloss": w["gloss"], "n": len(w["questions"])}
                for w in sorted(self.s["words"], key=lambda w: w["checks"][0]["total"] < 48)]      # 답이 적은 말은 뒤로
        self.page("words.html", "/words/", "words", f"붙이는 말 {len(rows)}개, AI는 얼마나 들었나 | 말끝",
                  f"GenRank.com 질문에 들어 있던 말 {len(rows)}개마다 AI 답이 그 말을 얼마나 담았는지 셌습니다. 많이 흘려들은 말부터 보여 드립니다. 출처: GenRank.com",
                  ("붙이는 말", "AI가 많이 흘려들은 말부터", self.finding), priority="0.9", rows=rows)

    def pair(self, p):
        pv = self.pair_view(p)
        sides = []
        for slug, wid in ((p["a"], p["word_a"]), (p["b"], p["word_b"])):
            q = self.Q[slug]
            a = self.ask(q, wid)
            sides.append({"url": V.q_url(slug), "html": V.mark(q["text"], a["span"]), "name": q["top"][0]["name"], "trials": q["trials"],
                          "mentions": q["top"][0]["mentions"], "v": V.verdict(q, a), "genrank_url": q["genrank_url"]})
        headline = f"‘{pv['label_a']}’{W.josa(pv['label_a'], '이면/면')[len(pv['label_a']):]} {pv['name_a']}, ‘{pv['label_b']}’{W.josa(pv['label_b'], '이면/면')[len(pv['label_b']):]} {pv['name_b']}"
        pv["headline"], pv["share_text"] = headline, f"AI에게 {p['thing']} 물어볼 때, {headline}. 너라면 어떻게 물어?"
        self.page("pair.html", V.p_url(p["a"], p["b"]), "p-" + safe_name(p["a"] + "--" + p["b"]), f"{p['thing']}: {headline} | 말끝",
                  f"AI에게 같은 {W.josa(p['thing'], '을/를')} 다른 말로 물었더니 가장 많이 나온 이름이 달랐습니다. {headline}. GenRank.com {self.meta['week_label']}주 자료. 출처: GenRank.com",
                  (f"AI에게 {W.josa(p['thing'], '을/를')} 물을 때", headline, "같은 물건도 말을 바꾸면 이름이 바뀝니다."), priority="0.6", p=pv, sides=sides)

    def entity(self, e):
        rows = []
        for it in sorted(e["all"], key=lambda x: (x["order"], -x["mentions"])):
            q = self.Q[it["q"]]
            rows.append({"slug": q["slug"], "url": V.q_url(q["slug"]), "html": V.mark(q["text"], q["asks"][0]["span"]), "trials": q["trials"], "mentions": it["mentions"],
                         "order": it["order"], "genrank_url": q["genrank_url"]})
        lead = f"말끝이 읽은 질문 가운데 {len(rows)}개에서 많이 나온 다섯 이름에 들었고, {len(e['first'])}개에서 가장 많이 나왔습니다. 횟수를 센 것이며 품질이나 판매 순위가 아닙니다."
        self.page("entity.html", V.e_url(e["slug"]), "q-" + safe_name(rows[0]["slug"]), f"{e['name']}: 어떤 질문에 이름이 나왔나 | 말끝",
                  f"{e['name']} · AI 답에 이 이름이 많이 나온 질문 {len(rows)}개를 모았습니다. {lead} 출처: GenRank.com {self.meta['week_label']}주",
                  None, priority="0.4",
                  e={"name": e["name"], "lead": lead, "genrank_url": f"https://www.genrank.com/ko-kr/e/{e['slug']}"}, rows=rows)

    def about(self):
        review = N.read_json(os.path.join(ROOT, "data", "review.json"), {}) or {}
        checks = []
        for cid, c in W.CHECKS.items():
            # 물건을 살 때와 가게를 찾을 때 보는 것이 다른 말은 어느 쪽인지 적는다
            where = {"buy": " 물건", "go": " 가게", "use": " 가입"}
            labels = []
            for w in W.WORDS:
                kinds = [k for k, v in w["check"].items() if v == cid]
                if kinds:
                    split = len({v for v in w["check"].values() if v}) > 1
                    labels.append((w["label"], where[kinds[0]] if split else ""))
            if any(x["check"] == cid for w in self.s["words"] for x in w["checks"]):
                checks.append({"labels": ", ".join(f"‘{x}’{y}" for x, y in labels), "yes": c["yes"], "looked": c["looked"], "tail": c["tail"]})
        self.page("about.html", "/about/", "about", "세는 법과 쓴 도구 | 말끝",
                  "말끝이 GenRank.com API v2에서 무엇을 읽고 어떻게 세는지, 한계와 쓴 도구를 적었습니다. 출처: GenRank.com",
                  ("세는 법", "무엇을 읽고 어떻게 셌나", "GenRank.com API v2"), priority="0.5", og_type="website", checks=checks, review=review,
                  heard_line=int(N.HEARD_LINE * 100))

    def build(self):
        t0 = time.time()
        if os.path.isdir(self.out):
            shutil.rmtree(self.out)
        os.makedirs(self.out)
        self.home()
        for q in self.Q.values():
            self.question(q)
        for c in self.s["categories"].values():
            self.category(c)
        for w in self.s["words"]:
            self.word(w)
        for p in self.s["pairs"]:
            self.pair(p)
        for e in self.s["names"].values():
            self.entity(e)
        self.words_index()
        self.heatmap()
        self.about()
        self.write("404.html", self.env.get_template("404.html").render(title="찾는 페이지가 없습니다 | 말끝", description="주소가 바뀌었거나 이번 주 측정에서 빠진 질문입니다. 첫 화면에서 다시 골라 주세요. 출처: GenRank.com",
                                                                       canonical=self.url + "/404.html", og_image=self.url + "/og/home.png", jsonld=""))
        self.board.update({"week": self.meta["week_label"], "q": {s: self.board_q(q, sample=False) for s, q in self.Q.items()}, "checks": {c: self.board_check(c) for c in W.CHECKS}})
        self.write("data/board.json", json.dumps(self.board, ensure_ascii=False, separators=(",", ":")))
        shutil.copytree(os.path.join(ROOT, "static"), os.path.join(self.out, "static"))
        self.write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {self.url}/sitemap.xml\n")
        self.write(".nojekyll", "")   # GitHub Pages 가 Jekyll 을 거치지 않고 그대로 올리게 한다
        day = self.meta["built_at"][:10]
        self.write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                   + "\n".join(f"<url><loc>{V.esc(u)}</loc><lastmod>{day}</lastmod><priority>{p}</priority></url>" for u, p in self.pages) + "\n</urlset>\n")
        if not self.quick:
            import fonts
            import og
            fonts.build_fonts(self.out)
            og.render_all(self.og_jobs, os.path.join(self.out, "og"), self.meta["week_label"])
        print(f"[만들기] {len(self.pages)}쪽, {time.time() - t0:.1f}초 → {os.path.relpath(self.out, ROOT)}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=N.SNAPSHOT)
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", ""))
    ap.add_argument("--quick", action="store_true", help="글꼴과 공유 그림을 만들지 않는다")
    args = ap.parse_args(argv)
    snap = N.read_json(args.snapshot)
    if not snap:
        print("보여 줄 자료(data/snapshot.json)가 없습니다. bash build.sh 로 먼저 받아 주세요.", file=sys.stderr)
        return 1
    if not args.site_url:
        print("SITE_URL 이 없습니다. .env.local 에 배포할 주소를 적어 주세요. 예: SITE_URL=https://malkkeut.vercel.app", file=sys.stderr)
        return 1
    base = urlsplit(args.site_url).path.rstrip("/")
    Site(snap, args.out, args.site_url, os.environ.get("REPO_URL", ""), args.quick, base=base).build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
