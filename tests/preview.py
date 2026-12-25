#!/usr/bin/env python3
"""키 없이 화면을 보는 시험용 빌드. 이름과 숫자는 지어낸 것이라 preview/ 에만 만들고 화면 위에 알림을 붙인다.

  python3 tests/preview.py        → preview/ 를 만든다
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "scripts")]
import build  # noqa: E402
import fake_api  # noqa: E402
import fetch_genrank  # noqa: E402
import normalize  # noqa: E402


def main():
    tmp = tempfile.mkdtemp()
    out = os.path.join(ROOT, "preview")
    try:
        fetch_genrank.CACHE = normalize.CACHE = os.path.join(tmp, "cache")
        fetch_genrank.HISTORY = os.path.join(tmp, "history")
        snap = os.path.join(tmp, "snapshot.json")
        fetch_genrank.SNAPSHOT = os.path.join(tmp, "none.json")     # 실제 자료(data/snapshot.json)와 견주지 않는다
        if fetch_genrank.main([], fake_api.FakeClient(fetch_genrank.CACHE)) or normalize.main(["--out", snap, "--fixture"]):
            return 1
        extra = ["--quick"] if "--quick" in sys.argv else []
        code = build.main(["--snapshot", snap, "--out", out, "--site-url", "http://localhost:8000"] + extra)
        shutil.copy(snap, os.path.join(out, "snapshot.json"))
        return code
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
