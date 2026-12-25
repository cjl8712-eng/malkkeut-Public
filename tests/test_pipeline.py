"""받기부터 정리까지, 실패하는 경우까지 가짜 API 로 돌려 본다."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import fake_api  # noqa: E402
import fetch_genrank  # noqa: E402
import normalize  # noqa: E402
import probe  # noqa: E402


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*a, **k)


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.out = os.path.join(self.dir, "snapshot.json")
        for m in (fetch_genrank, normalize):
            m.CACHE = os.path.join(self.dir, "cache")
            m.HISTORY = os.path.join(self.dir, "history")
        fetch_genrank.SNAPSHOT = self.out

    def tearDown(self):
        shutil.rmtree(self.dir)

    def client(self, **k):
        return fake_api.FakeClient(os.path.join(self.dir, "cache"), **k)

    def build(self):
        self.assertEqual(quiet(normalize.main, ["--out", self.out, "--fixture"]), 0)
        return self.read()

    def read(self):
        with open(self.out, encoding="utf-8") as f:
            return json.load(f)

    def test_full(self):
        self.assertEqual(quiet(fetch_genrank.main, [], self.client()), 0)
        s = self.build()
        q = s["questions"]["budget-friendly-toy-brands-ko"]
        self.assertEqual(q["cat"], "products-baby-toys")
        self.assertEqual(q["asks"][0]["word"], "gaseongbi")
        self.assertGreater(q["asks"][0]["total"], 12)              # 지난 3주까지 합쳐짐
        self.assertLessEqual(q["asks"][0]["total"], 24)
        self.assertNotIn("air-plain", s["questions"])              # 붙인 말이 없는 질문
        self.assertNotIn("suv-iphone", s["questions"])             # 아이폰은 아이가 아니다
        self.assertNotIn("card-gukmin", s["questions"])            # 국민카드는 국민템이 아니다
        self.assertNotIn("legal-trust", s["questions"])            # skip.json
        self.assertTrue(any({p["a"], p["b"]} == {"budget-friendly-toy-brands-ko", "toy-brands-trusted-parents-ko"} for p in s["pairs"]))
        m = q["asks"][0]["models"]
        self.assertTrue(m)                                           # AI별로도 나눠 센다
        self.assertEqual(sum(v[1] for v in m.values()), q["asks"][0]["total"])
        self.assertEqual(sum(v[0] for v in m.values()), q["asks"][0]["hits"])
        w = next(x for x in s["words"] if x["id"] == "gaseongbi")
        c = w["checks"][0]
        self.assertTrue(c["models"])
        self.assertEqual(sum(v[1] for v in c["models"].values()), c["total"])
        raw = json.dumps(s, ensure_ascii=False)
        self.assertNotIn("response_text", raw)
        self.assertNotIn("_history_models", raw)

    def test_second_run_asks_only_runs(self):
        quiet(fetch_genrank.main, [], self.client())
        c = self.client()
        self.assertEqual(quiet(fetch_genrank.main, [], c), 0)
        self.assertEqual(c.requests, 1)

    def test_network_down(self):
        self.assertEqual(quiet(fetch_genrank.main, [], self.client(fail="net")), 1)

    def test_flaky_network_recovers(self):
        self.assertEqual(quiet(fetch_genrank.main, ["--no-past"], self.client(fail="flaky")), 0)

    def test_server_error_keeps_last_week(self):
        quiet(fetch_genrank.main, [], self.client())
        before = self.build()
        self.assertEqual(quiet(fetch_genrank.main, [], self.client(fail="500", week="2026-12-27")), 1)
        self.assertEqual(quiet(normalize.main, ["--keep-old", "--out", self.out, "--fixture"]), 0)
        after = self.read()
        self.assertEqual(after["meta"]["week_start"], before["meta"]["week_start"])
        self.assertIn("받지 못해", after["meta"]["notice"])

    def test_quota_runs_out(self):
        c = self.client(quota=120)                                 # 결과까지는 되고 지난 주차에서 멈춘다
        self.assertEqual(quiet(fetch_genrank.main, [], c), 0)
        self.assertGreaterEqual(c.quota, 0)
        self.build()
        c = self.client(quota=900)                                 # 다음 날 이어서 받는다
        self.assertEqual(quiet(fetch_genrank.main, [], c), 0)
        self.assertGreater(self.build()["questions"]["phones-budget"]["asks"][0]["total"], 12)

    def test_probe(self):
        self.assertEqual(quiet(probe.main, self.client()), 0)

    def test_next_week_reuses_answers(self):
        self.assertEqual(quiet(fetch_genrank.main, [], self.client()), 0)
        c = self.client(week="2026-12-27")
        self.assertEqual(quiet(fetch_genrank.main, [], c), 0)
        self.assertEqual([p for p in c.seen if p.startswith("/questions/") and p != "/questions/results"], [])   # 지난 3주는 이미 있다
        q = self.build()["questions"]["phones-budget"]["asks"][0]
        self.assertEqual([w["week"] for w in q["weeks"]], ["2026-12-27", "2026-12-20", "2026-12-13", "2026-12-06"])

    def test_fresh_machine_counts_from_history(self):
        """원문 없이 저장소의 data/history 만 있어도 지난 3주를 이어 센다(GitHub Actions)."""
        self.assertEqual(quiet(fetch_genrank.main, [], self.client()), 0)
        self.assertEqual(quiet(normalize.main, ["--out", self.out]), 0)
        shutil.move(os.path.join(self.dir, "cache"), os.path.join(self.dir, "moved"))
        again = self.client()
        self.assertEqual(quiet(fetch_genrank.main, [], again), fetch_genrank.NOTHING_NEW)      # 같은 주면 1건만 쓴다
        self.assertEqual(again.requests, 1)
        first = {w["week"]: w for w in self.read()["questions"]["phones-budget"]["asks"][0]["weeks"]}
        shutil.rmtree(os.path.join(self.dir, "cache"))
        c = self.client(week="2026-12-27")
        self.assertEqual(quiet(fetch_genrank.main, [], c), 0)
        self.assertEqual([p for p in c.seen if p.startswith("/questions/") and p != "/questions/results"], [])
        self.assertEqual(quiet(normalize.main, ["--out", self.out]), 0)
        a = self.read()["questions"]["phones-budget"]["asks"][0]
        self.assertEqual(len(a["weeks"]), 4)
        self.assertEqual(a["weeks"][1], first["2026-12-20"])
        self.assertEqual(a["total"], sum(w["total"] for w in a["weeks"]))
        self.assertTrue(a["models"])                                 # 기록에서 이어 받은 AI별 수
        self.assertEqual(sum(v[1] for v in a["models"].values()), a["total"])

    def test_sunday_quota_is_refused(self):
        self.assertEqual(quiet(fetch_genrank.main, [], self.client(quota=50)), 1)


if __name__ == "__main__":
    unittest.main()
