#!/usr/bin/env python3
"""키를 넣은 뒤 맨 처음 한 번 돌린다. 한도 7건을 써서 키가 되는지, 응답 모양이 이 코드가 아는 것과 같은지 본다.

  python3 scripts/probe.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import normalize as N  # noqa: E402
import words as W  # noqa: E402
from fetch_genrank import load_env_file  # noqa: E402
from genrank_client import GenRankClient, GenRankError  # noqa: E402


def need(where, obj, keys, bad):
    miss = [k for k in keys if k not in (obj or {})]
    print(f"  {'맞음' if not miss else '다름'}  {where}" + (f": {', '.join(miss)} 가 없음" if miss else ""))
    if miss:
        bad.append(where)


def main(client=None) -> int:
    load_env_file(os.path.join(N.ROOT, ".env.local"))
    tmp, bad = tempfile.mkdtemp(), []
    try:
        c = client or GenRankClient(os.environ.get("GENRANK_API_KEY", "").strip(), tmp)
        out = lambda n: os.path.join(tmp, n + ".json")  # noqa: E731
        runs = c.get("/runs", {"scope": "national", "weeks": 6}, out("runs"))
        done = sorted(r["week_start"] for r in runs.get("runs", []) if r.get("status") == "completed")
        need("/runs", (runs.get("runs") or [{}])[0], ["week_start", "status", "scope"], bad)
        need("/models", (c.get("/models", {}, out("models")).get("models") or [{}])[0], ["model_id", "name"], bad)
        need("/categories", (c.get("/categories", {"limit": 5}, out("cats")).get("categories") or [{}])[0], ["key", "name_ko", "level", "parent_key"], bad)
        qs = c.get("/categories/products/questions", {"limit": 200, "offset": 0}, out("qs"))
        need("/categories/products/questions", (qs.get("questions") or [{}])[0], ["slug", "text", "status", "rank"], bad)
        hit = next((q["slug"] for q in qs.get("questions", []) if "gaseongbi" in W.match_words(q["text"])), None) or qs["questions"][0]["slug"]
        res = c.get("/questions/results", {"slugs": hit}, out("res"))
        r = (res.get("results") or [{}])[0]
        need("/questions/results", r, ["question", "week_start", "models", "responses", "cells_4w", "entities"], bad)
        need("  responses", (r.get("responses") or [{}])[0], ["model_id", "response_text", "status"], bad)
        need("  cells_4w", ((r.get("cells_4w") or {}).get("cells") or [{}])[0], ["model_id", "entity_id", "trials", "mentions", "mean_rank"], bad)
        need("  categories", r.get("question"), ["categories", "slug", "text"], bad)
        wk = (date.fromisoformat(done[-1]) - timedelta(days=7)).isoformat()
        past = c.get(f"/questions/{hit}/results", {"week": wk}, out("past"))
        texts = [a for a in past.get("responses", []) if a.get("status") == "ok" and a.get("response_text")]
        need(f"/questions/{{slug}}/results?week={wk}", past, ["responses"], bad)
        print(f"        지난주 답 {len(texts)}개" + ("" if texts else ". 지난 주차 답이 비어 있으면 이번 주 답만으로 셉니다"))
        if r.get("responses"):
            print(f"\n시험 삼아 세어 본 질문: {r['question']['text']}")
            for a in r["responses"]:
                if a.get("status") == "ok" and a.get("response_text"):
                    ok, piece = W.heard("price_buy", a["response_text"])
                    print(f"  {a['model_id']}: 값 {'있음 ' + piece if ok else '없음'}")
        print(f"\n측정이 끝난 최근 주 {done[-1]}, 오늘 남은 한도 {c.quota_left}건")
        if bad:
            print("응답 모양이 다릅니다. 위에 '다름'이라고 나온 줄을 개발자(또는 AI)에게 그대로 보여 주세요. 키는 보여 주지 마세요.")
            return 1
        if c.quota_left is not None and c.quota_left < 540:
            print("한 번에 다 받기에는 한도가 모자랍니다. 대회 참가 등록을 마치면 하루 1,000건으로 늘어납니다. 일요일에는 100건입니다.")
        else:
            print("괜찮습니다. 이제 bash build.sh 를 돌리세요.")
        return 0
    except GenRankError as e:
        print(f"받지 못했습니다: {e}", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
