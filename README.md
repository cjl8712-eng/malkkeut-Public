# 말끝

AI가 흘려듣는 말을 찾아 질문을 고쳐 드립니다.

‘가성비 좋은 장난감’을 물었는데 값이 하나도 없는 답을 받을 때가 있습니다. 말끝은 [GenRank.com](https://www.genrank.com/ko-kr)이 매주 AI 서비스 여섯 곳에 물어 기록한 답을 읽고, 질문에 붙인 말이 답에 담겼는지 셉니다. 빠진 것이 있으면 질문 끝에 붙일 한마디를 알려 줍니다.

출처: GenRank.com. AI 답변에 이름이 나온 횟수를 센 것이며 품질이나 판매 순위가 아닙니다.

## 무엇을 할 수 있나

- 첫 화면의 빈칸 두 개를 바꿔 고친 질문을 얻고, 복사하거나 ChatGPT에 바로 묻기
- **AI별 누락률 히트맵** (`/heatmap/`): AI 6곳 × 붙이는 말 15개마다 답에 그 말이 담긴 비율을 한 표로 보고, 같은 질문에도 AI마다 얼마나 다른지 비교 카드로 보기
- **질문 점수 진단기**: 내 질문을 넣으면 붙인 말을 찾아 GenRank.com 실측 비율로 점수를 매기고(실측 근거 배지 포함), 고친 질문을 원클릭으로 복사
- 받은 답을 붙여 넣어 빠진 것과 빠진 이름을 찾고, 이어 물을 말 얻기 (답은 기기 밖으로 나가지 않습니다). 빈 칸·짧은 답·목록 로딩 실패에는 안내 화면을 보여 줍니다
- 질문·이름·붙이는 말 찾기 (결과가 없으면 빈 결과 안내)
- 같은 물건을 다른 말로 물었을 때 이름이 어떻게 바뀌는지 보기
- 질문을 담아 두고 다음 측정 뒤 바뀐 것 보기

## 실행

Python 3.10 이상이 필요합니다.

```bash
pip install -r requirements.txt

# 키 없이 화면만 보기. 지어낸 이름과 숫자로 preview/ 를 만듭니다
bash build.sh --preview
python3 -m http.server 8000 --directory preview

# 실제 자료로 만들기
cp .env.example .env.local      # GENRANK_API_KEY, SITE_URL, REPO_URL 을 적습니다
python3 scripts/probe.py        # 키와 응답 모양 확인 (한도 7건)
bash build.sh                   # 받기 → 정리 → 만들기 → 점검. 처음에는 20분쯤 걸립니다
python3 -m http.server 8000 --directory dist
```

`dist/` 는 정적 파일이라 어디에나 올릴 수 있습니다. `SITE_URL` 에 하위 경로가 들어 있으면(예: `https://cjl8712-eng.github.io/malkkeut-Public`) 그 경로를 링크 앞에 붙여 만듭니다. GitHub Pages 는 main 브랜치의 `docs/`(dist 복사본)를 올립니다. Vercel은 저장소를 연결하면 `vercel.json` 대로 `dist/` 를 그대로 올립니다.

## 쓴 GenRank.com API 경로

모두 `https://www.genrank.com/api/v2` 아래이고 `language=ko` 를 붙입니다. 부르는 곳은 `scripts/fetch_genrank.py` 입니다.

| 경로 | 쓰는 곳 |
|---|---|
| `/runs` | 측정이 끝난 가장 최근 주를 찾습니다. 새 주가 없으면 여기서 끝납니다 |
| `/models` | AI 서비스 이름 |
| `/categories` | 분야 이름과 위아래 |
| `/categories/{key}/questions` | 질문 문장과 점수. 여기서 ‘가성비’ 같은 말이 든 질문을 고릅니다 |
| `/questions/results` | 고른 질문의 이번 주 답과 4주 동안 이름이 나온 횟수 |
| `/questions/{slug}/results?week=` | 지난 3주 답 |

받은 응답은 `data/cache/{주}/` 에 저장하고 같은 주에는 다시 받지 않습니다. 주마다 센 수는 `data/history/` 에 남겨, 다음 주에는 새 주만 받고 지난 3주는 이어서 셉니다. 하루 한도가 40건 남으면 멈추고 다음 날 이어서 받습니다.

## 세는 법

1. `scripts/words.py` 에 붙이는 말과, 그 말이 바라는 것을 찾는 규칙을 적어 두었습니다. 예를 들어 ‘가성비’는 답에 금액이 있어야 합니다.
2. `scripts/normalize.py` 가 답을 하나씩 읽어 규칙에 맞는 답을 셉니다. 75% 이상이면 ‘들었음’, 아니면 ‘흘려들음’입니다.
3. 가장 많이 나온 이름은 4주 동안의 횟수를 모두 더해 고릅니다. GenRank.com 순위는 가중치를 둔 점수라 순서가 다를 수 있습니다.
4. 같은 답을 AI 서비스별로도 나눠 셉니다(`models`). 히트맵과 말 쪽의 ‘AI별로 보면’이 이 값을 씁니다. 2026-11-29·12-06 주에는 측정 대상이 8곳이어서, 표에는 현재 패널 6곳만 담습니다.
5. 물건이 같고 붙인 말만 다른 두 질문만 짝으로 견줍니다(`scripts/groups.py`).

낱말로 찾기 때문에 “가격은 부담 없는 편”처럼 숫자 없이 말한 답은 값이 없는 답으로 셉니다. 자세한 내용과 한계는 사이트의 ‘세는 법’에 있습니다.

## 파일

```
scripts/   genrank_client  요청 간격, 재시도, ETag, 한도
           fetch_genrank   받기
           probe           키를 넣고 처음 한 번 확인
           words, groups   말 사전, 같은 물건 찾기
           normalize       세기 → data/snapshot.json
           views, build    문장과 쪽 만들기 → dist/
           fonts, og       글꼴 줄이기, 공유 그림
           verify          올리기 전 점검
           review          규칙이 맞는지 사람이 답 30개를 읽어 보는 쪽
           demo            실제 사이트를 눌러 보는 시연 영상
           submission      제출 글
templates/ static/         화면
tests/                     규칙 시험, 가짜 API로 하는 받기 시험, 브라우저 시험
```

```bash
python3 -m unittest discover -s tests       # 네트워크 없이
python3 tests/browser_check.py              # Playwright 필요. --url 로 올린 사이트도 확인
```

## 갱신과 오류

- `.github/workflows/weekly.yml` 이 월요일 아침에 새 측정을 받아 `dist/` 를 다시 만들고 커밋합니다. 저장소 Secrets 에 `GENRANK_API_KEY`, Variables 에 `SITE_URL` 을 넣어 두면 됩니다.
- 받지 못하면 지난 자료로 만들고 화면 위에 알립니다. 사이트가 내려가지 않습니다.
- 브라우저에서 목록을 못 불러오면 다시 불러오기 단추가 나옵니다.

## 키

키는 `.env.local` 과 GitHub Secrets 에만 둡니다. 브라우저로 보내지 않습니다. `scripts/verify.py` 가 저장소와 `dist/` 에 키로 보이는 글자가 있으면 멈춥니다.

## 도움받은 것과 라이선스

- 코드와 문구 대부분을 AI 도구 Claude와 Pickle로 썼습니다. 만든 사람은 주제를 고르고, 결과를 보며 고칠 곳을 정했습니다.
- 코드는 MIT, 글꼴(나눔명조, Noto Sans KR)은 SIL Open Font License 1.1 입니다.
- 자료는 GenRank.com API v2 에서 받았습니다. 지수 전체를 싣지 않고 고른 질문의 센 결과와 짧은 구절만 싣습니다.
