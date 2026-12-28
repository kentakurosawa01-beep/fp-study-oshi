"""アプリの動作テスト（開発用）。アプリの利用には不要。

準備: python3 -m venv venv && venv/bin/pip install playwright && venv/bin/playwright install webkit
実行: venv/bin/python tests/test_app.py [端末名] [スクリーンショットの保存先]
      （端末名を省略すると全端末を順に確認する）
Google Chrome と WebKit（Safariのエンジン）で確認する。
"""
import functools, http.server, json, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ONLY = sys.argv[1] if len(sys.argv) > 1 else None        # android / small-320 / desktop / iphone / ipad
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
CATS = ['life', 'risk', 'finance', 'tax', 'estate', 'inherit']
QS = {q['id']: dict(q, cat=c) for c in CATS for q in json.loads((ROOT / f'data/{c}.json').read_text('utf-8'))}
BY_TEXT = {q['question'].replace('\n', ''): q for q in QS.values()}
KEY = 'fp-study-v1'

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
# 公開先がサブパス（/fp-study/）でも動くことを確認するため、親フォルダを配信する
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/{ROOT.name}/'

def run(browser, name, opts):
    ctx = browser.new_context(locale='ja-JP', **opts)
    page = ctx.new_page()
    problems = []
    page.on('pageerror', lambda e: problems.append(str(e)))
    page.on('console', lambda m: problems.append(f"{m.text} {m.location['url']}") if m.type == 'error' and not m.location['url'].endswith(':%d/favicon.ico' % srv.server_port) else None)  # favicon.ico は style.css を直接開いたときだけの要求
    external = []
    page.on('request', lambda r: None if r.url.startswith(URL) else external.append(r.url))
    dialogs = []
    page.on('dialog', lambda d: (dialogs.append(d.message), d.accept()))
    store = lambda: json.loads(page.evaluate(f"localStorage.getItem('{KEY}')") or '{}')
    current = lambda: BY_TEXT[page.locator('.stem').text_content().replace('\n', '')]
    choice = lambda no: page.locator('.choice').nth(no - 1)
    row = lambda t: page.get_by_role('button', name=t)
    def fits():  # 横にはみ出さない・押しやすい大きさ
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), '横スクロールが発生'
        small = page.evaluate("[...document.querySelectorAll('main button')].filter(b => b.getBoundingClientRect().height < 43.5).map(b => b.textContent)")
        assert not small, f'小さすぎるボタン {small}'
    def shot(n, full=False):
        fits()
        if SHOTS: page.screenshot(path=str(SHOTS / f'{name}-{n}.png'), full_page=full)
    def text(sel): return page.locator(sel).text_content()

    # ホーム（履歴なし）
    page.goto(URL); page.wait_for_selector('#done')
    assert text('#done') == '0 / 120問' and text('#rate') == '—'
    assert row('間違えた問題の復習').is_disabled()
    shot('1-home')

    # 分野別演習：1問目を不正解、残り19問を正解
    row('不動産').click()
    first = current(); bad = first['answer'] % 4 + 1
    assert page.locator('#verdict').count() == 0, '解答前に正誤が見えている'
    shot('2-question')
    choice(bad).click()
    assert '不正解' in text('#verdict')
    body = text('main')
    for t in [first['explanation'], *first['choiceReasons'], *[s['title'] for s in first['sources']]]: assert t in body
    assert choice(first['answer']).get_attribute('class') == 'choice ok' and choice(bad).get_attribute('class') == 'choice ng'
    assert choice(1).is_disabled(), '解答後に選び直せてしまう'
    shot('3-explain'); shot('3-explain-full', True)
    page.reload(); page.wait_for_selector('#done')      # 途中で閉じても、答えた分は残る
    assert text('#done') == '1 / 120問' and text('#rate') == '0％'
    row('不動産').click()
    seen = []
    for _ in range(20):
        q = current(); seen.append(q['id']); assert q['cat'] == 'estate'
        choice(q['answer']).click() if q['id'] != first['id'] else choice(bad).click()
        page.click('#next')
    assert len(set(seen)) == 20 and seen[-1] == first['id'], '未学習の問題が先に出ていない'
    assert text('#score') == '19 / 20問 正解'
    page.get_by_text('ホームへ戻る').click()
    assert text('#done') == '20 / 120問' and text('#rate') == '90％'   # 19 / 21回

    # 復習：間違えた1問だけが出る → 正解すると外れる
    row('間違えた問題の復習').click()
    assert current()['id'] == first['id'] and '1 / 1問' in text('.bar')
    choice(first['answer']).click(); assert '正解です' in text('#verdict')
    page.click('#next'); page.get_by_text('ホームへ戻る').click()
    assert row('間違えた問題の復習').is_disabled()

    # ランダム演習：重複なしの10問
    row('ランダム演習').click()
    got = []
    for _ in range(10):
        q = current(); got.append(q['id']); choice(q['answer']).click(); page.click('#next')
    assert len(set(got)) == 10 and text('#score') == '10 / 10問 正解'
    page.get_by_text('ホームへ戻る').click()

    # 模擬試験：35問正解・24問不正解・1問未解答 → 不合格（35/60）
    row('学科模擬試験').click(); shot('4-exam-intro'); page.click('#begin')
    before = store()['answers']; ids = store()['exam']['ids']
    assert [QS[i]['cat'] for i in ids] == [c for c in CATS for _ in range(10)] and len(set(ids)) == 60
    for n in range(60):
        q = current(); assert q['id'] == ids[n]
        if n < 35: choice(q['answer']).click()
        elif n < 59: choice(q['answer'] % 4 + 1).click()
        assert page.locator('#verdict, .ok, .ng, .reasons').count() == 0, '試験中に正誤が見えている'
        if n == 5: shot('5-exam')
        if n == 20:                                     # 途中で閉じても再開できる
            page.goto('about:blank'); page.goto(URL); page.wait_for_selector('#done')
            assert '再開' in row('学科模擬試験').text_content()
            row('学科模擬試験').click()
            assert current()['id'] == ids[20] and choice(q['answer']).get_attribute('aria-pressed') == 'true'
        page.click('#next')
    left = store()['exam']['left']; assert 7000 < left < 7200, left
    assert store()['answers'] == before, '採点前に履歴へ反映されている'
    shot('6-exam-list')
    page.click('#finish'); page.wait_for_selector('#pass')
    assert '未解答が1問' in dialogs[-1]
    assert text('#score') == '35 / 60問 正解' and 'あと1問' in text('#pass')
    assert [t.strip() for t in page.locator('main > .rows').first.locator('.val').all_text_contents()] == ['10 / 10', '10 / 10', '10 / 10', '5 / 10', '0 / 10', '0 / 10']
    shot('7-result')
    page.locator('#review button').nth(59).click(); assert '未解答' in text('#verdict')
    page.go_back(); page.wait_for_selector('#pass')
    assert ids[59] not in {k for k, v in store()['answers'].items() if v['n'] > before.get(k, {'n': 0})['n']}, '未解答が履歴に入っている'
    page.get_by_text('ホームへ戻る').click()

    # 合格の境目（36問）と時間切れ
    row('学科模擬試験').click(); page.click('#begin')
    ids = store()['exam']['ids']; s = store()
    s['exam']['picks'] = [QS[i]['answer'] if n < 36 else None for n, i in enumerate(ids)]; s['exam']['left'] = 2
    page.goto('about:blank'); page.goto(URL + 'style.css')
    page.evaluate('v => localStorage.setItem(v[0], v[1])', [KEY, json.dumps(s)])
    page.goto(URL + '#exam'); page.wait_for_selector('#pass', timeout=8000)
    assert '制限時間' in dialogs[-1] and text('#score') == '36 / 60問 正解' and '達しています' in text('#pass')

    # 成績：保存データから計算した値と一致し、再読込後も残る
    page.goto(URL + '#stats'); page.reload(); page.wait_for_selector('#rate')
    a = store()['answers']; n = sum(v['n'] for v in a.values()); c = sum(v['c'] for v in a.values())
    assert n == 21 + 1 + 10 + 59 + 36 and c == 19 + 1 + 10 + 35 + 36
    assert text('#done') == f'{len(a)} / 120問' and text('#rate') == f'{int(c / n * 100 + .5)}％'
    assert page.get_by_text('合格ライン到達').count() == 1 and page.get_by_text('合格ライン未到達').count() == 1
    shot('8-stats')

    # 全120問の表示崩れ（問題と解説）
    page.goto(URL); page.wait_for_selector('#done')
    for cat in CATS:
        page.goto(URL + '#home'); page.wait_for_selector('#done')
        page.locator('.rows').nth(1).locator('button').nth(CATS.index(cat)).click()
        for _ in range(20):
            q = current(); fits(); choice(q['answer']).click(); assert '正解です' in text('#verdict'); fits(); page.click('#next')

    # 壊れた履歴でも起動できる
    page.evaluate(f"localStorage.setItem('{KEY}', '{{broken')"); page.goto('about:blank'); page.goto(URL); page.wait_for_selector('#done')
    assert text('#done') == '0 / 120問'
    # 問題データが読めないときは案内を出す
    assert not problems, problems
    assert not [u for u in external if u != 'about:blank' and not u.startswith('https://www.youtube-nocookie.com/embed/')], external
    page.route('**/tax.json', lambda r: r.abort()); page.reload(); page.wait_for_selector('.warn')
    ctx.close(); print('OK', name)

PROFILES = {  # 名前: (エンジン, 端末名または画面設定)
    'android': ('chromium', 'Pixel 7'),
    'small-320': ('chromium', {'viewport': {'width': 320, 'height': 568}, 'is_mobile': True, 'has_touch': True}),
    'desktop': ('chromium', {'viewport': {'width': 1280, 'height': 800}}),
    'iphone': ('webkit', 'iPhone 13'),
    'ipad': ('webkit', 'iPad (gen 7)'),
}
with sync_playwright() as p:
    for name in ([ONLY] if ONLY else PROFILES):
        engine, opts = PROFILES[name]
        if isinstance(opts, str): opts = {k: v for k, v in p.devices[opts].items() if k != 'default_browser_type'}
        browser = p.chromium.launch(channel='chrome') if engine == 'chromium' else p.webkit.launch()
        run(browser, name, opts)
        browser.close()
