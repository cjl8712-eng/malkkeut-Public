#!/usr/bin/env bash
# bash build.sh             GenRank.com 에서 받아 dist/ 를 만든다 (.env.local 에 GENRANK_API_KEY, SITE_URL)
# bash build.sh --offline   받지 않고 저장해 둔 data/snapshot.json 으로 다시 만든다
# bash build.sh --preview   키 없이 시험용 자료로 preview/ 를 만든다 (제출·공개하지 않는다)
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if [ -f .env.local ]; then set -a; . ./.env.local; set +a; fi

case "${1:-}" in
  --preview)
    "$PY" tests/preview.py
    "$PY" scripts/verify.py --preview
    exit 0 ;;
  --offline) ;;
  "")
    if [ -z "${GENRANK_API_KEY:-}" ]; then
      echo "GENRANK_API_KEY 가 없습니다. .env.example 을 .env.local 로 복사해 키를 넣어 주세요." >&2
      echo "받지 않고 다시 만들려면: bash build.sh --offline" >&2
      exit 1
    fi
    # 받지 못해도 사이트가 내려가지 않게, 지난 자료에 알림을 붙여 만든다.
    code=0; "$PY" scripts/fetch_genrank.py || code=$?
    case $code in
      0) "$PY" scripts/normalize.py ;;
      3) "$PY" scripts/normalize.py --fresh ;;   # 새 측정이 없다. 있는 자료로 다시 만든다
      *) "$PY" scripts/normalize.py --keep-old ;;
    esac ;;
  *) sed -n '2,4p' "$0"; exit 1 ;;
esac
"$PY" scripts/build.py
"$PY" scripts/verify.py
