"""붙이는 말 찾기, 답변 검사, 묶기 규칙 시험. 실행: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import groups as G  # noqa: E402
import words as W  # noqa: E402


class Words(unittest.TestCase):
    def test_match(self):
        cases = {
            "직장인 사무실 커피머신 추천": ["jikjangin"], "장인어른 선물 추천해 줘": ["seonmul", "bumonim"],
            "아이폰 케이스 추천해 줘": [], "아이크림 추천해 줘": [], "아이스크림 브랜드 추천": [], "아이 충치 치료 잘하는 치과 추천": ["agi"],
            "국민은행 적금 어때": [], "KB국민카드 추천": [], "아기 국민 장난감 뭐 있어?": ["agi", "gukmin"],
            "한우 안심 맛집": [], "안심하고 쓸 물티슈": ["sinloe"], "해외선물 증권사 추천": [], "캠핑 텐트 추천해 줘": [], "출장 세차 업체": [],
            "어린이날 선물로 인기 있는 장난감 추천해 줘": ["agi", "seonmul", "ingi"], "부모들이 가장 신뢰하는 장난감 브랜드는?": ["sinloe"],
        }
        for text, want in cases.items():
            self.assertEqual(sorted(W.match_words(text)), sorted(want), text)

    def test_heard(self):
        cases = [
            ("price_buy", "가격은 12,900원입니다", True), ("price_buy", "2~3만 원대", True), ("price_buy", "₩9,900", True), ("price_buy", "1만 2천원 정도", True),
            ("price_buy", "1. 원목 블록 2. 원형 퍼즐", False), ("price_buy", "누적 100만 대 판매", False), ("price_buy", "가격은 매장마다 다릅니다", False),
            ("size_buy", "6평형", True), ("size_buy", "무게 1.2kg", True), ("size_buy", "5 평가가 좋고", False), ("size_buy", "5G 모델", False),
            ("age_buy", "6개월부터", True), ("age_buy", "3세 이상", True), ("age_buy", "3세트 구성", False), ("age_buy", "2세대 모델", False),
            ("safe_buy", "KC 인증을 받은", True), ("safe_buy", "튼튼하고 예쁩니다", False), ("worker_go", "저녁 8시까지", True), ("new", "2026년형", True),
        ]
        for cid, text, want in cases:
            self.assertEqual(W.heard(cid, text)[0], want, (cid, text))

    def test_patterns_run_in_browser(self):
        for cid, c in W.CHECKS.items():
            self.assertNotIn("(?<", c["pattern"], cid)

    def test_josa(self):
        self.assertEqual(W.josa("레고", "이/가"), "레고가")
        self.assertEqual(W.josa("다이소", "으로/로"), "다이소로")
        self.assertEqual(W.josa("선물", "으로/로"), "선물로")
        self.assertEqual(W.josa("유명한", "으로/로"), "유명한으로")


class Groups(unittest.TestCase):
    def test_thing(self):
        cases = {"가성비 좋은 SUV는?": "SUV", "초보 라이더에게 좋은 오토바이는?": "오토바이", "가성비 좋은 스킨케어 제품은?": "스킨케어",
                 "원목 장난감 유명한 브랜드 추천해 줘": "원목 장난감", "부모들이 가장 신뢰하는 장난감 브랜드는?": "장난감", "가성비 좋은 장난감 브랜드는?": "장난감",
                 "부모님 선물로 인기 있는 브랜드 추천해 줘": "", "임플란트로 유명한 치과 브랜드 어디야?": "임플란트 치과", "가성비 좋은 강아지 배변패드 추천해 줘": "강아지 배변패드"}
        for text, want in cases.items():
            self.assertEqual(G.thing_of(text), want, text)

    def test_family(self):
        self.assertTrue(G.same_family("레고", "레고 듀플로 (LEGO Duplo)"))
        self.assertFalse(G.same_family("레고", "다이소"))


if __name__ == "__main__":
    unittest.main()
