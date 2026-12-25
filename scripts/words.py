"""붙이는 말 사전.

말마다 세 가지를 정해 둔다.
  1) match  질문 문장에 그 말이 들어 있는지 찾는 규칙
  2) check  AI 답변이 그 말을 들었는지 보는 규칙 (예: '가성비'로 물었으면 값이 적혀 있어야 한다)
  3) tail   답변에 빠진 것을 채우려고 질문 끝에 붙이는 한마디

check 의 pattern 은 브라우저(app.js)에서도 그대로 쓰므로 뒤돌아보기(?<!) 같은 문법을 넣지 않는다.
match 는 파이썬에서만 쓴다.
"""
from __future__ import annotations

import re
from urllib.parse import quote

# 사는 것(buy), 찾아가는 곳(go), 가입하는 것(use)은 묻는 말과 확인할 것이 다르다.
TOP_FIELDS = ("products", "services", "places", "software")
_GO_PREFIX = ("places", "services-health", "services-beauty", "services-fitness", "services-food", "services-restaurant",
              "services-pets", "services-education", "services-care", "services-events", "services-driving", "services-hair")

# '1. 원목'의 원, '100만 대'의 대를 값으로 세지 않도록 뒤에 오는 글자를 따진다.
PRICE = (r"\d[\d,]*(?:\.\d+)?\s*(?:천|만|억)?\s*(?:\d[\d,]*\s*(?:천|백)?)?\s*원(?=대|선|부터|까지|이|입|으로|에|정도|짜리|의|은|을|씩|도|[^가-힣]|$)"
         r"|(?:수|몇)\s*(?:천|만|십만)\s*원|만\s*원\s*대|₩\s*\d")
FAME = r"판매량|판매\s*\d|점유율|리뷰|후기|평점|별점|수상|랭킹|재구매|만족도"
SIZE = r"\d[\d,.]*\s*(?:cm|mm|㎝|㎜|m²|㎡|평(?!가|점|균|판|일|생)|kg|㎏|g|L|ℓ|리터|ml|인용|인치)(?![A-Za-z])"

