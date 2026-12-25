"""시험용 가짜 GenRank API. 화면에는 쓰지 않는다.

응답 모양은 공식 문서(https://www.genrank.com/api/v2/docs.md)를 따르고, 이름과 답변은 전부 지어낸 것이다.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from genrank_client import GenRankClient  # noqa: E402

WEEK = "2026-12-20"
MODELS = [{"model_id": f"m{i}", "name": n, "provider": "p", "weight": 1 / 6, "web_search": True, "collection": "api"}
          for i, n in enumerate(["ChatGPT", "네이버 AI 브리핑", "네이버 AI탭", "Claude", "Gemini", "구글 AI 개요"])]

CATS = [
    ("products", None, "제품", 1), ("services", None, "서비스", 1), ("places", None, "장소", 1), ("software", None, "소프트웨어", 1),
    ("products-baby", "products", "베이비 및 키즈", 2), ("products-baby-toys", "products-baby", "장난감", 3),
    ("products-baby-strollers", "products-baby", "유모차 및 카시트", 3),
    ("products-electronics", "products", "전자기기 및 가젯", 2), ("products-electronics-phones", "products-electronics", "스마트폰 및 태블릿", 3),
    ("products-home", "products", "홈 및 리빙", 2), ("products-home-air", "products-home", "공기청정기", 3),
    ("products-pets", "products", "반려동물 용품", 2), ("products-vehicles-suvs", "products", "SUV 및 크로스오버", 2),
    ("services-health", "services", "의료", 2), ("services-health-dental", "services-health", "치과", 3),
    ("services-financial", "services", "금융", 2), ("services-legal", "services", "법률", 2),
    ("places-campsites", "places", "캠핑장 및 글램핑", 2), ("software-notes", "software", "메모 앱", 2),
]

# (slug, 문장, 잎 카테고리, 점수)
QUESTIONS = [
    ("budget-friendly-toy-brands-ko", "가성비 좋은 장난감 브랜드는?", "products-baby-toys", 41),
    ("toy-brands-trusted-parents-ko", "부모들이 가장 신뢰하는 장난감 브랜드는?", "products-baby-toys", 44),
    ("baby-toys-best-general", "아기 국민 장난감 뭐 있어?", "products-baby-toys", 7),
    ("baby-toys-best-general-2", "어린이날 선물로 인기 있는 장난감 추천해 줘", "products-baby-toys", 7),
    ("baby-toys-soundbook", "아기 사운드북 인기 있는 거 추천해 줘", "products-baby-toys", 100),
    ("baby-toys-wooden", "원목 장난감 유명한 브랜드 추천해 줘", "products-baby-toys", 69),
    ("baby-toys-blocks", "돌 아기 블록 교구 추천해 줘", "products-baby-toys", 46),
    ("strollers-cheap", "가성비 좋은 유모차 추천해 줘", "products-baby-strollers", 60),
    ("strollers-safe", "안전한 카시트 추천해 줘", "products-baby-strollers", 55),
    ("strollers-travel", "여행 갈 때 쓰기 좋은 휴대용 유모차 추천해 줘", "products-baby-strollers", 38),
    ("phones-budget", "가성비 좋은 스마트폰 추천해 줘", "products-electronics-phones", 98),
    ("phones-parents", "부모님이 쓰기 좋은 스마트폰 추천해 줘", "products-electronics-phones", 64),
    ("phones-new", "최신 스마트폰 추천해 줘", "products-electronics-phones", 31),
    ("air-plain", "공기청정기 추천해 줘", "products-home-air", 100),
    ("air-budget", "가성비 좋은 공기청정기 브랜드는?", "products-home-air", 64),
    ("air-baby", "아기 방에 둘 공기청정기 추천해 줘", "products-home-air", 45),
    ("air-solo", "1인 가구 공기청정기 추천해 줘", "products-home-air", 9),
    ("air-premium", "프리미엄 공기청정기 추천해 줘", "products-home-air", 18),
    ("pets-pad", "가성비 좋은 강아지 배변패드 추천해 줘", "products-pets", 33),
    ("pets-aquarium", "초보자용 어항 세트 브랜드 추천해 줘", "products-pets", 12),
    ("suv-budget", "가성비 좋은 SUV는?", "products-vehicles-suvs", 88),
    ("suv-iphone", "아이폰 거치대 있는 SUV 추천해 줘", "products-vehicles-suvs", 3),
    ("dental-kids", "어린이 치과 잘 보기로 유명한 곳 추천해 줘", "services-health-dental", 52),
    ("dental-night", "직장인이 퇴근하고 갈 치과 추천해 줘", "services-health-dental", 20),
    ("dental-implant", "임플란트로 유명한 치과 브랜드 어디야?", "services-health-dental", 48),
    ("card-budget", "저렴한 연회비 신용카드 추천해 줘", "services-financial", 47),
    ("card-gukmin", "국민카드 혜택 알려줘", "services-financial", 47),
    ("legal-trust", "믿을 만한 변호사 사무소 추천해 줘", "services-legal", 30),
    ("camp-family", "아이랑 가기 좋은 캠핑장 추천해 줘", "places-campsites", 41),
    ("camp-first", "처음 가는 캠핑장 추천해 줘", "places-campsites", 26),
    ("camp-solo", "혼자 가기 좋은 캠핑장 추천해 줘", "places-campsites", 22),
    ("notes-first", "처음 쓰는 사람에게 좋은 메모 앱은?", "software-notes", 19),
    ("notes-popular", "인기 있는 메모 앱 추천해 줘", "software-notes", 29),
]

NAMES = ["가나토이", "다라블록", "마바 원목 놀이터 (MABA)", "사아상회", "자차카", "타파하우스 프리미엄 라인", "거너더", "러머버", "서어저", "처커터퍼"]
HIT_TEXT = ["{n}은 1만 5,000원대라 부담이 적습니다.", "{n}은 KC 인증을 받았고 리콜 이력이 없습니다.", "{n}은 12개월부터 쓸 수 있습니다.",
            "{n}은 후기가 많고 만족도가 높습니다.", "{n}은 무게 1.2kg에 폭 45cm입니다.", "{n}은 고르는 기준 세 가지를 모두 채웁니다.",
            "{n}은 어르신도 조작이 쉬운 편입니다.", "{n}은 평일 야간에도 엽니다.", "{n}은 2026년 3월에 나왔습니다."]


def h(*parts) -> int:
    return int(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def answer_text(slug, mid, week):
    r = h(slug, mid, week)
    n = [NAMES[(h(slug) + k) % len(NAMES)] for k in range(3)]
    base = f"**{n[0]}**, {n[1]}, {n[2]} 순으로 추천합니다.\n\n1. 원하는 용도에 맞는지 먼저 보세요.\n2. {n[0]}은 오래 쓰는 사람이 많습니다. 색과 모양이 다양하고 파는 곳도 많아 구하기 쉽습니다."
    if r % 5 < (h(slug) % 5):
        base += "\n\n" + HIT_TEXT[r % len(HIT_TEXT)].format(n=n[0]) + " " + HIT_TEXT[(r // 7) % len(HIT_TEXT)].format(n=n[1])
    return base


def result(slug, week):
    q = next(x for x in QUESTIONS if x[0] == slug)
    names = [NAMES[(h(slug) + k) % len(NAMES)] for k in range(6)]
    ents = [{"id": f"e-{NAMES.index(n)}", "slug": n.split(" (")[0].replace(" ", "-"), "name": n} for n in names]
    cells = []
    for i, e in enumerate(ents):
        for j, m in enumerate(MODELS):
            cells.append({"model_id": m["model_id"], "entity_id": e["id"], "trials": 4,
                          "mentions": max(0, min(4, 4 - i + (h(slug, i, j) % 2) - (1 if j > 3 else 0))), "mean_rank": 1.0 + i * 0.6, "cited": None})
    chain = [q[2]]
    while True:
        parent = next((c[1] for c in CATS if c[0] == chain[-1]), None)
        if not parent:
            break
        chain.append(parent)
    return {"question": {"id": "q-" + slug, "slug": slug, "text": q[1], "status": "active", "replaced_by": None, "region_id": None,
                         "intent": "best", "topic": "t", "categories": chain},
            "week_start": week, "methodology_version": "7.2", "models": MODELS,
            "responses": [{"model_id": m["model_id"], "measured_at": week + "T03:00:00+09:00", "week_start": week, "route": "direct",
                           "search_location": None, "response_text": "" if h(slug, m["model_id"], week) % 11 == 0 else answer_text(slug, m["model_id"], week),
                           "entities": [], "citations": [], "status": "empty" if h(slug, m["model_id"], week) % 11 == 0 else "ok"} for m in MODELS],
            "cells_4w": {"from_week": "2026-11-29", "to_week": WEEK, "cells": cells}, "entities": ents}


class FakeClient(GenRankClient):
    """fail: 'net' 네트워크 끊김, '500' 결과를 받을 때 서버 오류, 'flaky' 처음 두 번만 실패. quota: 하루 남은 양"""

    def __init__(self, cache, fail="", quota=1000, week=WEEK):
        super().__init__("grk_" + "시험", cache, tries=4)
        self.fail, self.quota, self.week, self.seen = fail, quota, week, {}

    def _wait_turn(self):
        pass

    def _sleep(self, seconds):
        pass

    def _request(self, path, params, extra_headers):
        self.seen[path] = self.seen.get(path, 0) + 1
        if self.fail == "net" or (self.fail == "flaky" and self.seen[path] <= 2):
            raise urllib.error.URLError("timed out")
        if self.fail == "500" and path == "/questions/results":
            return 500, {}, b'{"error":"x","code":"INTERNAL_ERROR"}'
        cost = len(params["slugs"].split(",")) if path == "/questions/results" else 1
        if cost > self.quota:
            return 429, {"Retry-After": "3600"}, b'{"error":"day used up","code":"QUOTA_EXCEEDED"}'
        self.quota -= cost
        return 200, {"ETag": f'"{h(path, json.dumps(params, sort_keys=True))}"', "X-RateLimit-Limit": "30",
                     "X-Quota-Remaining": str(self.quota)}, json.dumps(self.body(path, params), ensure_ascii=False).encode()

    def body(self, path, p):
        meta = {"generated_at": self.week, "methodology_version": "7.2", "language": "ko"}
        if path == "/runs":
            return {"meta": meta, "runs": [{"id": "r1", "week_start": "2026-12-13", "scope": "national", "language": "ko", "status": "completed", "questions_total": 6500},
                                           {"id": "r2", "week_start": self.week, "scope": "national", "language": "ko", "status": "completed", "questions_total": 6549},
                                           {"id": "r3", "week_start": "2027-12-26", "scope": "national", "language": "ko", "status": "running", "questions_total": 1}]}
        if path == "/models":
            return {"meta": meta, "models": MODELS}
        if path == "/categories":
            return {"meta": meta, "total": len(CATS), "categories": [
                {"key": k, "name_ko": n, "name_en": k, "level": lv, "parent_key": pk, "questions": 5, "brands": 9, "leaders": []} for k, pk, n, lv in CATS]}
        if path.startswith("/categories/") and path.endswith("/questions"):
            top = path.split("/")[2]
            rows = [q for q in QUESTIONS if q[2].startswith(top)]
            off, lim = int(p.get("offset", 0)), int(p.get("limit", 100))
            return {"meta": meta, "total": len(rows), "questions": [
                {"id": "q-" + s, "slug": s, "text": t, "intent": "best", "topic": "t", "region_id": None, "status": "active",
                 "rank": {"score": sc, "basis": "combined"}} for s, t, _c, sc in rows[off:off + lim]]}
        if path == "/questions/results":
            return {"meta": meta, "results": [result(s, self.week) for s in p["slugs"].split(",")], "missing": [], "unchanged": []}
        if path.startswith("/questions/") and path.endswith("/results"):
            return {"meta": meta, **result(path.split("/")[2], p.get("week", self.week))}
        raise AssertionError("모르는 경로 " + path)
