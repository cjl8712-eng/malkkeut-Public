"""물건이 같은 질문끼리 묶는다.

'가성비 좋은 장난감 브랜드는?'과 '부모들이 가장 신뢰하는 장난감 브랜드는?'은 붙인 말만 다르고
묻는 물건(장난감)이 같다. '원목 장난감 유명한 브랜드 추천해 줘'는 물건이 다르다.
붙인 말의 영향을 보려면 앞의 둘만 견줘야 한다.

방법: 질문에서 붙인 말과 '추천해 줘' 같은 말을 걷어 내고 남은 낱말 묶음(핵심)이 똑같을 때만 한 묶음이다.
엄격하게 잡아서, 애매하면 묶지 않는다.
"""
from __future__ import annotations

import re

import words as W

FILLER = set("""
추천 추천해 추천해줘 추천좀 추천해주세요 추천할 줘 좀 주세요 해줘 알려줘 알려 말해줘 골라줘 비교 비교해줘 순위 종류 리스트
좋은 좋아 좋을까 좋나 좋은지 좋기 괜찮은 괜찮아 맛있는 브랜드 제품 상품 모델 곳 데 거 것 게 걸 뭐 뭐가 뭘 뭐야 뭔가 무엇 무엇인가 무엇이 어디 어디가 어디야 어디서
어떤 어떤게 어느 있는 있어 있나 있을까 있는데 하는 할만한 할 만한 만하 가장 제일 요즘 올해 잘 잘하는 잘하기 하기 보기 보는 진료 전문 전문으로 경험 사야 해 하나 사 사는 살 때 쓰기 쓰는 쓸 쓰면 둘 갈 가는 가기 드릴 모시고
싶은데 찾고 많이 많은 사람 사람들 위한 용도 중 중에 중에서 국내 한국 우리나라 기준 업체 회사 일상 일상에서 전반적인 전반적으로 대표 대표적인 및 그리고
""".split())

# '초보 라이더에게', '부모들이'처럼 누가 쓰는지를 말하는 낱말은 물건이 아니다.
_AUDIENCE = re.compile(r"(에게|한테|들이|들은|들에게|께)$")
# 이/가/과/로는 '고양이', '피부과'처럼 이름의 끝일 때가 많아 떼지 않는다.
_PARTICLE = re.compile(r"(으로는|에서는|으로|에서|인가요|은|는|을|를)$")
_PHRASES = [r"1인\s*가구", r"가격\s*대비", r"잘\s*알려진", r"홈\s*카페", r"새로\s*나온", r"어린이날|크리스마스|생일|돌잔치|집들이|명절", r"추천해\s*줘"]


def core_list(text: str) -> list[str]:
    """질문에서 물건을 가리키는 낱말만 나온 순서대로 남긴다."""
    t = re.sub(r"[?!.,'\"“”‘’()~·]", " ", text or "")
    # '임플란트로 유명한'의 '로'는 물건 이름이 아니다.
    t = re.sub(r"(\S+?)(?:으)?로\s+(유명|인기|이름난)", r"\1 \2", t)
    for p in _PHRASES:
        t = re.sub(r"(?:" + p + r")\S*", " ", t)
    out = []
    for tok in t.split():
        if tok in FILLER or W.match_words(tok) or _AUDIENCE.search(tok):
            continue
        base = _PARTICLE.sub("", tok) if len(tok) > 2 else tok
        if base and base not in FILLER and base not in out:
            out.append(base)
    return out


def core_key(text: str) -> tuple[str, ...]:
    return tuple(sorted(core_list(text)))


def thing_of(text: str) -> str:
    """빈칸 문장에 넣을 물건 이름. 너무 길거나 남는 낱말이 없으면 빈 문자열."""
    core = core_list(text)
    name = " ".join(core)
    return name if core and len(core) <= 3 and len(name) <= 13 else ""


def family(name: str) -> str:
    """같은 회사 이름인지 볼 때 쓰는 앞 낱말. '레고 듀플로 (LEGO Duplo)' → '레고'"""
    n = re.sub(r"\(.*?\)", " ", name or "").strip()
    first = n.split()[0] if n.split() else n
    return first.lower() if len(first) >= 2 else n.lower().replace(" ", "")


def same_family(a: str, b: str, extra: list[list[str]] | None = None) -> bool:
    if family(a) == family(b):
        return True
    return any(a in row and b in row for row in (extra or []))
