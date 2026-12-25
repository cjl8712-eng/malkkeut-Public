#!/usr/bin/env python3
"""저장한 GenRank.com 응답을 화면에 쓸 자료(data/snapshot.json)로 정리한다.

  python3 scripts/normalize.py                     # 가장 최근에 다 받은 주
  python3 scripts/normalize.py --keep-old          # 새로 받지 못했을 때: 지난 자료에 알림만 붙인다
  python3 scripts/normalize.py --raw DIR --out F --fixture   # 시험용

세는 법
  가장 많이 나온 이름: cells_4w 의 mentions 를 AI 서비스 전체에서 더한 값이 가장 큰 이름. GenRank.com 순위(가중 점수)와는 다를 수 있다.
  말을 들은 답:        responses[].response_text 에서 words.CHECKS 의 규칙이 맞는 답. 답이 비었거나 실패한 것은 세지 않는다.
답변 원문은 화면 자료에 넣지 않는다. 근거로 보여 줄 짧은 구절과, 검사해 보기에 쓸 답변 일부만 남긴다.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import groups as G  # noqa: E402
import words as W  # noqa: E402

KST = timezone(timedelta(hours=9))
CACHE = os.environ.get("MALKKEUT_CACHE") or os.path.join(ROOT, "data", "cache")
SNAPSHOT = os.path.join(ROOT, "data", "snapshot.json")
HISTORY = os.path.join(ROOT, "data", "history")
HEARD_LINE = 0.75  # 이 비율 이상이면 '들었음'
TRY_CHARS = 420


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def dump(path, obj, indent=1):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def week_label(week_start: str) -> str:
    """GenRank.com 주차 표기. 2026-12-20 → 2026-52 (그 주 토요일이 속한 해와 순번)"""
    sat = date.fromisoformat(week_start) + timedelta(days=6)
    return f"{sat.year}-{(sat - date(sat.year, 1, 1)).days // 7 + 1:02d}"


def latest_complete_week(cache: str):
    weeks = []
    for p in glob.glob(os.path.join(cache, "????-??-??", "_fetch_meta.json")):
        if (read_json(p, {}) or {}).get("status") == "complete":
            weeks.append(os.path.basename(os.path.dirname(p)))
    return max(weeks) if weeks else None


def load_results(raw_dir: str):
    out = {}
    for p in sorted(glob.glob(os.path.join(raw_dir, "results", "*.json"))):
        for r in (read_json(p, {}) or {}).get("results", []):
            slug = (r.get("question") or {}).get("slug")
            if slug:
                out[slug] = r
    return out


def load_answers(raw_dir: str, slug: str, result: dict) -> list[dict]:
    """이번 주 답변 + 받아 둔 지난 주차 답변. 새 주가 앞에 온다."""
    names = {m["model_id"]: m.get("name") or m["model_id"] for m in result.get("models", [])}
    answers = []

    def take(rows, week):
        for a in rows or []:
            if a.get("status") == "ok" and (a.get("response_text") or "").strip():
                answers.append({"model": names.get(a.get("model_id"), a.get("model_id") or ""), "week": a.get("week_start") or week,
                                "text": a["response_text"]})

    take(result.get("responses"), result.get("week_start"))
    for p in sorted(glob.glob(os.path.join(raw_dir, "past", "????-??-??", f"{slug}.json")), reverse=True):
        past = read_json(p, {}) or {}
        for m in past.get("models", []) or []:
            names.setdefault(m["model_id"], m.get("name") or m["model_id"])
        take(past.get("responses"), os.path.basename(os.path.dirname(p)))
    return answers


def count_names(result: dict):
    ents = {e["id"]: e for e in result.get("entities", [])}
    trials, agg = {}, {}
    for c in (result.get("cells_4w") or {}).get("cells", []):
        mid = c.get("model_id")
        trials[mid] = max(trials.get(mid, 0), int(c.get("trials") or 0))
        n = int(c.get("mentions") or 0)
        if n <= 0:
            continue
        a = agg.setdefault(c.get("entity_id"), {"m": 0, "r": 0.0})
        a["m"] += n
        a["r"] += float(c.get("mean_rank") or 9) * n
    rows = [{"slug": ents[i]["slug"], "name": ents[i]["name"], "mentions": a["m"], "mean_rank": round(a["r"] / a["m"], 2)}
            for i, a in agg.items() if i in ents]
    rows.sort(key=lambda r: (-r["mentions"], r["mean_rank"], r["name"]))
    return rows[:5], len(rows), sum(trials.values())


def rule_mark(cid: str) -> str:
    """규칙이 바뀌면 달라지는 짧은 표시. 옛 규칙으로 센 수를 새 규칙의 수와 섞지 않으려고 쓴다."""
    return hashlib.sha1(W.CHECKS[cid]["pattern"].encode()).hexdigest()[:8]


def counted_before(folder: str) -> dict:
    """저장소에 남긴 지난 측정의 센 수. {(질문, 주, 검사): (들은 수, 답 수, {AI: [들은 수, 답 수]})}
    GitHub Actions 처럼 받은 원문이 없는 곳에서도 지난 3주를 다시 받지 않고 이어 세려고 쓴다."""
    out = {}
    for p in sorted(glob.glob(os.path.join(folder, "????-??-??.json"))):
        h = read_json(p, {}) or {}
        good = {c for c, mark in h.get("rules", {}).items() if c in W.CHECKS and mark == rule_mark(c)}
        panel = h.get("panel") or []
        for slug, q in h.get("questions", {}).items():
            for wk, checks in q.get("weeks", {}).items():
                for cid, (hit, n) in checks.items():
                    if cid in good and n >= (out.get((slug, wk, cid)) or (0, 0, {}))[1]:
                        arr = ((q.get("models") or {}).get(wk) or {}).get(cid) or []
                        mm = {name: [int(pair[0]), int(pair[1])] for name, pair in zip(panel, arr) if pair and pair[1]}
                        out[(slug, wk, cid)] = (hit, n, mm)
    return out


def run_check(cid: str, answers: list[dict], before: dict) -> dict:
    """before: {주: (들은 수, 답 수, {AI: [들은 수, 답 수]})} 원문 없이 센 수만 남아 있는 지난 주차"""
    hits, quotes, sample, by_week, by_model, model_weeks = 0, [], None, {}, {}, {}
    for a in answers:
        ok, piece = W.heard(cid, a["text"])
        wk = by_week.setdefault(a["week"], [0, 0])
        wk[1] += 1
        name = a["model"]
        bm = by_model.setdefault(name, [0, 0])
        bm[1] += 1
        if ok:
            hits += 1
            wk[0] += 1
            bm[0] += 1
            if len(quotes) < 4 and name not in {q["model"] for q in quotes}:
                quotes.append({"model": name, "week": a["week"], "text": piece})
        else:
            t = W.clean_answer(a["text"])
            if len(t) >= 60 and (sample is None or (len(t) < sample["len"] and sample["len"] > TRY_CHARS)):
                sample = {"model": name, "week": a["week"], "len": len(t),
                          "text": t[:TRY_CHARS] + ("…" if len(t) > TRY_CHARS else "")}
        wm = model_weeks.setdefault(a["week"], {}).setdefault(name, [0, 0])
        wm[1] += 1
        if ok:
            wm[0] += 1
    if sample:
        sample.pop("len")
    for wk, (h, n, mm) in before.items():
        if wk not in by_week and n:
            by_week[wk] = [h, n]
            hits += h
            for name, (mh, mn) in (mm or {}).items():
                bm = by_model.setdefault(name, [0, 0])
                bm[0] += mh
                bm[1] += mn
                wm = model_weeks.setdefault(wk, {}).setdefault(name, [0, 0])
                wm[0] += mh
                wm[1] += mn
    total = sum(n for _, n in by_week.values())
    state = "none" if not total else ("heard" if hits / total >= HEARD_LINE else "missed")
    return {"check": cid, "hits": hits, "total": total, "state": state, "quotes": quotes, "sample": sample,
            "weeks": [{"week": w, "hits": h, "total": n} for w, (h, n) in sorted(by_week.items(), reverse=True)],
            "models": {k: v for k, v in by_model.items() if v[1] and k},
            "week_models": {w: {k: v for k, v in rows.items() if v[1] and k} for w, rows in model_weeks.items() if any(v[1] for v in rows.values())}}


def pick_leaf(result: dict, cats: dict) -> str:
    keys = [k for k in (result.get("question") or {}).get("categories", []) if k in cats]
    if not keys:
        return ""
    return max(keys, key=lambda k: (int(cats[k].get("level") or 0), len(k)))


def normalize(raw_dir: str, source: str = "live", history: str = "") -> dict:
    fm = read_json(os.path.join(raw_dir, "_fetch_meta.json"), {}) or {}
    runs = read_json(os.path.join(raw_dir, "runs.json"), {}) or {}
    cats = {c["key"]: c for c in (read_json(os.path.join(raw_dir, "categories.json"), {}) or {}).get("categories", [])}
    models = (read_json(os.path.join(raw_dir, "models.json"), {}) or {}).get("models", [])
    skip = read_json(os.path.join(ROOT, "data", "skip.json"), {}) or {}
    brand_groups = (read_json(os.path.join(ROOT, "data", "same_brand.json"), {}) or {}).get("groups", [])
    results = load_results(raw_dir)
    week = fm.get("week_start") or max((r.get("week_start", "") for r in results.values()), default="")
    if not week or not results:
        raise SystemExit("정리할 응답이 없습니다: " + raw_dir)

    old = counted_before(history) if history else {}
    back = [(date.fromisoformat(week) - timedelta(days=7 * k)).isoformat() for k in (1, 2, 3)]
    questions, dropped, seen = {}, 0, set()
    hist_models = {}                       # {(질문, 주, 검사): [AI 순서대로 [들은 수, 답 수]]} → data/history 에 남긴다
    panel = [m.get("name") or m["model_id"] for m in models]
    panel_set = set(panel)
    for slug in fm.get("slugs") or list(results):
        res = results.get(slug)
        if not res or slug in skip.get("questions", []):
            dropped += 1
            continue
        text = (res.get("question") or {}).get("text", "")
        if " ".join(text.split()) in seen:      # 주소만 다르고 문장이 같은 질문은 하나만 쓴다
            dropped += 1
            continue
        leaf = pick_leaf(res, cats)
        if not leaf or any(leaf.startswith(p) for p in skip.get("categories", [])):
            dropped += 1
            continue
        top, named, trials = count_names(res)
        answers = load_answers(raw_dir, slug, res)
        if not top or not answers:
            dropped += 1
            continue
        kind = W.kind_of(leaf)
        asks = []
        for wid in W.match_words(text):
            cid = W.check_id(wid, kind)
            if cid:
                got = run_check(cid, answers, {w: old[(slug, w, cid)] for w in back if (slug, w, cid) in old})
                got["models"] = {k: v for k, v in got["models"].items() if k in panel_set}
                wm = got.pop("week_models", {})
                for wk, mm in wm.items():
                    hist_models[(slug, wk, cid)] = [[mm.get(name, [0, 0])[0], mm.get(name, [0, 0])[1]] for name in panel]
                asks.append({"word": wid, "span": list(W.word_span(text, wid)), **got})
        if not asks:
            dropped += 1
            continue
        seen.add(" ".join(text.split()))
        questions[slug] = {
            "slug": slug, "text": text, "score": (fm.get("scores") or {}).get(slug, 0), "cat": leaf, "kind": kind,
            "thing": G.thing_of(text), "core": list(G.core_key(text)), "top": top, "named": named, "trials": trials,
            "answers": max(a["total"] for a in asks), "asks": asks, "genrank_url": f"https://www.genrank.com/ko-kr/q/{slug}",
        }
    if not questions:
        raise SystemExit("화면에 쓸 질문이 없습니다.")

    # 말마다 모아 세기 (검사마다 AI별로도 모은다)
    words_out = []
    for w in W.WORDS:
        rows, hits, total, checks = [], 0, 0, {}
        for q in questions.values():
            for a in q["asks"]:
                if a["word"] == w["id"] and a["total"]:
                    rows.append(q["slug"])
                    hits += a["hits"]
                    total += a["total"]
                    c = checks.setdefault(a["check"], {"check": a["check"], "questions": 0, "hits": 0, "total": 0, "models": {}})
                    c["questions"] += 1
                    c["hits"] += a["hits"]
                    c["total"] += a["total"]
                    for name, (mh, mn) in (a.get("models") or {}).items():
                        m = c["models"].setdefault(name, [0, 0])
                        m[0] += mh
                        m[1] += mn
        if rows:
            rows.sort(key=lambda s: (-questions[s]["score"], s))
            words_out.append({"id": w["id"], "label": w["label"], "gloss": w["gloss"], "questions": rows, "hits": hits, "total": total,
                              "checks": sorted(checks.values(), key=lambda c: -c["questions"])})
    words_out.sort(key=lambda w: (w["hits"] / w["total"], -w["total"]))

    # 같은 물건을 다른 말로 물은 짝
    pairs, told = [], set()
    by_core = {}
    for q in questions.values():
        if q["thing"]:
            by_core.setdefault(tuple(q["core"]), []).append(q)
    for qs in by_core.values():
        qs.sort(key=lambda q: -q["score"])
        made = 0
        for i, a in enumerate(qs):
            for b in qs[i + 1:]:
                wa = next((x["word"] for x in a["asks"] if x["word"] not in {y["word"] for y in b["asks"]}), None)
                wb = next((x["word"] for x in b["asks"] if x["word"] not in {y["word"] for y in a["asks"]}), None)
                if not wa or not wb or a["kind"] != b["kind"] or made >= 4:
                    continue
                same = G.same_family(a["top"][0]["name"], b["top"][0]["name"], brand_groups)
                story = (a["thing"], frozenset([(wa, a["top"][0]["name"]), (wb, b["top"][0]["name"])]))
                if same or story in told:
                    continue
                told.add(story)
                pairs.append({"a": a["slug"], "b": b["slug"], "word_a": wa, "word_b": wb, "thing": a["thing"]})
                made += 1

    cats_out = {}
    for q in questions.values():
        c = cats[q["cat"]]
        parent = cats.get(c.get("parent_key") or "")
        row = cats_out.setdefault(q["cat"], {"key": q["cat"], "name": c.get("name_ko") or q["cat"],
                                             "field": (parent or c).get("name_ko") or "", "questions": [],
                                             "genrank_url": f"https://www.genrank.com/ko-kr/c/{q['cat']}"})
        row["questions"].append(q["slug"])
    for c in cats_out.values():
        c["questions"].sort(key=lambda s: (-questions[s]["score"], s))

    # 이름: 한 번이라도 맨 앞이거나, 두 질문 넘게 다섯 손가락에 든 이름만 쪽을 만든다
    names = {}
    for q in questions.values():
        for i, t in enumerate(q["top"]):
            n = names.setdefault(t["slug"], {"slug": t["slug"], "name": t["name"], "first": [], "all": []})
            n["all"].append({"q": q["slug"], "order": i + 1, "mentions": t["mentions"]})
            if i == 0:
                n["first"].append(q["slug"])
    names = {k: v for k, v in names.items() if v["first"] or len(v["all"]) >= 2}

    done = [r for r in runs.get("runs", []) if r.get("week_start") == week]
    all_asks = [a for q in questions.values() for a in q["asks"]]
    weeks_used = sorted({w["week"] for a in all_asks for w in a["weeks"]})
    snap = {
        "meta": {
            "source": source, "week_start": week, "week_label": week_label(week),
            "next_week": (date.fromisoformat(week) + timedelta(days=7)).isoformat(),
            "methodology": str((runs.get("meta") or {}).get("methodology_version", "")),
            "measured_questions": (done[0].get("questions_total") if done else None),
            "read_questions": fm.get("read_questions"), "dropped": dropped, "weeks_used": weeks_used,
            "panel": [m.get("name") or m["model_id"] for m in models],
            "built_at": datetime.now(KST).isoformat(timespec="seconds"), "notice": "",
        },
        "stats": {"questions": len(questions), "answers": sum(q["answers"] for q in questions.values()), "categories": len(cats_out),
                  "words": len(words_out), "names": len(names), "pairs": len(pairs)},
        "words": words_out, "questions": questions, "categories": cats_out, "pairs": pairs, "names": names,
        "_history_models": hist_models,
    }
    return snap


def add_history(snap: dict, folder: str, hist_models: dict | None = None):
    """질문마다 이름과 주별로 센 수만 남긴다. 지난주와 견주고, 다음 주에 이어 셀 때 쓴다."""
    hist_models = hist_models or {}
    compact = {}
    for s, q in snap["questions"].items():
        weeks, models = {}, {}
        for a in q["asks"]:
            for w in a["weeks"]:
                weeks.setdefault(w["week"], {})[a["check"]] = [w["hits"], w["total"]]
                mm = hist_models.get((s, w["week"], a["check"]))
                if mm and any(n for _, n in mm):
                    models.setdefault(w["week"], {})[a["check"]] = mm
        compact[s] = {"n": q["top"][0]["name"], "m": q["top"][0]["mentions"], "weeks": weeks, "models": models}
    dump(os.path.join(folder, snap["meta"]["week_start"] + ".json"),
         {"week_start": snap["meta"]["week_start"], "week_label": snap["meta"]["week_label"], "panel": snap["meta"]["panel"],
          "rules": {c: rule_mark(c) for c in W.CHECKS}, "questions": compact}, indent=None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep-old", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="새 측정이 없을 때: 지난번에 붙인 알림만 지운다")
    ap.add_argument("--raw", default="")
    ap.add_argument("--out", default=SNAPSHOT)
    ap.add_argument("--fixture", action="store_true")
    args = ap.parse_args(argv)

    if args.fresh:
        old = read_json(args.out)
        if old and old["meta"]["notice"]:
            old["meta"]["notice"] = ""
            dump(args.out, old)
        return 0

    if args.keep_old:
        week = None if args.raw else latest_complete_week(CACHE)
        old = read_json(args.out)
        if week and (not old or old["meta"]["week_start"] < week):
            pass  # 받아 둔 더 새 자료가 있으면 아래에서 그것으로 만든다
        elif old:
            old["meta"]["notice"] = (f"이번 주 자료를 아직 받지 못해 {old['meta']['week_label']}주({old['meta']['week_start']} 측정) "
                                     "자료를 보여 드립니다. 다음 갱신 때 다시 받습니다.")
            dump(args.out, old)
            print("[정리] 새 자료가 없어 지난 자료에 알림을 붙였습니다.")
            return 0
        else:
            print("[정리] 보여 줄 지난 자료도 없습니다. 키와 네트워크를 확인하고 다시 받아 주세요.", file=sys.stderr)
            return 1

    raw = args.raw
    if not raw:
        week = latest_complete_week(CACHE)
        if not week:
            print("[정리] 다 받은 주가 없습니다. scripts/fetch_genrank.py 를 먼저 돌리세요.", file=sys.stderr)
            return 1
        raw = os.path.join(CACHE, week)
    snap = normalize(raw, "fixture" if args.fixture else "live", "" if args.fixture else HISTORY)
    hist_models = snap.pop("_history_models", {})
    dump(args.out, snap)
    if not args.fixture:
        add_history(snap, HISTORY, hist_models)
    s = snap["stats"]
    print(f"[정리] {snap['meta']['week_label']}주: 질문 {s['questions']}개, 답변 {s['answers']}개, 말 {s['words']}개, 짝 {s['pairs']}개 → {os.path.relpath(args.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