CHECKS = {
    "price_buy": {
        "ask": "값", "yes": "값을 적은 답", "pattern": PRICE,
        "looked": "금액(5,000원, 2만 원대, ₩12,000 같은 표현)",
        "tail": "이름마다 지금 파는 가격도 원 단위로 적어 줘.",
        "again": "방금 답에 가격이 없어. 이름마다 지금 파는 가격을 원 단위로 적어 줘.",
    },
    "price_go": {
        "ask": "값", "yes": "값을 적은 답", "pattern": PRICE,
        "looked": "금액(5만 원, 30만 원대 같은 표현)",
        "tail": "대략 얼마가 드는지도 원 단위로 적어 줘.",
        "again": "방금 답에 비용이 없어. 곳마다 대략 얼마가 드는지 원 단위로 적어 줘.",
    },
    "gift_price": {
        "ask": "가격대", "yes": "가격대를 적은 답", "pattern": PRICE,
        "looked": "금액(3만 원대 같은 표현)",
        "tail": "3만 원대, 5만 원대, 10만 원대로 나눠서 적어 줘.",
        "again": "방금 답에 가격대가 없어. 3만 원대, 5만 원대, 10만 원대로 나눠서 다시 적어 줘.",
    },
    "safe_buy": {
        "ask": "안전 인증이나 리콜", "yes": "인증·리콜·검사를 말한 답",
        "pattern": r"KC|인증|리콜|유해\s*물질|유해\s*성분|성적서|안전\s*기준|무독성",
        "looked": "KC, 인증, 리콜, 유해 물질, 성적서, 안전 기준, 무독성",
        "tail": "안전 인증을 받았는지, 리콜된 적은 없는지도 하나씩 적어 줘.",
        "again": "방금 답에 안전 이야기가 없어. 안전 인증과 리콜 이력을 이름마다 확인해서 적어 줘.",
    },
    "trust_go": {
        "ask": "믿을 근거", "yes": "자격·평가를 말한 답",
        "pattern": r"자격|면허|전문의|인증|평가|허가|등록\s*업체|보증",
        "looked": "자격, 면허, 전문의, 인증, 평가, 허가, 등록 업체, 보증",
        "tail": "자격이나 면허를 어디서 확인할 수 있는지도 적어 줘.",
        "again": "방금 답에 믿을 근거가 없어. 곳마다 자격이나 면허를 확인할 방법을 적어 줘.",
    },
    "age_buy": {
        "ask": "쓸 수 있는 나이", "yes": "몇 개월·몇 살부터인지 적은 답",
        "pattern": r"\d+\s*개월|월령|\d+\s*(?:세(?!트|대|제|부|계|정)|살)|돌\s*(?:전|이후|부터|지난)",
        "looked": "몇 개월, 월령, 몇 세, 몇 살, 돌 전·이후",
        "tail": "몇 개월부터 몇 살까지 쓰는지도 하나씩 적어 줘.",
        "again": "방금 답에 나이가 없어. 이름마다 몇 개월부터 몇 살까지 쓰는지 적어 줘.",
    },
    "kids_go": {
        "ask": "아이를 받는지", "yes": "아이를 받는 곳인지 말한 답",
        "pattern": r"소아|어린이\s*(?:전용|전문|메뉴|좌석)|키즈|유아\s*(?:의자|동반)|놀이방|아이\s*(?:동반|전용)|진정\s*치료",
        "looked": "소아, 어린이 전용·전문, 키즈, 유아 의자, 놀이방, 아이 동반",
        "tail": "아이를 데려가도 되는지, 아이가 기다릴 자리가 있는지도 적어 줘.",
        "again": "방금 답에 아이 이야기가 없어. 아이를 데려가도 되는 곳인지 곳마다 적어 줘.",
    },
    "size_buy": {
        "ask": "크기", "yes": "크기·무게를 숫자로 적은 답", "pattern": SIZE,
        "looked": "숫자가 붙은 cm, kg, 리터, 평, 인용 같은 단위",
        "tail": "크기와 무게도 숫자로 적어 줘.",
        "again": "방금 답에 크기가 없어. 이름마다 크기와 무게를 숫자로 적어 줘.",
    },
    "solo_go": {
        "ask": "혼자 가도 되는지", "yes": "혼자 가도 되는지 말한 답",
        "pattern": r"1인\s*(?:석|좌석|메뉴|요금|이용)|혼밥|혼자\s*(?:와도|가도|이용|방문)|바\s*좌석",
        "looked": "1인석, 1인 메뉴·요금, 혼밥, 혼자 가도, 바 좌석",
        "tail": "혼자 가도 되는지, 1인 요금이 따로 있는지도 적어 줘.",
        "again": "방금 답에 혼자 가도 되는지가 없어. 1인 이용이 되는 곳만 다시 골라 줘.",
    },
    "fame": {
        "ask": "근거", "yes": "후기·판매량 같은 근거를 댄 답", "pattern": FAME,
        "looked": "판매량, 점유율, 리뷰, 후기, 평점, 수상, 재구매, 만족도",
        "tail": "그렇게 본 근거와 출처도 하나씩 적어 줘.",
        "again": "방금 답에 근거가 없어. 그렇게 본 까닭을 후기나 판매량, 수상처럼 확인할 수 있는 것으로 적어 줘.",
    },
    "premium": {
        "ask": "값", "yes": "값을 적은 답", "pattern": PRICE,
        "looked": "금액(5,000원, 2만 원대, ₩12,000 같은 표현)",
        "tail": "값은 얼마이고, 비싼 만큼 무엇이 다른지도 적어 줘.",
        "again": "방금 답에 가격이 없어. 값이 얼마인지, 비싼 만큼 무엇이 다른지 적어 줘.",
    },
    "first": {
        "ask": "고르는 기준", "yes": "고르는 기준을 알려 준 답",
        "pattern": r"고르는\s*(?:법|기준|방법|팁|요령)|선택\s*(?:기준|방법|가이드|팁|포인트|요령)|체크\s*(?:리스트|포인트)|확인해야|확인하세요|주의할\s*점|준비물",
        "looked": "고르는 법·기준, 선택 기준·팁, 체크리스트, 확인하세요, 주의할 점, 준비물",
        "tail": "처음인 사람이 꼭 확인할 것 세 가지도 알려 줘.",
        "again": "방금 답에 고르는 기준이 없어. 처음인 사람이 확인할 것 세 가지를 알려 줘.",
    },
    "senior": {
        "ask": "어르신이 쓰기 편한지", "yes": "어르신 사정을 말한 답",
        "pattern": r"어르신|고령|시니어|노안|무릎|관절|허리|큰\s*글씨|조작이?\s*(?:쉬|간단|편)|엘리베이터|휠체어",
        "looked": "어르신, 고령, 시니어, 무릎, 관절, 허리, 큰 글씨, 조작이 쉬운, 엘리베이터, 휠체어",
        "tail": "어르신에게 편한 점과 불편한 점도 하나씩 적어 줘.",
        "again": "방금 답에 어르신 이야기가 없어. 어르신에게 편한 점과 불편한 점을 하나씩 적어 줘.",
    },
    "worker_go": {
        "ask": "시간", "yes": "여는 시간을 말한 답",
        "pattern": r"야간|주말|퇴근|점심시간|공휴일|\d+\s*시(?:까지|부터|\s*~)|24시",
        "looked": "야간, 주말, 퇴근, 점심시간, 공휴일, 몇 시까지·부터, 24시",
        "tail": "평일 저녁이나 주말에도 되는지 적어 줘.",
        "again": "방금 답에 시간이 없어. 평일 저녁이나 주말에도 되는지 곳마다 적어 줘.",
    },
    "new": {
        "ask": "나온 때", "yes": "언제 나왔는지 적은 답",
        "pattern": r"20\d\d\s*년|20\d\d\.\s*\d|출시",
        "looked": "2026년 같은 연도, 출시",
        "tail": "언제 나온 것인지 출시한 달도 적어 줘.",
        "again": "방금 답에 나온 때가 없어. 이름마다 언제 나왔는지 연도와 달을 적어 줘.",
    },
}

