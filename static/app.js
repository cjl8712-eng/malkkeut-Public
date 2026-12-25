/* 말끝 화면 동작. 외부 스크립트 없음. 적은 글과 붙여 넣은 답은 어디로도 보내지 않는다. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var BASE = window.__MK_BASE__ || "";    // 하위 경로(예: /malkkeut)에 올렸을 때 링크 앞에 붙인다
  var B = window.__MK__ || null;          // 첫 화면에 필요한 자료만 HTML 에 들어 있다
  var full = null, loading = null;        // 나머지는 /data/board.json
  var cur = null;                         // {slug, word, checks}
  var STAMP = { missed: "흘려들음", heard: "들었음", none: "답 없음" };

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function batchim(w) { var c = w.charCodeAt(w.length - 1); return c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 > 0; }
  function iga(w) { return w + (batchim(w) ? "이" : "가"); }
  function ro(w) { var c = w.charCodeAt(w.length - 1), j = (c - 0xac00) % 28; return w + (batchim(w) && j !== 8 ? "으로" : "로"); }

  /* ---------- 자료 ---------- */
  function load() {
    if (full) return Promise.resolve(full);
    if (loading) return loading;
    var stop = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (stop) stop.abort(); }, 15000);
    loading = fetch(BASE + "/data/board.json", stop ? { signal: stop.signal } : {})
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { clearTimeout(timer); full = d; return d; })
      .catch(function (e) { clearTimeout(timer); loading = null; throw e; });
    return loading;
  }
  function question(slug) { return (B && B.q[slug]) || (full && full.q[slug]) || null; }
  function check(id) { return (B && B.checks[id]) || (full && full.checks[id]) || null; }

  /* ---------- 문장 (scripts/views.py 와 같은 규칙) ---------- */
  function countLine(c, h, n) {
    var b = function (x) { return "<b>" + esc(x) + "</b>"; };
    if (!n) return "읽을 답이 없습니다.";
    if (!h) return b(c.yes) + "은 " + n + "개 가운데 " + b("하나도 없습니다") + ".";
    if (h === n) return "답 " + n + "개가 " + b("모두") + " " + esc(c.ask) + " 이야기를 담았습니다.";
    return b(c.yes) + "은 " + n + "개 가운데 " + b(h + "개") + "입니다.";
  }
  function askUrl(t) { return "https://chatgpt.com/?q=" + encodeURIComponent(t); }
  function fixHtml(text, tail, heard) {
    var whole = heard ? text : text + " " + tail;
    return '<p class="k">' + (heard ? "이 질문은 그대로 물어도 됩니다" : "이렇게 고쳐 물어보세요") + "</p>" +
      '<p class="fix__q">' + esc(text) + (heard ? "" : " <ins>" + esc(tail) + "</ins>") + "</p>" +
      '<div class="actions"><button type="button" class="btn btn--ink" data-copy="' + esc(whole) + '">' + (heard ? "질문 복사" : "고친 질문 복사") + "</button>" +
      '<a class="btn" data-ask-link href="' + esc(askUrl(whole)) + '" target="_blank" rel="noopener">ChatGPT에 묻기 ↗</a></div>';
  }

  /* ---------- 복사·공유 ---------- */
  function copy(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text).catch(function () { return oldCopy(text); });
    return oldCopy(text);
  }
  function oldCopy(text) {
    return new Promise(function (ok, no) {
      var t = document.createElement("textarea");
      t.value = text; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;opacity:0";
      document.body.appendChild(t); t.select(); t.setSelectionRange(0, text.length);
      var done = false;
      try { done = document.execCommand("copy"); } catch (e) { done = false; }
      t.remove();
      if (done) ok(); else no(new Error("copy"));
    });
  }
  function flash(btn, msg) {
    if (!btn.dataset.label) btn.dataset.label = btn.textContent;
    btn.textContent = msg;
    clearTimeout(btn._t);
    btn._t = setTimeout(function () { btn.textContent = btn.dataset.label; }, 2200);
    say(msg);
  }
  function say(msg) {
    var l = $("#live");
    if (!l) { l = document.createElement("div"); l.id = "live"; l.className = "skip"; l.setAttribute("aria-live", "polite"); document.body.appendChild(l); }
    l.textContent = msg;
  }

  /* ---------- 담아 두기 ---------- */
  var KEY = "malkkeut.saved";
  var memory = [];                        // 저장소가 막힌 브라우저에서는 이 화면에서만 기억한다
  function saved() { try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch (e) { return memory; } }
  function keep(list) { memory = list; try { localStorage.setItem(KEY, JSON.stringify(list)); return true; } catch (e) { return false; } }
  function week() { return (B && B.week) || (full && full.week) || ""; }
  function isSaved(slug) { return saved().some(function (x) { return x.s === slug; }); }
  function toggleSave(slug, btn) {
    var list = saved(), q = question(slug);
    if (isSaved(slug)) { keep(list.filter(function (x) { return x.s !== slug; })); btn.dataset.label = "다음 측정 때 다시 보기"; flash(btn, "뺐습니다"); }
    else if (q) {
      var a = q.a[0];
      list.unshift({ s: slug, t: q.t, w: week(), n: q.n, h: a.h, k: a.n });
      var ok = keep(list.slice(0, 30));
      btn.dataset.label = "담아 둠 · 빼기";
      flash(btn, ok ? "담았습니다" : "이 화면에서만 기억합니다");
    }
    drawSaved();
  }
  function paintSave() { $$("[data-save]").forEach(function (b) { b.textContent = b.dataset.label = isSaved(b.dataset.save) ? "담아 둠 · 빼기" : "다음 측정 때 다시 보기"; }); }
  function drawSaved() {
    var box = $("[data-saved-box]"), bar = $("#savedbar"), list = saved();
    if (!box) return;
    if (!box.dataset.empty) box.dataset.empty = box.innerHTML;
    if (!list.length) { box.innerHTML = box.dataset.empty; if (bar) bar.hidden = true; return; }
    if (!full) { box.innerHTML = '<p class="say">불러오는 중입니다.</p>'; return; }
    var changed = 0;
    var rows = list.map(function (x) {
      var q = question(x.s), note;
      if (!q) note = full ? "이번 측정에서 빠진 질문입니다." : "";
      else if (x.w === week()) note = esc(x.w) + "주에 담음. 가장 많이 나온 이름 <b>" + esc(x.n) + "</b>";
      else if (q.n !== x.n) { changed++; note = "가장 많이 나온 이름이 <s>" + esc(x.n) + "</s> <b>" + esc(q.n) + "</b>(으)로 바뀌었습니다."; }
      else if (q.a[0].h !== x.h || q.a[0].n !== x.k) { changed++; note = "이름은 그대로 <b>" + esc(q.n) + "</b>, " + esc(check(q.a[0].c).yes) + "은 " + x.k + "개 중 " + x.h + "개에서 " + q.a[0].n + "개 중 " + q.a[0].h + "개로 바뀌었습니다."; }
      else note = "지난번과 같습니다. <b>" + esc(q.n) + "</b>";
      return '<li class="row"><p class="row__q"><a href="' + (q ? q.u : "https://www.genrank.com/ko-kr/q/" + encodeURIComponent(x.s)) + '">' + esc(x.t) + '</a></p><p class="row__m">' + note + "</p></li>";
    });
    box.innerHTML = '<ol class="rows">' + rows.join("") + '</ol><p class="links"><button type="button" data-ics>다음 측정을 달력에 넣기</button><button type="button" data-clear>모두 빼기</button></p>';
    if (bar) { bar.hidden = !changed; bar.textContent = "담아 둔 질문 " + changed + "개의 답이 바뀌었습니다"; }
  }
  function ics() {
    var d = (B && B.next) || "";
    if (!d) return;
    var day = new Date(d + "T00:00:00Z"); day.setUTCDate(day.getUTCDate() + 1);     // 일요일에 재고 월요일에 갱신한다
    var ymd = day.toISOString().slice(0, 10).replace(/-/g, "");
    var body = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//malkkeut//ko", "BEGIN:VEVENT", "UID:malkkeut-" + ymd + "@malkkeut", "DTSTAMP:" + ymd + "T000000Z",
      "DTSTART:" + ymd + "T003000Z", "DTEND:" + ymd + "T004000Z", "SUMMARY:말끝에 담아 둔 질문 다시 보기", "URL:" + location.origin + BASE + "/#saved", "END:VEVENT", "END:VCALENDAR"].join("\r\n");
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([body], { type: "text/calendar" })); a.download = "malkkeut-" + ymd + ".ics"; a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }

  /* ---------- 첫 화면: 빈칸 두 개 ---------- */
  var board = $("[data-board]"), pick = $("#pick"), stateLine = $("[data-state]"), openWhich = "";
  function status(html) { stateLine.innerHTML = html; stateLine.hidden = !html; }
  function withBoard(next) {
    if (full) return next();
    var slow = setTimeout(function () { status("불러오는 중입니다."); }, 300);
    load().then(function () { clearTimeout(slow); status(""); next(); })
      .catch(function () { clearTimeout(slow); status('질문 목록을 불러오지 못했습니다. 연결을 확인한 뒤 다시 눌러 주세요. <button type="button" data-retry>다시 불러오기</button>'); $("[data-retry]").onclick = function () { withBoard(next); }; });
  }
  function savedFail() {
    var box = $("[data-saved-box]"), bar = $("#savedbar");
    if (!box) return;
    if (bar) bar.hidden = true;
    box.innerHTML = '<div class="empty empty--err" data-saved-fail><p class="empty__t">질문 목록을 불러오지 못했습니다.</p><p>담아 둔 질문의 변화를 확인하려면 목록이 필요합니다. 연결을 확인한 뒤 다시 불러와 주세요. 위의 답은 지금도 그대로 볼 수 있습니다.</p><div class="actions"><button type="button" class="btn" data-retry-board>다시 불러오기</button></div></div>';
    var b = $("[data-retry-board]", box);
    if (b) b.onclick = function () { load().then(drawSaved).catch(savedFail); };
  }
  function wordRow(id) { return full.words.filter(function (w) { return w.id === id; })[0]; }
  function closePick() { openWhich = ""; pick.hidden = true; $$("[data-open]").forEach(function (b) { b.setAttribute("aria-expanded", "false"); }); }
  function openPick(which) {
    if (openWhich === which) return closePick();
    withBoard(function () {
      openWhich = which;
      $$("[data-open]").forEach(function (b) { b.setAttribute("aria-expanded", String(b.dataset.open === which)); });
      var html;
      if (which === "word") {
        html = '<p class="k">무슨 말을 붙일까요</p><div class="chips">' + full.words.map(function (w) {
          return '<button type="button" class="chip" data-word="' + w.id + '" aria-pressed="' + (w.id === cur.word) + '">' + esc(w.label) + "</button>"; }).join("") + "</div>";
      } else {
        var w = wordRow(cur.word);
        html = '<p class="k">‘' + esc(w.label) + "’" + ro(w.label).slice(w.label.length) + ' 무엇을 물을까요</p><div class="chips">' + w.things.map(function (t) {
          return '<button type="button" class="chip" data-thing="' + esc(t[1]) + '" aria-pressed="' + (t[1] === cur.slug) + '">' + esc(t[0]) + "</button>"; }).join("") + "</div>" +
          (w.more ? '<p class="more"><a href="' + BASE + '/word/' + w.id + '/">나머지 ' + w.more + "개도 보기</a></p>" : "");
      }
      pick.innerHTML = html; pick.hidden = false;
      var on = $('[aria-pressed="true"]', pick) || $(".chip", pick);
      if (on) on.focus({ preventScroll: true });
    });
  }
  function choose(slug, word, was) {
    var q = question(slug), a = q.a.filter(function (x) { return x.w === word; })[0] || q.a[0], c = check(a.c);
    cur = { slug: slug, word: a.w, checks: [a.c] };
    $('[data-open="word"]').textContent = full.phrases[a.w][q.k] || full.labels[a.w];
    $('[data-open="thing"]').textContent = q.th || q.t;
    var old = was && question(was);
    var strike = old && old.n !== q.n ? "<s>" + esc(old.n) + "</s> " : "", line = q.o.length ? " · 그다음 " + q.o.slice(0, 2).map(function (x) { return esc(x[0]) + " " + x[1] + "개"; }).join(", ") : "";
    if (strike) {
      var p = paired(slug, was), l = full.labels[p[0] === was ? p[2] : p[3]];
      line = ' · <a href="' + BASE + '/pair/' + encodeURIComponent(p[0]) + "--" + encodeURIComponent(p[1]) + '/">‘' + esc(l) + "’" + ro(l).slice(l.length) + " 물으면 " + esc(old.n) + "</a>";
    }
    $('[data-slot="said"]').innerHTML = '<p class="k">AI가 가장 많이 댄 이름</p><p class="said__n' + (q.n.length > 10 ? " said__n--long" : "") + '">' + strike +
      '<a href="' + esc(q.nu) + '">' + esc(q.n) + '</a></p><p class="said__c">답 ' + q.tt + "개 가운데 " + q.m + "개" + line + "</p>";
    var v = $('[data-slot="verdict"]');
    v.className = "verdict verdict--" + a.s;
    v.innerHTML = '<span class="stamp">' + STAMP[a.s] + '</span><p class="verdict__t">' + countLine(c, a.h, a.n) + "</p>";
    $('[data-slot="fix"]').innerHTML = fixHtml(q.t, c.tail, a.s === "heard");
    var links = $('[data-slot="links"]'), sv = $("[data-save]", links), sh = $("[data-share]", links);
    sv.dataset.save = slug; sh.dataset.share = location.origin + q.u;
    sh.dataset.shareText = "‘" + full.labels[a.w] + "’ 붙여서 AI에게 물었더니: " + countLine(c, a.h, a.n).replace(/<[^>]+>/g, "");
    var lk = $("[data-lookup]", links); lk.hidden = !a.f;
    if (a.f) { lk.href = a.f[1]; lk.textContent = a.f[0] + " ↗"; }
    var ev = $('a[data-ev]', links); ev.setAttribute("href", q.u); ev.textContent = "답 " + a.n + "개의 근거";
    $('[data-slot="src"] a').setAttribute("href", q.g);
    paintSave(); resetPaste();
    board.classList.remove("is-new"); void board.offsetWidth; board.classList.add("is-new");
    try { history.replaceState(null, "", BASE + "/?q=" + encodeURIComponent(slug) + "&w=" + a.w); } catch (e) { /* 주소를 못 바꿔도 화면은 그대로 쓴다 */ }
  }
  function paired(a, b) { return full.pairs.filter(function (p) { return (p[0] === a && p[1] === b) || (p[0] === b && p[1] === a); })[0]; }
  if (board && B && B.home) {
    cur = { slug: B.home[0], word: B.home[1], checks: [(B.q[B.home[0]].a.filter(function (a) { return a.w === B.home[1]; })[0] || B.q[B.home[0]].a[0]).c] };
    $$("[data-open]").forEach(function (b) { b.addEventListener("click", function () { openPick(b.dataset.open); }); });
    pick.addEventListener("click", function (e) {
      var w = e.target.closest("[data-word]"), t = e.target.closest("[data-thing]"), before = cur.slug;
      if (w) {
        var row = wordRow(w.dataset.word), th = question(cur.slug).th;
        // 물건이 그대로면 그대로 두고, 그 말로 물은 적이 없으면 첫 물건으로 바꾼다
        var same = row.things.filter(function (x) { return paired(x[1], before); })[0] || row.things.filter(function (x) { return x[0] === th; })[0];
        var next = (same || row.things[0])[1];
        choose(next, w.dataset.word, paired(next, before) ? before : "");
      } else if (t) choose(t.dataset.thing, cur.word, paired(t.dataset.thing, before) ? before : "");
      else return;
      var back = $('[data-open="' + (w ? "word" : "thing") + '"]');
      closePick(); back.focus({ preventScroll: true });
      board.scrollIntoView({ block: "start" });
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && openWhich) { var b = $('[data-open="' + openWhich + '"]'); closePick(); b.focus(); } });
    var qs = new URLSearchParams(location.search), want = qs.get("q");
    if (want && want !== cur.slug) withBoard(function () { if (question(want)) choose(want, qs.get("w") || "", ""); });
    // 고르기 전에 미리 받아 두면 눌렀을 때 바로 열린다
    window.addEventListener("load", function () { setTimeout(function () { load().then(drawSaved).catch(savedFail); }, 400); });
  } else if (B && B.fixed) {
    cur = { slug: B.fixed, word: B.q[B.fixed].a[0].w, checks: [B.q[B.fixed].a[0].c] };
  }

  /* ---------- 내 질문 고치기 ---------- */
  var GO = /맛집|식당|카페|병원|의원|치과|한의원|약국|학원|유치원|어린이집|캠핑장|호텔|펜션|숙소|리조트|미용실|헤어샵|세차장|정비소|업체|센터|공방|스튜디오|예식장|여행지|가볼\s*만한|갈\s*만한|곳|데\s*(?:추천|있|어디)/;
  var mine = $("[data-mine]");
  function re(src) { try { return new RegExp(src); } catch (e) { return new RegExp(src.replace(/\(\?<![^)]*\)/g, "")); } }   // 옛 사파리는 뒤돌아보기를 모른다
  function fixMine(forced) {
    var out = $("[data-mine-out]"), text = $("#mine").value.replace(/\s+/g, " ").trim();
    if (!text) {
      out.innerHTML = '<div class="empty empty--soft"><p class="empty__t">질문이 비어 있습니다.</p><p>AI에게 물으려던 질문을 한 줄로 적어 주세요. 예: “가성비 좋은 김치냉장고 추천해 줘”</p></div>';
      $("#mine").focus(); return;
    }
    if (text.length < 4) { out.innerHTML = '<div class="empty empty--soft"><p class="empty__t">질문이 너무 짧습니다.</p><p>예: “가성비 좋은 김치냉장고 추천해 줘”처럼 무엇을 묻는지 함께 적어 주세요.</p></div>'; $("#mine").focus(); return; }
    out.innerHTML = '<p class="say">채점하는 중입니다.</p>';
    load().then(function (d) {
      var kind = GO.test(text) ? "go" : "buy", ids = forced ? [forced] : Object.keys(d.match).filter(function (k) { return re(d.match[k]).test(text); });
      var got = [];                         // 말이 여럿이면 두 가지까지만 붙인다. 더 길어지면 묻기 번거롭다
      ids.forEach(function (id) {
        var cid = d.wc[id][kind] || d.wc[id].buy || d.wc[id].go;
        if (cid && got.length < 2 && !got.some(function (g) { return g.c === cid; })) got.push({ w: id, c: cid });
      });
      if (!got.length) {
        out.innerHTML = '<div class="empty empty--soft"><p class="empty__t">붙일 말을 찾지 못했습니다.</p><p>어떤 점이 중요한지 하나만 골라 주시면 그 말로 점수를 매기고, 질문 끝에 붙일 한마디를 만들어 드립니다.</p></div><div class="chips">' + d.words.map(function (w) {
          return '<button type="button" class="chip" data-mine-word="' + w.id + '">' + esc(w.label) + "</button>"; }).join("") + "</div>";
        return;
      }
      cur = { slug: "", word: got[0].w, checks: got.map(function (g) { return g.c; }) }; resetPaste();
      var scores = got.map(function (g) {
        var n = d.ws[g.w + ":" + g.c], wq = d.wq && d.wq[g.w + ":" + g.c], l = d.labels[g.w], c = check(g.c);
        if (!n || !n[1]) return "";
        var score = Math.round(100 * n[0] / n[1]), low = score < 75;
        return '<div class="score ' + (low ? "score--missed" : "score--heard") + '">' +
          '<div class="score__head"><span class="score__k">‘' + esc(l) + "’" + ro(l).slice(l.length) + ' 물었을 때 이 말이 답에 담긴 비율</span><span class="stamp">' + (low ? "흘려들음" : "들었음") + "</span></div>" +
          '<p class="score__n"><b>' + score + '</b><small>점 / 100</small></p>' +
          '<span class="score__bar"><i style="width:' + score + '%"></i></span>' +
          '<p class="score__c">' + countLine(c, n[0], n[1]) + " " + (low ? "질문 끝에 한마디를 붙여 이 말을 답에 담으라고 분명히 요청할 수 있습니다." : "이 말은 그대로 물어도 대체로 답에 담겼습니다.") + "</p>" +
          '<p class="badge badge--ev">실측 근거 · GenRank.com ' + esc(d.week) + (d.week_start ? "(" + esc(d.week_start) + " 측정)" : "") + " · 질문 " + (wq ? wq[2] : 0) + "개 · 답 " + n[1] + '개 · <a href="' + BASE + "/word/" + g.w + '/">센 방법과 AI별 비율</a></p>' +
          "</div>";
      }).join("");
      out.innerHTML = scores + '<div class="fix">' + fixHtml(text, got.map(function (g) { return check(g.c).tail; }).join(" "), false) + "</div>";
    }).catch(function () {
      out.innerHTML = '<div class="empty empty--err"><p class="empty__t">자료를 불러오지 못했습니다.</p><p>연결을 확인한 뒤 다시 눌러 주세요.</p><div class="actions"><button type="button" class="btn" data-mine-retry>다시 하기</button></div></div>';
      var r = $("[data-mine-retry]", out); if (r) r.onclick = function () { fixMine(forced); };
    });
  }
  if (mine) {
    mine.addEventListener("submit", function (e) { e.preventDefault(); fixMine(""); });
    mine.addEventListener("click", function (e) { var w = e.target.closest("[data-mine-word]"); if (w) fixMine(w.dataset.mineWord); });
  }

  /* ---------- 찾기 ---------- */
  var searchForm = $("[data-search]"), searchIn = $("#search"), searchOut = $("[data-search-out]"), searchTimer;
  function emptySearch(msg, sub) {
    if (!searchOut) return;
    searchOut.innerHTML = '<div class="empty empty--soft"><p class="empty__t">' + esc(msg) + '</p><p>' + esc(sub) + '</p></div>';
  }
  function runSearch() {
    if (!searchOut || !searchIn) return;
    var q = searchIn.value.replace(/\s+/g, " ").trim();
    if (!q) { emptySearch("찾을 말이 비어 있습니다.", "질문·이름·붙이는 말 가운데 찾을 말을 넣어 주세요. 예: 공기청정기, 레고, 가성비"); searchIn.focus(); return; }
    searchOut.innerHTML = '<p class="say">찾는 중입니다.</p>';
    load().then(function (d) {
      var key = q.toLowerCase(), words = [], qs = [];
      (d.words || []).forEach(function (w) { if ((w.label + " " + (d.labels[w.id] || "")).toLowerCase().indexOf(key) >= 0) words.push(w); });
      Object.keys(d.q || {}).forEach(function (s) {
        var it = d.q[s]; if (!it) return;
        if ((it.t + " " + (it.th || "") + " " + (it.n || "")).toLowerCase().indexOf(key) >= 0) qs.push([s, it]);
      });
      qs.sort(function (a, b) {
        var pa = a[1].t.toLowerCase().indexOf(key), pb = b[1].t.toLowerCase().indexOf(key);
        return (pa < 0) - (pb < 0) || a[1].t.length - b[1].t.length;
      });
      if (!words.length && !qs.length) {
        if (!searchOut) return;
        var st = d.stats || {};
        searchOut.innerHTML = '<div class="empty"><p class="empty__t">‘' + esc(q) + '’에 맞는 결과가 없습니다.</p><p>이번 주 측정에 든 질문 ' + (st.questions || 0) + "개, 이름 " + (st.names || 0) + "개, 붙이는 말 " + (st.words || (d.words || []).length) + '개 가운데 없습니다. 비슷한 말로 다시 찾거나 붙이는 말 목록에서 골라 보세요.</p><div class="actions"><a class="btn" href="' + BASE + '/words/">붙이는 말 보기</a><a class="btn" href="' + BASE + '/heatmap/">누락률 히트맵</a></div></div>';
        return;
      }
      var html = '<p class="say">결과 ' + (words.length + qs.length) + '개를 찾았습니다.</p>';
      if (words.length) html += '<ul class="hits">' + words.map(function (w) {
        return '<li><a href="' + BASE + '/word/' + w.id + '/"><b>‘' + esc(w.label) + '’</b> <span>붙이는 말</span></a></li>';
      }).join("") + "</ul>";
      if (qs.length) html += '<ul class="hits">' + qs.slice(0, 8).map(function (x) {
        var it = x[1], a0 = (it.a || [])[0];
        return '<li><a href="' + esc(it.u || (BASE + "/q/" + encodeURIComponent(x[0]) + "/")) + '"><b>' + esc(it.t) + '</b><span>‘' + esc(a0 ? d.labels[a0.w] : "") + "’ · 가장 많이 나온 이름 " + esc(it.n) + "</span></a></li>";
      }).join("") + "</ul>" + (qs.length > 8 ? '<p class="say">질문이 더 있습니다. 첫 화면의 분야 목록에서 이어 볼 수 있습니다.</p>' : "");
      searchOut.innerHTML = html;
    }).catch(function () {
      if (!searchOut) return;
      searchOut.innerHTML = '<div class="empty empty--err"><p class="empty__t">검색 목록을 불러오지 못했습니다.</p><p>연결을 확인한 뒤 다시 눌러 주세요.</p><div class="actions"><button type="button" class="btn" data-search-retry>다시 찾기</button></div></div>';
      var r = $("[data-search-retry]", searchOut); if (r) r.onclick = runSearch;
    });
  }
  if (searchForm) {
    searchForm.addEventListener("submit", function (e) { e.preventDefault(); runSearch(); });
    searchIn.addEventListener("input", function () { clearTimeout(searchTimer); var v = searchIn.value.trim(); if (!v) { searchOut.innerHTML = ""; return; } searchTimer = setTimeout(runSearch, 260); });
  }

  /* ---------- 받은 답 검사 ---------- */
  var paste = $("[data-paste]"), box = $("#paste"), result = $("[data-paste-out]"), timer2;
  function askNow() { return cur && cur.slug ? question(cur.slug).a.filter(function (a) { return a.w === cur.word; })[0] : null; }
  function resetPaste() {
    if (!paste) return;
    var a = askNow();
    $("[data-paste-sample]").hidden = !(a && a.x);
    $("[data-paste-what]").textContent = cur.checks.map(function (c) { return check(c).ask; }).join(", ");
    if (box.value) test("");
  }
  var pasteHint = '<p class="say say--hint">AI가 준 답을 위 칸에 붙여 넣으면, 빠진 말과 이어 물을 말을 여기에서 보여 드립니다.</p>';
  function test(from) {
    var text = box.value.trim();
    if (!text) { result.innerHTML = pasteHint; return; }
    if (text.length < 15) { result.innerHTML = '<div class="empty empty--soft"><p class="empty__t">붙여 넣은 답이 너무 짧습니다.</p><p>AI가 준 답을 통째로 붙여 넣어 주세요. 답은 이 기기 밖으로 나가지 않습니다.</p></div>'; return; }
    var html = "", again = [];
    cur.checks.forEach(function (id) {
      var c = check(id), m = new RegExp(c.re).exec(text);
      if (m) {
        var a = Math.max(0, m.index - 28), end = m.index + m[0].length, z = Math.min(text.length, end + 28);
        html += '<div class="verdict verdict--heard"><span class="stamp">들었음</span><p class="verdict__t">답에 <b>' + esc(c.ask) + "</b>" + iga(c.ask).slice(-1) + " 들어 있습니다.</p></div>" +
          '<p class="found">' + (a ? "…" : "") + esc(text.slice(a, m.index)) + "<mark>" + esc(m[0]) + "</mark>" + esc(text.slice(end, z)) + (z < text.length ? "…" : "") + "</p>";
      } else {
        again.push(c.again);
        html += '<div class="verdict verdict--missed"><span class="stamp">흘려들음</span><p class="verdict__t">답에서 <b>' + esc(c.ask) + "</b>" + (batchim(c.ask) ? "을" : "를") + " 찾지 못했습니다.</p></div>";
      }
    });
    if (again.length) {
      html += '<div class="fix"><p class="k">이어서 이렇게 물어보세요</p><p class="fix__q"><ins>' + esc(again.join(" ")) + "</ins></p>" +
        '<div class="actions"><button type="button" class="btn btn--ink" data-copy="' + esc(again.join(" ")) + '">이어 물을 말 복사</button></div></div>';
    } else html += '<p class="say">적힌 내용이 맞는지는 파는 곳이나 공식 누리집에서 확인하세요.</p>';
    result.innerHTML = html + namesIn(text) + (from ? '<p class="say">' + esc(from) + "</p>" : "");
  }
  /* 내 답에 나온 이름을 GenRank.com 기록과 맞춰 본다. 많이 나온 이름이 빠졌으면 같이 견줘 달라고 이어 묻게 한다. */
  function namesIn(text) {
    var q = cur.slug && question(cur.slug); if (!q) return "";
    var squeeze = function (s) { return s.replace(/\([^)]*\)/g, "").replace(/\s+/g, "").toLowerCase(); }, t = squeeze(text), yes = [], no = [];
    [[q.n, q.m]].concat(q.o).forEach(function (x) { (t.indexOf(squeeze(x[0])) >= 0 ? yes : no).push(x); });
    if (!yes.length && !no.length) return "";
    var list = function (a) { return a.map(function (x) { return "<b>" + esc(x[0]) + "</b> " + x[1] + "개"; }).join(", "); };
    var ask = no.length ? no.slice(0, 3).map(function (x) { return x[0]; }).join(", ") + "도 넣어서 같이 견줘 줘." : "";
    return '<div class="names"><p class="k">GenRank.com에 기록된 답 ' + q.tt + "개와 견주면</p>" +
      (yes.length ? "<p>이 답에도 나온 이름: " + list(yes) + "</p>" : "<p>기록에서 많이 나온 이름이 이 답에는 하나도 없습니다.</p>") +
      (no.length ? "<p>이 답에는 없는 이름: " + list(no) + '</p><div class="actions"><button type="button" class="btn" data-copy="' + esc(ask) + '">빠진 이름도 물을 말 복사</button></div>' : "") + "</div>";
  }
  if (paste && cur) {
    box.addEventListener("input", function () { clearTimeout(timer2); timer2 = setTimeout(function () { test(""); }, 250); });
    $("[data-paste-sample]").addEventListener("click", function () {
      var a = askNow(); if (!a || !a.x) return;
      box.value = a.x; test(a.xm + " 답의 앞부분입니다. 출처: GenRank.com");
    });
    $("[data-paste-clip]").addEventListener("click", function (e) {
      var btn = e.currentTarget;
      if (!navigator.clipboard || !navigator.clipboard.readText) { box.focus(); return flash(btn, "칸을 길게 눌러 주세요"); }
      navigator.clipboard.readText().then(function (t) {
        if (!t) { result.innerHTML = '<div class="empty empty--soft"><p class="empty__t">복사한 글이 없습니다.</p><p>AI가 준 답을 길게 눌러 복사한 뒤 다시 눌러 주세요. 또는 답을 위 칸에 직접 붙여 넣으세요.</p></div>'; box.focus(); return; }
        box.value = t; test("");
      }).catch(function () { box.focus(); flash(btn, "칸을 길게 눌러 주세요"); });
    });
  }

  /* ---------- 어느 쪽에서나 듣는 단추 ---------- */
  document.addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return;
    if (b.dataset.copy) copy(b.dataset.copy).then(function () { flash(b, "복사했습니다"); }, function () { flash(b, "복사가 막혔습니다. 글을 길게 눌러 주세요"); });
    else if (b.dataset.save) toggleSave(b.dataset.save, b);
    else if (b.dataset.share) {
      var data = { title: "말끝", text: b.dataset.shareText, url: b.dataset.share };
      if (navigator.share) navigator.share(data).catch(function (err) { if (err && err.name !== "AbortError") copy(data.text + "\n" + data.url).then(function () { flash(b, "주소를 복사했습니다"); }); });
      else copy(data.text + "\n" + data.url).then(function () { flash(b, "주소를 복사했습니다"); }, function () { flash(b, "복사가 막혔습니다"); });
    } else if (b.hasAttribute("data-ics")) ics();
    else if (b.hasAttribute("data-clear")) { keep([]); paintSave(); drawSaved(); }
  });

  paintSave();
  drawSaved();
  if (location.hash === "#check" && box) box.focus({ preventScroll: true });
})();
