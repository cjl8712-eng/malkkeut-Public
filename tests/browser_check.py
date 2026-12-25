#!/usr/bin/env python3
"""브라우저로 단추를 하나씩 눌러 본다. (pip install playwright && playwright install chromium)

  python3 tests/browser_check.py                      # preview/ 를 띄워서 확인
  python3 tests/browser_check.py --dist               # dist/ 를 띄워서 확인
  python3 tests/browser_check.py --url https://주소    # 올린 사이트를 확인
"""
import argparse
import functools
import http.server
import os
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = []


def ok(name, cond, note=""):
    print(("  맞음  " if cond else "  틀림  ") + name + (f" ({note})" if note else ""))
    if not cond:
        bad.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="")
    ap.add_argument("--dist", action="store_true")
    args = ap.parse_args()
    url = args.url.rstrip("/")
    if not url:
        folder = os.path.join(ROOT, "dist" if args.dist else "preview")
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{s.server_port}"
    with sync_playwright() as p:
        b = p.chromium.launch()
        c = b.new_context(viewport={"width": 375, "height": 812}, permissions=["clipboard-read", "clipboard-write"])
        g = c.new_page()
        errs = []
        g.on("pageerror", lambda e: errs.append(str(e)))
        clip = lambda pg: pg.evaluate("navigator.clipboard.readText()")  # noqa: E731

        print("첫 화면")
        g.goto(url + "/")
        g.wait_for_timeout(1200)
        box = g.locator('[data-slot="fix"] .btn--ink').bounding_box()
        ok("375×812 첫 화면 안에 복사 단추가 있다", box["y"] + box["height"] <= 812, f"아래 끝 {box['y'] + box['height']:.0f}px")
        ok("가로로 넘치지 않는다", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        g.click('[data-slot="fix"] [data-copy]')
        g.wait_for_timeout(200)
        ok("고친 질문이 복사된다", clip(g) == " ".join(g.inner_text(".fix__q").split()), clip(g)[:40])
        first = g.inner_text('[data-slot="said"]')
        g.click('[data-open="word"]')
        g.wait_for_selector("[data-word]")
        g.screenshot(path="/tmp/pick_word.png")
        words = g.locator("[data-word]").count()
        ok("붙일 말을 고를 수 있다", words >= 5, f"{words}개")
        g.locator('[data-word][aria-pressed="false"]').first.click()
        g.wait_for_timeout(900)
        ok("말을 바꾸면 답이 바뀐다", g.inner_text('[data-slot="said"]') != first)
        ok("빈칸 두 개가 채워져 있다", all(x.strip() for x in g.locator("[data-open]").all_inner_texts()), " / ".join(g.locator("[data-open]").all_inner_texts()))
        g.click('[data-open="thing"]')
        g.wait_for_selector("[data-thing]")
        g.locator("[data-thing]").last.click()
        g.wait_for_timeout(900)
        want = g.locator('[data-slot="links"] a[data-ev]').get_attribute("href")
        ok("물건을 바꾸면 자세히 볼 주소도 바뀐다", "/q/" in want, want)
        g.goto(url + "/")
        g.wait_for_timeout(900)
        look = g.locator("[data-lookup]")
        if look.is_visible():
            ok("빠진 것을 찾아볼 곳으로 잇는다", look.get_attribute("href").startswith("https://"), look.inner_text() + " " + look.get_attribute("href"))
        g.goto(url + "/?q=" + want.split("/q/")[1].strip("/"))
        g.wait_for_timeout(1200)
        ok("고른 질문이 주소에 남는다", "?q=" in g.url)
        g.reload()
        g.wait_for_timeout(1200)
        ok("그 주소를 다시 열면 같은 질문이 나온다", g.locator('[data-slot="links"] a[data-ev]').get_attribute("href") == want)

        print("담아 두기")
        g.click('[data-slot="links"] [data-save]')
        g.wait_for_timeout(200)
        ok("담은 질문이 아래 목록에 나온다", g.locator("[data-saved-box] .row").count() == 1)
        g.evaluate("""()=>{const l=JSON.parse(localStorage.getItem('malkkeut.saved'));l[0].w='2026-51';l[0].n='다른 이름';localStorage.setItem('malkkeut.saved',JSON.stringify(l))}""")
        g.goto(url + "/")
        g.wait_for_timeout(1500)
        ok("지난주와 이름이 다르면 맨 위에 알린다", g.locator("#savedbar").is_visible(), g.locator("#savedbar").inner_text())
        with g.expect_download() as d:
            g.click("[data-ics]")
        ok("달력 파일을 받는다", d.value.suggested_filename.endswith(".ics"), d.value.suggested_filename)
        g.click("[data-clear]")
        ok("모두 뺄 수 있다", g.locator("[data-saved-box] .row").count() == 0)

        print("내 질문 고치기")
        g.fill("#mine", "강동구 가성비 좋은 아기 침대 추천해 줘")
        g.press("#mine", "Enter")
        g.wait_for_selector("[data-mine-out] ins")
        t = g.inner_text("[data-mine-out] ins")
        ok("말 두 개를 찾아 한마디씩 붙인다", "원 단위" in t and "개월" in t, t)
        ok("질문 점수와 실측 근거를 보여 준다", g.locator("[data-mine-out] .score").count() >= 1 and "실측 근거" in g.inner_text("[data-mine-out]"), g.inner_text("[data-mine-out] .score")[:60].replace("\n", " "))
        g.screenshot(path="/tmp/mine.png")
        g.fill("#mine", "")
        g.press("#mine", "Enter")
        g.wait_for_timeout(200)
        ok("빈 질문에는 안내를 보여 준다", "비어 있습니다" in g.inner_text("[data-mine-out]"))
        g.fill("#mine", "김치냉장고 추천해 줘")
        g.press("#mine", "Enter")
        g.wait_for_selector("[data-mine-word]")
        g.locator("[data-mine-word]").first.click()
        g.wait_for_selector("[data-mine-out] ins")
        ok("붙인 말이 없으면 골라서 붙인다", True)

        print("받은 답 검사")
        g.goto(url + "/")
        g.wait_for_timeout(900)
        g.fill("#paste", "레모버를 추천합니다. 튼튼하고 색이 예쁩니다. 오래 쓰는 분이 많습니다.")
        g.wait_for_timeout(500)
        ok("빠진 것을 짚고 이어 물을 말을 준다", g.locator("[data-paste-out] .verdict--missed").count() == 1 and g.locator("[data-paste-out] .fix [data-copy]").count() == 1)
        name = g.inner_text(".said__n a")
        g.fill("#paste", f"저는 {name} 제품을 추천합니다. 튼튼하고 색이 예쁩니다.")
        g.wait_for_timeout(500)
        ok("답에 나온 이름을 기록과 견준다", name in g.inner_text("[data-paste-out] .names"), g.inner_text("[data-paste-out] .names").replace("\n", " ")[:90])
        g.locator("[data-paste]").screenshot(path="/tmp/paste.png")
        what = g.inner_text("[data-paste-what]")
        if what == "값":
            g.fill("#paste", "레모버를 추천합니다. 지금 12,900원에 팝니다. 1. 원목이라 튼튼합니다.")
            g.wait_for_timeout(500)
            ok("값이 있으면 그 자리를 보여 준다", g.inner_text("[data-paste-out] mark") == "12,900원", g.inner_text("[data-paste-out] .found"))
        g.fill("#paste", "")
        s = g.locator("[data-paste-sample]")
        if s.is_visible():
            s.click()
            ok("기록된 답으로 해 보면 결과가 나온다", g.locator("[data-paste-out] .verdict").count() >= 1)
        g.fill("#paste", "<img src=x onerror=alert(1)> 이런 답은 어떨까요 5,000원")
        g.wait_for_timeout(500)
        ok("붙여 넣은 글이 화면 코드로 바뀌지 않는다", g.locator("[data-paste-out] img").count() == 0)

        print("질문 쪽")
        g.goto(url + want)
        g.wait_for_timeout(500)
        g.evaluate("navigator.clipboard.writeText('EMPTY')")
        g.click(".fix [data-copy]")
        g.wait_for_timeout(200)
        ok("복사 단추가 움직인다", clip(g) != "EMPTY")
        g.click("[data-save]")
        ok("담기 단추가 움직인다", g.evaluate("JSON.parse(localStorage.getItem('malkkeut.saved')).length") == 1)
        g.fill("#paste", "아무 이야기나 적은 답입니다. 별다른 내용이 없습니다.")
        g.wait_for_timeout(500)
        ok("여기서도 답을 검사한다", g.locator("[data-paste-out] .verdict").count() == 1)

        print("찾기와 빈 결과")
        g.goto(url + "/")
        g.wait_for_timeout(900)
        g.fill("#search", "공기청정기")
        g.press("#search", "Enter")
        g.wait_for_selector("[data-search-out] .hits")
        ok("질문·이름으로 찾는다", g.locator("[data-search-out] .hits li").count() >= 1, g.inner_text("[data-search-out] .say"))
        g.fill("#search", "없는말검색zz")
        g.press("#search", "Enter")
        g.wait_for_selector("[data-search-out] .empty")
        ok("결과가 없으면 안내를 보여 준다", "없습니다" in g.inner_text("[data-search-out] .empty"), g.inner_text("[data-search-out] .empty__t"))
        g.fill("#search", "")
        g.press("#search", "Enter")
        g.wait_for_timeout(200)
        ok("빈 검색에 안내를 보여 준다", "비어 있습니다" in g.inner_text("[data-search-out]"))

        print("빈 붙여넣기")
        g.fill("#paste", "")
        g.wait_for_timeout(200)
        ok("빈 붙여넣기 칸에는 안내가 남는다", "붙여 넣으면" in g.inner_text("[data-paste-out]"))
        g.fill("#paste", "짧음")
        g.wait_for_timeout(500)
        ok("짧은 답에는 안내를 보여 준다", "너무 짧습니다" in g.inner_text("[data-paste-out]"))
        g.fill("#paste", "")

        print("AI별 누락률 히트맵")
        g.goto(url + "/heatmap/")
        g.wait_for_timeout(500)
        cells = g.locator(".hm__c").count()
        ok("말별 AI별 칸이 모두 있다", cells >= 30, f"{cells}칸")
        ok("히트맵 셀에 들은 비율이 적혀 있다", "%" in g.locator(".hm__c").first.inner_text() or g.locator(".hm__c").first.inner_text().strip("–").isdigit())
        ok("히트맵이 가로로 넘치지 않는다", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        ok("AI별 비교 카드를 보여 준다", g.locator(".gapcard").count() >= 1 and g.locator(".cols-rank li").count() >= 5)
        g.screenshot(path="/tmp/heatmap.png", full_page=True)

        print("느리거나 끊겼을 때")
        g2 = c.new_page()
        g2.route("**/data/board.json", lambda r: r.abort())
        g2.goto(url + "/")
        g2.wait_for_timeout(700)
        ok("목록을 못 받아도 첫 답은 보인다", g2.locator(".said__n").is_visible())
        g2.click('[data-open="word"]')
        g2.wait_for_selector("[data-retry]")
        g2.unroute("**/data/board.json")
        g2.click("[data-retry]")
        g2.wait_for_selector("[data-word]")
        ok("다시 불러오기를 누르면 이어진다", True)
        g4 = c.new_page()
        g4.route("**/data/board.json", lambda r: r.abort())
        g4.goto(url + "/")
        g4.wait_for_timeout(1200)
        ok("담아 둔 질문 칸에도 불러오기 실패를 알린다", g4.locator("[data-saved-fail]").count() == 1 and "불러오지 못했습니다" in g4.inner_text("[data-saved-fail]"))
        g4.unroute("**/data/board.json")
        g4.locator("[data-retry-board]").click()
        g4.wait_for_timeout(1000)
        ok("다시 불러오면 담아 둔 질문 칸이 돌아온다", g4.locator("[data-saved-fail]").count() == 0)
        g4.close()

        print("자바스크립트 없이")
        c3 = b.new_context(viewport={"width": 375, "height": 812}, java_script_enabled=False)
        g3 = c3.new_page()
        g3.goto(url + "/")
        ok("이름과 고친 질문이 그대로 보인다", g3.locator(".said__n").is_visible() and g3.locator(".fix__q").first.is_visible())
        ok("화면 오류가 없다", not errs, "; ".join(errs[:2]))
        b.close()
    print(f"\n{'모두 맞음' if not bad else '틀린 것: ' + ', '.join(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