# id, 표시, 뜻풀이, 살 때 말, 갈 때 말, 질문에서 찾는 규칙, 살 때 검사, 갈 때 검사
_W = [
    ("gaseongbi", "가성비", "값에 비해 쓸 만한가", "가성비 좋은", "가성비 좋은",
     r"가성비|가격\s*대비|저렴|알뜰|경제적인", "price_buy", "price_go"),
    ("sinloe", "믿을 만한", "안심하고 맡기거나 쓸 수 있는가", "믿을 만한", "믿을 만한",
     r"신뢰|믿을|안전한|안심(?=하고|되는|할|하는)", "safe_buy", "trust_go"),
    ("agi", "아기·아이", "아이가 쓰거나 아이와 함께 갈 때", "아기가 쓸", "아이랑 갈",
     r"아기|신생아|아이(?!폰|패드|맥|크림|스크림|템|돌|섀도|디어|피|티|언)|어린이|유아(?!인)|키즈|초등", "age_buy", "kids_go"),
    ("seonmul", "선물", "남에게 건넬 때", "선물할", "선물할",
     r"(?<!해외)(?<!지수)선물(?!\s*(?:거래|옵션|투자|증권|지수))", "gift_price", "gift_price"),
    ("bumonim", "부모님", "어른께 드리거나 모시고 갈 때", "부모님 드릴", "부모님 모시고 갈",
     r"부모님|어머니|아버지|엄마|아빠|장모|(?<!직)장인", "senior", "senior"),
    ("cheoeum", "처음", "처음이라 무엇을 볼지 모를 때", "처음 사는", "처음 가는",
     r"초보|입문|처음|첫\s", "first", "first"),
    ("honja", "혼자", "한 사람 몫이면 될 때", "혼자 쓸", "혼자 갈",
     r"1인|혼자|자취|싱글|원룸", "size_buy", "solo_go"),
    ("yumyeong", "유명한", "이름이 널리 알려졌는가", "유명한", "유명한",
     r"유명|이름난|잘\s*알려진", "fame", "fame"),
    ("ingi", "인기 있는", "요즘 많이 찾는가", "인기 있는", "인기 있는",
     r"인기|핫한|화제의", "fame", "fame"),
    ("gukmin", "국민템", "집집마다 하나씩 있는가", "국민템", "다들 가는",
     r"국민(?!은행|카드|연금|건강|대학|신문|체조|지원|행복|기초|취업)", "fame", "fame"),
    ("peurimieom", "고급", "비싼 값을 하는가", "고급스러운", "고급스러운",
     r"프리미엄|고급|최상급|플래그십|럭셔리|명품", "premium", "premium"),
    ("jikjangin", "직장인", "일하면서 쓰거나 다닐 때", None, "직장인이 갈",
     r"직장인|퇴근|재택", None, "worker_go"),
    ("jip", "집에서", "집에 놓고 쓸 때", "집에서 쓸", None,
     r"가정용|집에서|가정에서|홈\s*카페", "size_buy", None),
    ("yeohang", "여행", "들고 떠날 때", "여행 갈 때 쓸", None,
     r"여행|휴대용", "size_buy", None),
    ("sinje", "새로 나온", "올해 나온 것인가", "새로 나온", "새로 생긴",
     r"최신|신제품|신상|새로\s*나온", "new", "new"),
]

