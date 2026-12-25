#!/usr/bin/env python3
"""GenRank.com API v2 를 읽는 부분. 표준 라이브러리만 쓴다.

- 키는 환경변수 GENRANK_API_KEY 에서만 읽고 파일, 로그, 화면 어디에도 적지 않는다.
- 분당 한도는 응답 헤더 X-RateLimit-Limit 에 맞추고, 하루에 남은 양은 X-Quota-Remaining 으로 본다.
- ETag 를 보내 바뀌지 않은 응답은 저장본을 쓴다.
- 429, 5xx, 네트워크 끊김, 시간 초과는 기다렸다가 다시 부른다. 하루 한도를 다 쓴 429 는 바로 멈춘다.
"""
from __future__ import annotations

import http.client
import json
import os
import shutil
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.genrank.com/api/v2"
USER_AGENT = "malkkeut/2.0 (GenRank contest 2027; weekly static build)"
NETWORK_ERRORS = (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, http.client.HTTPException)


class GenRankError(RuntimeError):
    def __init__(self, status, code, message):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


class GenRankClient:
    def __init__(self, api_key: str, cache_root: str, min_interval: float = 2.2, tries: int = 5):
        if not api_key or not api_key.startswith("grk_"):
            raise GenRankError(401, "UNAUTHORIZED", "GENRANK_API_KEY 가 없거나 grk_ 로 시작하지 않습니다.")
        self._key = api_key
        self.root = cache_root
        os.makedirs(self.root, exist_ok=True)
        self.min_interval = min_interval
        self.tries = tries
        self._last_call = 0.0
        self.requests = 0
        self.quota_left = None  # 오늘 남은 양(헤더가 없으면 None)
        self.etag_path = os.path.join(self.root, "etags.json")
        try:
            with open(self.etag_path, encoding="utf-8") as f:
                self.etags = json.load(f)
        except (OSError, ValueError):
            self.etags = {}

    # ---- 안쪽 ----
    def _wait_turn(self):
        wait = self.min_interval - (time.time() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.time()

    def _sleep(self, seconds: float):
        time.sleep(seconds)

    def _request(self, path: str, params: dict, extra_headers: dict):
        url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
        headers = {"Authorization": f"Bearer {self._key}", "User-Agent": USER_AGENT, "Accept": "application/json"}
        headers.update(extra_headers or {})
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, dict(r.headers.items()), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers.items()), e.read()

    @staticmethod
    def _err(body: bytes):
        try:
            j = json.loads(body.decode("utf-8", "replace"))
            return j.get("code", ""), j.get("error", "")
        except ValueError:
            return "", body.decode("utf-8", "replace")[:200]

    def _read_headers(self, headers: dict):
        low = {k.lower(): v for k, v in headers.items()}
        try:
            per_min = int(low.get("x-ratelimit-limit", "0"))
            if per_min > 0:
                self.min_interval = 60.0 / per_min + 0.15
        except ValueError:
            pass
        try:
            self.quota_left = int(low["x-quota-remaining"])
        except (KeyError, ValueError):
            pass
        return low

    # ---- 바깥 ----
    def get(self, path: str, params: dict, save_to: str) -> dict:
        """GET 해서 본문을 save_to 에 저장하고 돌려준다."""
        q = {"language": "ko", **(params or {})}
        req_key = path + "?" + urllib.parse.urlencode(sorted(q.items()))
        ent = self.etags.get(req_key) or {}
        have_old = bool(ent.get("etag") and ent.get("last_file") and os.path.exists(ent["last_file"]))
        extra = {"If-None-Match": ent["etag"]} if have_old else {}
        last = GenRankError(503, "UNAVAILABLE", f"응답을 받지 못했습니다: {path}")

        for attempt in range(self.tries):
            self._wait_turn()
            try:
                status, headers, body = self._request(path, q, extra)
            except NETWORK_ERRORS as e:
                last = GenRankError(0, "NETWORK", f"{type(e).__name__}: {e}")
                sys.stderr.write(f"  [네트워크] {path} 다시 시도 {attempt + 1}/{self.tries}\n")
                self._sleep(min(4 * (attempt + 1), 20))
                continue
            self.requests += 1
            low = self._read_headers(headers)
            if status == 200:
                try:
                    data = json.loads(body.decode("utf-8"))
                except ValueError:
                    last = GenRankError(200, "BAD_JSON", f"JSON 이 아닌 응답: {path}")
                    self._sleep(3)
                    continue
                os.makedirs(os.path.dirname(save_to), exist_ok=True)
                with open(save_to, "wb") as f:
                    f.write(body)
                self.etags[req_key] = {"etag": low.get("etag"), "last_file": os.path.abspath(save_to)}
                self._save_etags()
                return data
            if status == 304 and have_old:
                os.makedirs(os.path.dirname(save_to), exist_ok=True)
                if os.path.abspath(ent["last_file"]) != os.path.abspath(save_to):
                    shutil.copyfile(ent["last_file"], save_to)
                self.etags[req_key] = {"etag": ent["etag"], "last_file": os.path.abspath(save_to)}
                self._save_etags()
                with open(save_to, encoding="utf-8") as f:
                    return json.load(f)
            code, msg = self._err(body)
            last = GenRankError(status, code, msg)
            if code == "QUOTA_EXCEEDED":
                self.quota_left = 0
                raise last
            if status == 429 or status >= 500:
                try:
                    wait = float(low.get("retry-after", ""))
                except ValueError:
                    wait = 5.0 * (attempt + 1)
                sys.stderr.write(f"  [{status} {code}] {wait:.0f}초 뒤 다시 시도 {attempt + 1}/{self.tries} ({path})\n")
                self._sleep(min(wait + 0.5, 90))
                continue
            raise last
        raise last

    def _save_etags(self):
        try:
            with open(self.etag_path, "w", encoding="utf-8") as f:
                json.dump(self.etags, f)
        except OSError:
            pass
