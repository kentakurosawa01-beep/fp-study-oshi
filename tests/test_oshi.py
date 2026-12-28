"""推し活モードの動作テスト（開発用）。準備は test_app.py と同じ。

実行: venv/bin/python tests/test_oshi.py [android|iphone] [スクリーンショットの保存先]
"""
import functools, http.server, json, re, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ONLY = sys.argv[1] if len(sys.argv) > 1 else None
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
CATS = ['life', 'risk', 'finance', 'tax', 'estate', 'inherit']
QS = {q['id']: q for c in CATS for q in json.loads((ROOT / f'data/{c}.json').read_text('utf-8'))}
BY_TEXT = {q['question'].replace('\n', ''): q for q in QS.values()}
KEY, SET, DAY = 'fp-study-v1', 'fp-study-oshi-v1', 'fp-study-oshi-day-v1'

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/{ROOT.name}/'

def run(browser, name, opts):
    ctx = browser.new_context(locale='ja-JP', **opts)
    ctx.route(re.compile('youtube'), lambda r: r.fulfill(body='<p>video</p>', content_type='text/html'))
    ctx.set_default_timeout(6000); page = ctx.new_page()
    problems, external, sent = [], [], []
    page.on('pageerror', lambda e: problems.append(str(e)))
    page.on('console', lambda m: problems.append(m.text) if 'oshi' in m.text and 'blocked' not in m.text else None)
    page.on('request', lambda r: (None if r.url.startswith((URL, 'blob:', 'about:')) else external.append(r.url), sent.append(r.url) if r.method != 'GET' else None))
    page.on('dialog', lambda d: d.accept())
    get = lambda k: json.loads(page.evaluate('k => localStorage.getItem(k)', k) or 'null')
    put = lambda k, v: page.evaluate('v => localStorage.setItem(v[0], v[1])', [k, json.dumps(v)])
    text = lambda s: page.locator(s).first.text_content()
    row = lambda t: page.get_by_role('button', name=t)
    def home(): page.goto('about:blank'); page.goto(URL); page.wait_for_selector('#done')
    def shot(n):
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'横スクロール {n}'
        if SHOTS: page.screenshot(path=str(SHOTS / f'oshi-{name}-{n}.png'), full_page=True)
    def answer(ok):
        q = BY_TEXT[page.locator('.stem').text_content().replace('\n', '')]
        page.locator('.choice').nth(q['answer'] - 1 if ok else q['answer'] % 4).click()
    def drill(n, ok):  # n問だけ答えて終了する
        row('ランダム演習').click()
        for i in range(n):
            answer(ok)
            if i < n - 1: page.click('#next')
    history = lambda ids: {'answers': {i: {'n': 1, 'c': 1, 'last': True} for i in ids}, 'exams': [], 'exam': None}

    # 初めて開いた端末では、何も操作しなくても推し活が表示される
    home(); page.wait_for_selector('#oshi-top iframe'); page.wait_for_selector('#news')
    assert get(SET) is None and page.get_by_label('推し活モード').is_checked()
    put(SET, {'on': False}); page.goto('about:blank'); external.clear()

    # OFF：推し活の要素も外部通信もない
    home(); old = history(list(QS)[:43]); old['exams'] = [{'at': 1, 'ids': [], 'picks': [], 'score': {}, 'correct': 40, 'total': 60, 'pass': True}]
    put(KEY, old); home(); switch = page.get_by_label('推し活モード')
    assert text('#done') == '43 / 120問' and not switch.is_checked()
    assert page.locator('#oshi-top, #news, .cheer, iframe').count() == 0 and row('公式情報').count() == 0
    drill(1, True); page.click('#next'); home()
    assert get(DAY) is None and get(SET) == {'on': False} and not external, 'OFFなのに動いている'
    put(KEY, old); shot('0-off')

    # スイッチ1つで全部が有効になる。入力欄や設定画面はない
    home(); switch.check(); page.wait_for_selector('#oshi-top iframe'); page.wait_for_selector('#news')
    assert get(SET)['on'] is True and get(KEY) == old and page.evaluate('document.body.className') == 'oshi'
    assert page.locator('input, textarea').count() == 1 and page.locator('#news li').count() == 3
    assert 'ご本人の発言ではありません' in text('#oshi-top') and 'あと5問' in text('#today') and page.locator('#made').count() == 0
    page.goto(URL + '#settings'); page.wait_for_selector('#done')
    home(); assert switch.is_checked() and text('#done') == '43 / 120問'; page.wait_for_selector('#news'); shot('1-home')

    # 推し活ページ：ニュース・おすすめ・ショート・新着・公式情報がすぐ見られる
    row('推し活 最新ニュース').click(); page.wait_for_selector('#links')
    news = json.loads((ROOT / 'data/oshi-news.json').read_text('utf-8'))['items']
    first = page.locator('#news a').first
    assert first.get_attribute('href') == news[0]['url'] and all(t in first.text_content() for t in (news[0]['title'], news[0]['date'].replace('-', '.'), news[0]['source']))
    srcs = page.locator('iframe').evaluate_all('l => l.map(f => f.src)')
    assert len(set(srcs)) == 3 and all(u.startswith('https://www.youtube-nocookie.com/embed/') for u in srcs) and page.locator('.player.short').count() == 1
    links = page.locator('main a').evaluate_all('l => l.map(a => [a.href, a.target, a.rel])')
    assert len(links) > 15 and all(h.startswith('https://') and t == '_blank' and 'noopener' in r for h, t, r in links)
    assert page.locator('.lock').count() == 1; shot('2-oshi')

    # ご褒美：全問不正解でも開く。学習中は1行の案内だけ
    home(); drill(4, False); assert page.locator('#hint').count() == 0
    page.click('#next'); answer(False)
    assert page.locator('#hint').count() == 1 and page.locator('.cheer, iframe').count() == 0; shot('3-study')
    home(); page.wait_for_selector('[data-reward=short] .player.short'); assert '今日 5問' in text('#today')
    home(); assert page.locator('.reward').count() == 0, '同じご褒美が何度も出る'
    drill(10, False); page.click('#next'); page.wait_for_selector('[data-reward=video] iframe')
    assert page.locator('[data-reward]').evaluate_all('l => l.map(e => e.dataset.reward)') == ['m50', 'video']; shot('4-done')
    home(); drill(5, True); home(); assert page.locator('[data-reward=extra]').count() == 1
    row('推し活ページへ').click(); page.wait_for_selector('#videos'); assert page.locator('.lock').count() == 0 and page.locator('#videos li').count() == 18
    page.locator('#videos button').nth(1).click(); assert page.locator('#videos iframe').count() == 1
    page.locator('#videos button').nth(1).click(); assert page.locator('#videos iframe').count() == 0

    # 日付が変わると今日の数は0に戻る
    d = get(DAY); d['date'] = '2020-1-1'; put(DAY, d); home(); assert '今日 0問' in text('#today')

    # 累計100問・全120問の達成画面
    ids = list(QS); s = history([]); s['answers'] = {i: {'n': 1, 'c': 0, 'last': False} for i in ids[:99]}; put(KEY, s); home()
    drill(1, False); home(); row('達成画面を見る').click()
    assert text('.party .big') == '100問' and '累計100問達成' in text('.cheer'); shot('5-party')
    put(KEY, history(ids[:-1])); home(); row('相続・事業承継').click(); answer(False); home()
    row('達成画面を見る').click(); assert text('.party .big') == '120問'

    # 模試：合格のお祝いと、不合格でも前向きな言葉。後から見返すときは出ない
    for right, passed in ((36, True), (35, False)):
        home(); row('学科模擬試験').click(); page.click('#begin')
        s = get(KEY); s['exam']['picks'] = [QS[i]['answer'] if n < right else QS[i]['answer'] % 4 + 1 for n, i in enumerate(s['exam']['ids'])]
        page.goto('about:blank'); page.goto(URL + 'style.css'); put(KEY, s); page.goto(URL + '#exam'); page.wait_for_selector('#list')
        page.click('#list'); page.click('#finish'); page.wait_for_selector('#pass')
        assert (page.locator('[data-reward=pass]').count() == 1) == passed and text('#score') == f'{right} / 60問 正解' and page.locator('.cheer').count() >= 1
        page.locator('#review button').first.click(); page.go_back(); page.wait_for_selector('#pass'); assert page.locator('.cheer').count() == 0

    # 取得に失敗しても学習できる
    page.route('**/oshi*.json', lambda r: r.abort()); home(); row('推し活 最新ニュース').click(); page.get_by_text('ニュースを取得できませんでした').wait_for()
    home(); drill(1, True); assert '正解です' in text('#verdict')
    page.route('**/oshi.js', lambda r: r.abort()); home(); drill(1, True); assert '正解です' in text('#verdict')
    page.unroute('**/oshi.js'); page.unroute('**/oshi*.json')

    # 旧版の設定（名前・メッセージ・写真・変更したご褒美）を引き継ぐ。写真は外せる
    put(SET, {'on': True, 'name': '$&<i>', 'artist': '別の人', 'footer': '1行目\n2行目', 'rewards': {'photo': {'n': 2, 'on': False}}})
    page.evaluate("""async () => {
      const c = document.createElement('canvas'); c.width = 600; c.height = 800; c.getContext('2d').fillRect(0, 0, 600, 800);
      const data = await (await new Promise(r => c.toBlob(r, 'image/jpeg'))).arrayBuffer();
      await new Promise((ok, ng) => { const o = indexedDB.open('fp-study-oshi', 1); o.onerror = ng;
        o.onsuccess = () => { const t = o.result.transaction('photos', 'readwrite'); t.objectStore('photos').add({ data }); t.oncomplete = () => { o.result.close(); ok(); }; }; });
    }""")
    home(); page.wait_for_function("document.querySelector('#oshi-top .photo')?.naturalWidth === 600")
    assert switch.is_checked() and text('#made') == '1行目\n2行目' and page.locator('main i').count() == 0
    row('この写真を削除').click(); page.wait_for_selector('#oshi-top iframe'); assert page.locator('.photo').count() == 0

    # OFFに戻す：通常のアプリに戻り、履歴と模試の成績はそのまま
    before = get(KEY); switch.uncheck(); assert page.locator('#oshi-top, #news, #made, iframe').count() == 0
    home(); assert not switch.is_checked() and get(KEY) == before and get(SET)['name'] == '$&<i>' and page.evaluate('document.body.className') == ''
    # 別の利用者（別ブラウザ）には影響しない
    other = browser.new_context(**opts); p2 = other.new_page(); p2.goto(URL); p2.wait_for_selector('#done')
    assert p2.locator('#oshi-top').count() == 1 and p2.locator('#made').count() == 0 and p2.locator('#done').text_content() == '0 / 120問'
    assert not sent, sent
    assert not problems, problems
    assert all('youtube-nocookie.com/embed/' in u for u in external), external
    other.close(); ctx.close(); print('OK', name)

with sync_playwright() as p:
    for name, engine, device in (('android', 'chromium', 'Pixel 7'), ('iphone', 'webkit', 'iPhone 13')):
        if ONLY and ONLY != name: continue
        browser = p.chromium.launch(channel='chrome') if engine == 'chromium' else p.webkit.launch()
        run(browser, name, {k: v for k, v in p.devices[device].items() if k != 'default_browser_type'})
        browser.close()