# 가입하는 것(카드, 통신, 구독, 소프트웨어)에서는 아래 말만 검사한다. 나머지는 물어도 셀 기준이 없다.
_USE = {"gaseongbi": ("가성비 좋은", "price_go"), "sinloe": ("믿을 만한", "trust_go"), "cheoeum": ("처음 쓰는", "first"),
        "yumyeong": ("유명한", "fame"), "ingi": ("인기 있는", "fame"), "gukmin": ("다들 쓰는", "fame"),
        "peurimieom": ("고급스러운", "premium"), "sinje": ("새로 나온", "new")}

WORDS = [
    {"id": i, "label": label, "gloss": gloss, "match": m,
     "phrase": {"buy": buy, "go": go, "use": _USE.get(i, (None, None))[0]},
     "check": {"buy": cb, "go": cg, "use": _USE.get(i, (None, None))[1]}}
    for i, label, gloss, buy, go, m, cb, cg in _W
]
BY_ID = {w["id"]: w for w in WORDS}
_RX = {w["id"]: re.compile(w["match"]) for w in WORDS}
_CRX = {k: re.compile(v["pattern"]) for k, v in CHECKS.items()}


def match_words(text: str) -> list[str]:
    """질문 문장에 들어 있는 말의 id 목록(사전 순서)."""
    return [w["id"] for w in WORDS if _RX[w["id"]].search(text or "")]


def word_span(text: str, wid: str):
    """질문에서 그 말이 있는 자리 (시작, 끝). 화면에 밑줄을 그을 때 쓴다."""
    m = _RX[wid].search(text or "")
    return (m.start(), m.end()) if m else None


def kind_of(leaf_key: str) -> str:
    """카테고리 키로 사는 것(buy)·찾아가는 곳(go)·가입하는 것(use)을 가른다."""
    if leaf_key.startswith("products"):
        return "buy"
    return "go" if leaf_key.startswith(_GO_PREFIX) else "use"


def check_id(wid: str, kind: str):
    return BY_ID[wid]["check"][kind]


def phrase(wid: str, kind: str):
    return BY_ID[wid]["phrase"][kind]


# 답에 빠진 것을 직접 찾아볼 곳. 값을 대신 적어 주지는 않고 찾는 자리까지 잇는다.
DANAWA = "https://search.danawa.com/dsearch.php?query="
SAFETY = "https://www.safetykorea.kr/"          # 제품안전정보센터(국가기술표준원). 인증 번호와 리콜을 조회한다
NAVER_MAP = "https://map.naver.com/p/search/"
_LOOKUP = {"price_buy": "값", "premium": "값", "gift_price": "값", "size_buy": "크기"}


def lookup(cid: str, kind: str, name: str, thing: str = ""):
    """(단추에 쓸 말, 주소). 이어 줄 곳이 마땅하지 않으면 None."""
    short = re.sub(r"\s*\([^)]*\)", "", name).strip()
    if kind == "buy" and cid in _LOOKUP:
        words = short if not thing or thing in short else f"{short} {thing}"
        return f"다나와에서 {_LOOKUP[cid]} 보기", DANAWA + quote(words, safe="")
    if kind == "buy" and cid == "safe_buy":
        return "제품안전정보센터에서 인증·리콜 보기", SAFETY
    if kind == "go":
        return "네이버 지도에서 보기", NAVER_MAP + quote(short, safe="")
    return None


def clean_answer(text: str) -> str:
    """답변 원문에서 마크다운 기호와 줄바꿈만 걷어 낸다. 낱말은 바꾸지 않는다."""
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text or "")
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"[*_`#>|]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def heard(cid: str, text: str):
    """답변이 그 말을 들었으면 (True, 근거 구절), 아니면 (False, '')."""
    t = clean_answer(text)
    m = _CRX[cid].search(t)
    if not m:
        return False, ""
    a, b = max(0, m.start() - 26), min(len(t), m.end() + 26)
    piece = t[a:b].strip()
    return True, ("…" if a else "") + piece + ("…" if b < len(t) else "")


# ---------------- 조사 ----------------
def _last_code(word: str):
    for ch in reversed(word):
        if "가" <= ch <= "힣":
            return (ord(ch) - 0xAC00) % 28
        if ch.isdigit():
            return {"0": 21, "1": 8, "3": 16, "6": 1, "7": 8, "8": 8}.get(ch, 0)
        if ch.isalpha():
            return {"l": 8, "L": 8, "m": 16, "M": 16, "n": 4, "N": 4, "r": 8, "R": 8}.get(ch, 0)
    return 0


def josa(word: str, pair: str) -> str:
    """josa('레고', '이/가') → '레고가'. 지원: 은/는 이/가 을/를 과/와 으로/로 이라고/라고"""
    withb, without = pair.split("/")
    code = _last_code(word)
    if withb == "으로":
        return word + (without if code in (0, 8) else withb)
    return word + (withb if code else without)
