#!/usr/bin/env python3
"""이번 주 GenRank.com 자료를 받아 data/cache/{week_start}/ 에 저장한다.

  python3 scripts/fetch_genrank.py                 # 받을 것을 다 받고, 남은 한도로 지난 3주 답변까지
  python3 scripts/fetch_genrank.py --no-past       # 이번 주만
  python3 scripts/fetch_genrank.py --max-questions 200

순서
  1) /runs 로 측정이 끝난 주를 확인한다. 이미 다 받은 주면 지난 주차 답변만 이어서 받는다.
  2) 분야(제품, 서비스, 장소, 소프트웨어)마다 질문 문장을 전부 읽고, 붙이는 말이 들어 있는 질문만 고른다.
  3) 고른 질문의 결과를 50개씩 받는다. (질문 수만큼 하루 한도에서 빠진다)
  4) 남은 한도 안에서 같은 질문의 지난 3주 답변을 받아 6개를 24개로 늘린다.

끝난 코드: 0 완료, 1 이번 주 자료를 받지 못함, 2 키 없음
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import groups as G  # noqa: E402
import words as W  # noqa: E402
from genrank_client import GenRankClient, GenRankError  # noqa: E402

KST = timezone(timedelta(hours=9))
HISTORY = os.path.join(ROOT, "data", "history")
SNAPSHOT = os.path.join(ROOT, "data", "snapshot.json")
NOTHING_NEW = 3                          # 끝내는 값: 0 받음, 1 못 받음, 2 키 없음, 3 새 측정 없음
CACHE = os.environ.get("MALKKEUT_CACHE") or os.path.join(ROOT, "data", "cache")
RESERVE = 40  # 하루 한도에서 남겨 둘 양


def load_env_file(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def has_check(wid: str) -> bool:
    return any(W.BY_ID[wid]["check"].values())


def pick_questions(questions: list[dict], limit: int, must: list[str], skip: set[str]) -> list[str]:
    """붙이는 말이 있는 질문을 말마다 고르게, 질문 점수가 높은 순으로 고른다."""
    pool = {q["slug"]: q for q in questions if q["slug"] not in skip}
    by_word = {w["id"]: [] for w in W.WORDS}
    for q in pool.values():
        for wid in W.match_words(q["text"]):
            if has_check(wid):
                by_word[wid].append(q)
    for lst in by_word.values():
        lst.sort(key=lambda q: (-q["score"], q["slug"]))

    chosen: list[str] = []
    seen: set[str] = set()

    def add(slug):
        if slug in pool and slug not in seen and len(chosen) < limit:
            seen.add(slug)
            chosen.append(slug)

    for slug in must:
        add(slug)
    # 같은 물건을 두 가지 이상의 말로 물은 묶음은 먼저 넣는다. 이름이 바뀌는 것을 견줄 수 있는 유일한 자료다.
    groups: dict[tuple, list[dict]] = {}
    for q in pool.values():
        if W.match_words(q["text"]) and G.thing_of(q["text"]):
            groups.setdefault(G.core_key(q["text"]), []).append(q)
    multi = [qs for qs in groups.values() if len({w for q in qs for w in W.match_words(q["text"])}) >= 2 and len(qs) >= 2]
    multi.sort(key=lambda qs: -sum(q["score"] for q in qs))
    for qs in multi:
        if len(chosen) >= limit // 2:
            break
        for q in qs[:6]:
            add(q["slug"])
    # 말마다 돌아가며 한 개씩
    i = 0
    while len(chosen) < limit and any(i < len(v) for v in by_word.values()):
        for lst in by_word.values():
            if i < len(lst):
                add(lst[i]["slug"])
        i += 1
    return chosen


def already_have(cache_root, wk):
    """지난번에 받아 둔 그 주 답변. {질문: 응답}. 같은 답을 두 번 받아 한도를 쓰지 않으려고 본다."""
    have = {}
    for p in glob.glob(os.path.join(HISTORY, "????-??-??.json")):      # 원문은 없어도 센 수가 저장소에 있다
        for slug, q in read_json(p, {}).get("questions", {}).items():
            if wk in q.get("weeks", {}):
                have[slug] = None
    for p in glob.glob(os.path.join(cache_root, "????-??-??", "past", wk, "*.json")):
        have[os.path.basename(p)[:-5]] = p
    for p in glob.glob(os.path.join(cache_root, wk, "results", "*.json")):
        for r in read_json(p, {}).get("results", []):
            have[(r.get("question") or {}).get("slug")] = r
    return have


def fetch_past_weeks(client, week_dir, week, meta, weeks_back, log):
    """지난 주차 답변을 한도 안에서 이어 받는다. 이미 받은 파일은 건너뛴다."""
    got = 0
    skip = tuple(read_json(os.path.join(ROOT, "data", "skip.json"), {}).get("categories", []))
    drop = set()                                              # 쓰지 않는 분야인지는 결과를 받아 봐야 안다
    for p in glob.glob(os.path.join(week_dir, "results", "*.json")):
        for r in read_json(p, {}).get("results", []):
            q = r.get("question") or {}
            if skip and any(c.startswith(skip) for c in q.get("categories", [])):
                drop.add(q.get("slug"))
    slugs = [s for s in meta["slugs"] if s not in drop]
    for back in range(1, weeks_back + 1):
        wk = (date.fromisoformat(week) - timedelta(days=7 * back)).isoformat()
        have = already_have(os.path.dirname(week_dir), wk)
        for slug in slugs:
            out = os.path.join(week_dir, "past", wk, f"{slug}.json")
            if os.path.exists(out):
                continue
            if slug in have:
                if have[slug] is None:
                    continue
                dump(out, have[slug] if isinstance(have[slug], dict) else read_json(have[slug], {}))
                continue
            if client.quota_left is not None and client.quota_left <= RESERVE:
                log(f"  하루 한도가 {client.quota_left}건 남아 지난 주차는 여기까지 받습니다. 내일 다시 돌리면 이어서 받습니다.")
                return got
            try:
                client.get(f"/questions/{slug}/results", {"week": wk}, out)
                got += 1
            except GenRankError as e:
                if e.status == 404:
                    dump(out, {"responses": [], "note": str(e)})
                    continue
                log(f"  지난 주차를 다 받지 못했습니다({e}). 받은 것까지만 씁니다.")
                return got
        log(f"  {wk} 주 답변까지 받음")
    meta["past_complete"] = True
    return got


def main(argv=None, client=None) -> int:
    load_env_file(os.path.join(ROOT, ".env.local"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-questions", type=int, default=480)
    ap.add_argument("--no-past", action="store_true", help="지난 3주 답변을 받지 않는다")
    ap.add_argument("--force", action="store_true", help="이미 받은 주도 다시 받는다")
    args = ap.parse_args(argv)
    log = lambda s: print(s, flush=True)  # noqa: E731

    if client is None:
        key = os.environ.get("GENRANK_API_KEY", "").strip()
        if not key:
            print("GENRANK_API_KEY 가 없습니다. .env.local 에 적어 주세요.", file=sys.stderr)
            return 2
        client = GenRankClient(key, CACHE)

    week_dir = None
    try:
        probe = os.path.join(CACHE, "_probe_runs.json")
        runs = client.get("/runs", {"scope": "national", "weeks": 6}, probe)
        done = sorted(r["week_start"] for r in runs.get("runs", [])
                      if r.get("status") == "completed" and r.get("scope", "national") == "national")
        if not done:
            print("측정이 끝난 주가 없습니다.", file=sys.stderr)
            return 1
        week = done[-1]
        week_dir = os.path.join(CACHE, week)
        meta_path = os.path.join(week_dir, "_fetch_meta.json")
        meta = read_json(meta_path, {})

        if not meta and not args.force:
            made = (read_json(SNAPSHOT, {}).get("meta") or {})
            if made.get("source") == "live" and made.get("week_start") == week:
                log(f"[받기] {week} 주로 이미 만들었습니다. 새 측정이 없어 받지 않습니다.")
                return NOTHING_NEW

        if meta.get("status") != "complete" or args.force:
            meta = {"week_start": week, "status": "running", "started_at": datetime.now(KST).isoformat(timespec="seconds")}
            dump(meta_path, meta)
            dump(os.path.join(week_dir, "runs.json"), runs)
            client.get("/models", {}, os.path.join(week_dir, "models.json"))
            client.get("/categories", {"limit": 1000}, os.path.join(week_dir, "categories.json"))

            everything = []
            for top in W.TOP_FIELDS:
                offset = 0
                while True:
                    try:
                        page = client.get(f"/categories/{top}/questions", {"limit": 200, "offset": offset},
                                          os.path.join(week_dir, "questions", f"{top}-{offset:05d}.json"))
                    except GenRankError as e:
                        if e.status == 404:  # 없는 분야는 건너뛴다
                            break
                        raise
                    rows = page.get("questions", [])
                    for q in rows:
                        if q.get("status", "active") == "active" and not q.get("region_id"):
                            everything.append({"slug": q["slug"], "text": q.get("text", ""), "top": top,
                                               "score": float((q.get("rank") or {}).get("score") or 0)})
                    offset += len(rows)
                    if not rows or offset >= int(page.get("total", 0)):
                        break
                log(f"[받기] {top}: 질문 {offset}개를 읽음")

            home = read_json(os.path.join(ROOT, "data", "home.json"), {})
            skip = set(read_json(os.path.join(ROOT, "data", "skip.json"), {}).get("questions", []))
            must = [home.get("from", ""), home.get("to", "")]
            slugs = pick_questions(everything, args.max_questions, must, skip)
            if not slugs:
                raise GenRankError(0, "EMPTY", "붙이는 말이 있는 질문을 찾지 못했습니다.")
            if client.quota_left is not None and client.quota_left - RESERVE < len(slugs):
                room = client.quota_left - RESERVE
                # 일요일(하루 100건)이나 한도를 거의 쓴 날에 받으면 몇 개만 담긴 반쪽 자료가 된다.
                if room < len(slugs) // 2:
                    raise GenRankError(429, "LOW_QUOTA", f"질문 {len(slugs)}개를 받아야 하는데 오늘 한도가 {client.quota_left}건 남았습니다. 내일 다시 받으세요.")
                slugs = pick_questions(everything, room, must, skip)
            log(f"[받기] 질문 {len(everything)}개 가운데 붙이는 말이 있는 {len(slugs)}개를 고름")
            scores = {q["slug"]: q["score"] for q in everything}
            for i in range(0, len(slugs), 50):
                part = slugs[i:i + 50]
                client.get("/questions/results", {"slugs": ",".join(part)},
                           os.path.join(week_dir, "results", f"batch-{i // 50:03d}.json"))
                log(f"  결과 {min(i + 50, len(slugs))}/{len(slugs)}")
            meta.update({"status": "complete", "read_questions": len(everything), "slugs": slugs,
                         "scores": {s: scores.get(s, 0) for s in slugs},
                         "finished_at": datetime.now(KST).isoformat(timespec="seconds"), "requests": client.requests})
            dump(meta_path, meta)
        else:
            log(f"[받기] {week} 주 자료는 이미 있습니다.")

        if not args.no_past and not meta.get("past_complete"):
            got = fetch_past_weeks(client, week_dir, week, meta, 3, log)
            meta["past_requests"] = meta.get("past_requests", 0) + got
            dump(meta_path, meta)
        log(f"[받기] 끝: 요청 {client.requests}건, 오늘 남은 한도 {client.quota_left if client.quota_left is not None else '알 수 없음'}")
        return 0
    except GenRankError as e:
        print(f"[받기] 이번 주 자료를 받지 못했습니다: {e}", file=sys.stderr)
        if week_dir:
            m = read_json(os.path.join(week_dir, "_fetch_meta.json"), {})
            if m.get("status") != "complete":
                m.update({"status": "partial", "error": str(e)})
                dump(os.path.join(week_dir, "_fetch_meta.json"), m)
        return 1


if __name__ == "__main__":
    sys.exit(main())
