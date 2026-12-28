'use strict';
/* 推し活モード。利用者の操作はON/OFFだけ。app.js の h / show / row / homeLink / go / store / questions を使う。
   学習履歴（fp-study-v1）には書き込まない。このファイルが動かなくても学習機能は動く。 */
const Oshi = (() => {
  const SET_KEY = 'fp-study-oshi-v1', DAY_KEY = 'fp-study-oshi-day-v1';

  /* ---------- ご褒美 ---------- */
  // day: 今日の回答数、total: 累計の回答数（正誤を問わない）
  const REWARDS = [
    { key: 'short', by: 'day', n: 5, name: 'ごほうびショート' },
    { key: 'video', by: 'day', n: 10, name: 'もう1本のおすすめ動画' },
    { key: 'extra', by: 'day', n: 20, name: '動画コレクション' },
    { key: 'm50', by: 'total', n: 50, name: '特別な応援メッセージ' },
    { key: 'm100', by: 'total', n: 100, name: '特別な達成画面' },
    { key: 'pass', name: '模擬試験合格のお祝い' },
    { key: 'all', name: '全問学習完了の達成画面' },
  ];

  /* ---------- 応援メッセージ（定型文。{n} は名前、{r} は残り問題数） ---------- */
  const MSG = {
    start: ['{n}今日も少しずつ頑張ろう。', '{n}1問だけでも、ちゃんと前進だよ。', '{n}来てくれてよかった。今日もここから。', '{n}自分のペースで大丈夫。一緒に進もう。'],
    near: ['あと{r}問で今日の推し活タイム！', '{n}あと{r}問で、次のご褒美が開くよ。', 'もうひと息。あと{r}問でご褒美だよ。'],
    going: ['{n}いい調子。続けていること自体がすごいよ。', '今日もお疲れさま。ちゃんと前に進んでるよ。', '{n}今日の1問が、本番の1点になるよ。'],
    rest: ['今日の勉強はここまで。ゆっくり推し活を楽しもう。', '{n}今日はもう十分頑張ったよ。ゆっくり休んでね。', '今までの積み重ねを信じて。応援してるよ。'],
    wrong: ['間違えた分だけ、本番に強くなるよ。', '{n}今見つかってよかった。次はきっと解けるよ。', '苦手が分かるのも、大事な一歩だよ。'],
    perfect: ['全問正解！{n}積み重ねが形になってるね。', '{n}すばらしい！この調子でいこう。'],
    exam: ['{n}60問に向き合ったこと自体が、大きな力になってるよ。', '最後までよく頑張ったね。次に伸びるところが見つかったよ。'],
    pass: ['合格ライン到達おめでとう！{n}本当によく頑張ったね。'],
    m50: ['{n}累計{t}問達成！コツコツ続けてきた証拠だね。'],
    m100: ['{n}累計{t}問達成！ここまでよく頑張ったね。'],
    all: ['{n}全{t}問をやりきったね。ここまでの積み重ねは、もう{n2}の力だよ。'],
  };
  const CHANNEL = 'https://www.youtube.com/@timelesz_official';
  const NEWS_SEARCH = 'https://news.google.com/search?q=' + encodeURIComponent('寺西拓人') + '&hl=ja&gl=JP&ceid=JP:ja';
  const NOTE = 'アプリが用意した応援メッセージです。ご本人の発言ではありません。';

  /* ---------- 保存 ---------- */
  const read = (key, base) => {
    try { const v = JSON.parse(localStorage.getItem(key)); return v && typeof v === 'object' ? { ...base, ...v } : base; }
    catch (e) { return base; }
  };
  const write = (key, v) => { try { localStorage.setItem(key, JSON.stringify(v)); return true; } catch (e) { return false; } };
  // 使うのは on だけ。以前の版で保存された name・footer・写真は、残っていればそのまま使う
  const set = { on: true, ...read(SET_KEY, {}) };
  const rule = key => REWARDS.find(r => r.key === key) || {};

  const today = () => { const d = new Date(); return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`; };
  // n: 今日の回答数、pending: まだ見せていないご褒美
  function day() {
    const d = read(DAY_KEY, { date: today(), n: 0, pending: [] });
    if (d.date !== today()) { d.date = today(); d.n = 0; d.pending = d.pending.filter(k => rule(k).by !== 'day'); }
    return d;
  }
  const total = () => Object.values(store.answers).reduce((a, b) => a + b.n, 0);
  const learned = () => questions.filter(q => store.answers[q.id]).length;
  const opened = key => (rule(key).by === 'day' ? day().n : total()) >= rule(key).n;

  function gain(d, key) { if (!d.pending.includes(key)) d.pending.push(key); }
  function answered() {   // 1問答えるたびに app.js から呼ばれる（記録の直後）
    if (!set.on) return;
    const d = day(), t = total();
    d.n += 1;
    for (const r of REWARDS) if ((r.by === 'day' ? d.n : t) === r.n) gain(d, r.key);
    if (learned() === questions.length && !d.allDone) { d.allDone = true; gain(d, 'all'); }
    write(DAY_KEY, d);
  }
  function passed() { if (set.on) { const d = day(); gain(d, 'pass'); write(DAY_KEY, d); } }

  /* ---------- 以前の版で登録された写真（新しい登録はしない） ---------- */
  let photos = [];   // { id, url }
  const photoStore = (mode, fn) => new Promise((ok, ng) => {
    const o = indexedDB.open('fp-study-oshi', 1);
    o.onupgradeneeded = () => o.result.createObjectStore('photos', { keyPath: 'id', autoIncrement: true });
    o.onerror = () => ng(o.error);
    o.onsuccess = () => {
      const t = o.result.transaction('photos', mode), r = fn(t.objectStore('photos'));
      t.oncomplete = () => { o.result.close(); ok(r.result); }; t.onabort = () => ng(t.error);
    };
  });
  async function removePhoto(p) {
    if (!confirm('この写真を削除しますか？')) return;
    await photoStore('readwrite', s => s.delete(p.id));
    photos = photos.filter(x => x !== p); hero = null; go('home');
  }

  /* ---------- 公式情報 ---------- */
  let info = null, news = null, ready = null;
  const json = async url => { const r = await fetch(url, { cache: 'no-cache' }); if (!r.ok) throw new Error(url); return r.json(); };
  const init = () => ready = ready || Promise.all([   // どれが失敗しても、残りは表示する
    json('data/oshi.json').then(v => { info = v; }).catch(() => {}),
    json('data/oshi-news.json').then(v => { news = v; }).catch(() => {}),
    photoStore('readonly', s => s.getAll()).then(l => { photos = l.map(p => ({ id: p.id, url: URL.createObjectURL(new Blob([p.data], { type: 'image/jpeg' })) })); }).catch(() => {}),
  ]);
  // 読込が終わってから中身を入れる場所を作る
  function later(cls, fill) {
    const box = h('div', { class: cls });
    init().then(() => box.append(...[fill()].flat(3).filter(Boolean)));
    return box;
  }

  /* ---------- 表示部品 ---------- */
  const any = list => list[Math.floor(Math.random() * list.length)];
  const say = (kind, v = {}) => any(MSG[kind])
    .replace(/\{(n2|n|r|t)\}/g, (_, k) => k === 'n' ? (set.name ? `${set.name}、` : '') : k === 'n2' ? set.name || 'あなた' : v[k]);
  const cheer = text => h('div', { class: 'cheer' }, h('p', {}, text), h('small', {}, NOTE));
  const out = (url, ...kids) => h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, ...kids);
  const day2 = s => s.replace(/-/g, '.');
  let hero = null;   // 起動ごとに選ぶ1枚
  const photo = () => {
    hero = hero || any(photos) || null;
    const p = hero;
    return p && [h('img', { class: 'photo', src: p.url, alt: '登録した写真' }), h('button', { class: 'link', type: 'button', onclick: () => removePhoto(p) }, 'この写真を削除')];
  };

  function player(src, short, link, title) {
    return h('div', { class: 'player' + (short ? ' short' : '') },
      h('iframe', { src, title, loading: 'lazy', allow: 'encrypted-media; picture-in-picture; fullscreen', allowfullscreen: true, referrerpolicy: 'strict-origin-when-cross-origin' }),
      h('p', {}, out(link, 'YouTubeで開く')));
  }
  const embed = v => player(`https://www.youtube-nocookie.com/embed/${v.id}?playsinline=1&rel=0`, v.kind === 'ショート', `https://www.youtube.com/watch?v=${v.id}`, v.title);
  const videoRow = v => {
    const li = h('li', {}), btn = h('button', { class: 'row', type: 'button', 'aria-expanded': 'false', onclick: () => {
      const open = li.querySelector('.player');
      if (open) open.remove(); else li.append(embed(v));
      btn.setAttribute('aria-expanded', String(!open));
    } }, h('span', { class: 'name' }, v.title, h('small', {}, `${v.kind}｜${v.channel}`)), h('span', { class: 'val' }, '再生'));
    li.append(btn);
    return li;
  };
  // 日付で決まるので、その日は同じ動画になる。nth を変えると別の1本になる
  function daily(short, nth = 0) {
    if (!info) return h('p', {}, out(CHANNEL, 'YouTubeの公式チャンネルを開く'));
    const list = info.videos.filter(v => (v.kind === 'ショート') === short), d = new Date();
    const v = list[(Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5) + nth) % list.length];
    return h('div', {}, h('p', { class: 'title' }, v.title, h('small', { class: 'by' }, v.channel)), embed(v));
  }
  const newsList = n => news && h('ul', { class: 'rows', id: 'news' }, news.items.slice(0, n).map(x =>
    h('li', {}, out(x.url, h('span', { class: 'name' }, x.title, h('small', {}, `${day2(x.date)}｜${x.source}`))))));

  // ご褒美1つ分の表示
  function card(key) {
    const r = rule(key), box = (title, ...kids) => h('section', { class: 'reward', 'data-reward': key }, h('h2', {}, title), ...kids);
    if (key === 'short') return box(`今日${r.n}問！ごほうびショート`, later('', () => daily(true, 1)));
    if (key === 'video') return box(`今日${r.n}問！もう1本のおすすめ動画`, later('', () => daily(false, 1)));
    if (key === 'extra') return box(`今日${r.n}問！動画コレクション`, h('p', {}, '推し活ページで、動画コレクションが見られるようになりました。'),
      h('button', { class: 'btn', type: 'button', onclick: () => go('oshi') }, '推し活ページへ'));
    if (key === 'm50') return box(`累計${r.n}問達成`, cheer(say('m50', { t: r.n })));
    if (key === 'pass') return box('模擬試験 合格ライン到達', cheer(say('pass')));
    return box(key === 'all' ? '全問学習完了' : `累計${r.n}問達成`, h('p', {}, '特別な達成画面が開きました。'),
      h('button', { class: 'btn primary', type: 'button', onclick: () => { party = key; go('party'); } }, '達成画面を見る'));
  }
  // たまっているご褒美を取り出して表示する。一度見せたら次からは出さない
  function takeCards() {
    const d = day(), keys = REWARDS.map(r => r.key).reverse().filter(k => d.pending.includes(k)); // 大きな達成を先に
    if (!d.pending.length) return [];
    d.pending = []; write(DAY_KEY, d);
    return keys.map(card);
  }
  const nextDaily = () => { const n = day().n; return REWARDS.find(r => r.by === 'day' && r.n > n); };

  /* ---------- 既存画面に差し込む部分（OFFのときは何も返さない） ---------- */
  function homeTop() {
    if (!set.on) return null;
    const n = day().n, next = nextDaily();
    const text = !n ? say('start') : next && next.n - n <= 5 ? say('near', { r: next.n - n }) : next ? say('going') : say('rest');
    return h('div', { id: 'oshi-top' },
      later('', () => photo() || daily(false)),
      cheer(text),
      h('p', { class: 'today num', id: 'today' }, `今日 ${n}問`, next && `　あと${next.n - n}問で「${next.name}」`),
      takeCards());
  }
  // 設定はこのスイッチだけ
  function toggle() {
    const el = h('input', { type: 'checkbox', role: 'switch', id: 'oshi-switch', checked: set.on });
    el.addEventListener('change', () => { set.on = el.checked; if (!write(SET_KEY, set)) storageOk = false; theme(); go('home'); });
    return h('li', {}, h('label', { class: 'row' }, h('span', { class: 'name' }, '推し活モード', h('small', {}, '最新ニュース・公式動画・学習のご褒美')), el));
  }
  const homeRows = () => [set.on && row('推し活', '最新ニュース・動画・公式情報', '', () => go('oshi')), toggle()].filter(Boolean);
  const homeBottom = () => set.on ? h('div', {},
    later('', () => news && [h('h2', {}, '最新ニュース'), newsList(3), h('button', { class: 'link', type: 'button', onclick: () => go('oshi') }, 'もっと見る')]),
    set.footer && h('p', { class: 'made', id: 'made' }, set.footer)) : null;
  // 解説の下に1行だけ。学習の流れは止めない
  const hint = () => set.on && day().pending.length ? h('p', { class: 'hint', id: 'hint' }, 'ご褒美が開きました。演習の終わりに見られます。') : null;
  const doneTop = allRight => set.on ? h('div', {}, cheer(say(allRight ? 'perfect' : 'wrong')), takeCards()) : null;
  function examTop(r) {
    if (!set.on) return null;
    const cards = takeCards();   // 合格のお祝いカードがあるときは、そちらのメッセージだけにする
    const celebrated = cards.some(c => c.dataset.reward === 'pass');
    return h('div', {}, !celebrated && cheer(say(r.pass ? 'going' : 'exam')), cards);
  }

  /* ---------- 推し活ページ ---------- */
  function page() {
    if (!set.on) return go('home');
    const past = ['m50', 'm100'].filter(opened);
    if (learned() === questions.length) past.push('all');
    show(homeLink(), h('h1', {}, '推し活'), h('p', { class: 'sub' }, '寺西拓人・timelesz'),
      later('', () => [
        h('h2', {}, '最新ニュース'),
        news ? [newsList(6), h('p', { class: 'sub' }, `${day2(news.updated)} 時点の公式発表です。`)] : h('p', {}, 'ニュースを取得できませんでした。下のリンクから確認できます。'),
        h('p', {}, out(NEWS_SEARCH, '寺西拓人さんのニュースを検索（Googleニュース）')),
        h('h2', {}, '今日のおすすめ動画'), daily(false),
        h('h2', {}, '今日のショート'), daily(true),
        info && [
          h('h2', {}, '公式チャンネルの新着'),
          player(`https://www.youtube-nocookie.com/embed/videoseries?list=${info.uploads}&playsinline=1`, false, `https://www.youtube.com/playlist?list=${info.uploads}`, '公式チャンネルの新着動画'),
          h('h2', {}, '動画コレクション'),
          opened('extra') ? h('ul', { class: 'rows', id: 'videos' }, info.videos.map(videoRow))
            : h('p', { class: 'lock' }, `今日あと${rule('extra').n - day().n}問で、${info.videos.length}本のコレクションが開きます（正解・不正解は問いません）。`),
          h('h2', {}, '公式情報'),
          h('ul', { class: 'rows', id: 'links' }, info.links.map(x => h('li', {}, out(x.url, h('span', { class: 'name' }, x.title, h('small', {}, `${x.group}｜${x.source}`))))))],
      ]),
      past.length && [h('h2', {}, '達成の記録'), h('ul', { class: 'rows' }, past.map(k => row(k === 'all' ? '全問学習完了' : `累計${rule(k).n}問達成`, null, '見る', () => { party = k; go('party'); })))],
      h('p', { class: 'note' }, 'このアプリは個人の学習用で、出演者・所属事務所・各公式サイトとは関係ありません。動画は権利者の公式チャンネルをYouTubeの埋め込み機能で表示しています。'));
  }

  /* ---------- 達成画面 ---------- */
  let party = null;
  function partyPage() {
    if (!set.on || !party) return go('home');
    const all = party === 'all', n = all ? questions.length : rule(party).n;
    show(h('div', { class: 'party' },
      h('p', { class: 'sub' }, all ? '全問学習完了' : '累計回答数'),
      h('p', { class: 'big num' }, String(n), h('small', {}, '問')),
      cheer(say(party === 'm50' ? 'm50' : all ? 'all' : 'm100', { t: n })),
      later('', () => daily(false, 2)),
      h('button', { class: 'btn primary', type: 'button', onclick: () => go('home') }, 'ホームへ戻る')));
  }

  const theme = () => document.body.classList.toggle('oshi', set.on);
  theme();
  return { answered, passed, homeTop, homeRows, homeBottom, hint, doneTop, examTop, page, partyPage };
})();
