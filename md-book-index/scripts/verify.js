#!/usr/bin/env node
/**
 * verify.js — functional + visual smoke test for a generated index.html
 *
 * Usage:
 *   node scripts/verify.js --file ../index.html [--expect 51] [--shots ./shots] [--browser <path-to-chrome-or-edge>]
 *
 * What it does:
 *   Launches a local Chromium browser (Edge / Chrome) headless through the DevTools protocol,
 *   opens index.html via file://, then exercises search, group filters, every article route,
 *   table/code rendering, TOC, audio dock, theme/font toggles, back-to-home and mobile layout.
 *   Exits with code 1 when any check fails. Requires Node 22+ (global WebSocket).
 */
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const net = require('net');
const { spawn, spawnSync } = require('child_process');

/* ------------------------------ args ------------------------------ */
function parseArgs(argv) {
  const out = {};
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--file') out.file = argv[++i];
    else if (a === '--root') out.root = argv[++i];
    else if (a === '--expect') out.expect = parseInt(argv[++i], 10);
    else if (a === '--shots') out.shots = argv[++i];
    else if (a === '--browser') out.browser = argv[++i];
    else if (a === '--help' || a === '-h') out.help = true;
  }
  return out;
}
const args = parseArgs(process.argv);
if (args.help) {
  console.log('Usage: node scripts/verify.js --file <index.html> [--expect <docCount>] [--shots <dir>] [--browser <exe>]');
  process.exit(0);
}
const FILE = path.resolve(args.file || path.join(args.root || process.cwd(), 'index.html'));
if (!fs.existsSync(FILE)) { console.error('[verify] file not found: ' + FILE); process.exit(1); }
if (typeof WebSocket === 'undefined') { console.error('[verify] Node 22+ is required (global WebSocket missing).'); process.exit(1); }
const SHOTS = args.shots ? path.resolve(args.shots) : null;
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

/* ------------------------------ browser ------------------------------ */
function findBrowser() {
  const cands = [args.browser, process.env.BROWSER_PATH];
  if (process.platform === 'win32') {
    cands.push(
      'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
      'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
      'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
      'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe'
    );
  } else if (process.platform === 'darwin') {
    cands.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge', '/Applications/Chromium.app/Contents/MacOS/Chromium');
  } else {
    for (const bin of ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge']) {
      const r = spawnSync('which', [bin], { encoding: 'utf8' });
      if (r.status === 0 && r.stdout.trim()) cands.push(r.stdout.trim());
    }
  }
  for (const c of cands) {
    if (c && fs.existsSync(c)) return c;
  }
  return null;
}

const sleep = ms => new Promise(r => setTimeout(r, ms));
const getJson = url => new Promise((resolve, reject) => {
  http.get(url, res => {
    let d = '';
    res.on('data', c => d += c);
    res.on('end', () => { try { resolve(JSON.parse(d)); } catch (e) { resolve(d); } });
  }).on('error', reject);
});
const freePort = () => new Promise((resolve, reject) => {
  const s = net.createServer();
  s.once('error', reject);
  s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); });
});

/* ------------------------------ main ------------------------------ */
(async () => {
  const browser = findBrowser();
  if (!browser) { console.error('[verify] No Chromium browser found. Pass --browser <path>.'); process.exit(1); }

  const port = await freePort();
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'md-book-verify-'));
  const url = require('url').pathToFileURL(FILE).href;
  const proc = spawn(browser, [
    '--headless=new', '--disable-gpu', '--hide-scrollbars', '--mute-audio', '--no-first-run', '--no-default-browser-check',
    '--no-sandbox', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--window-size=1440,1100', url
  ], { stdio: 'ignore' });

  let target = null;
  for (let i = 0; i < 60; i++) {
    await sleep(250);
    try {
      const list = await getJson(`http://127.0.0.1:${port}/json/list`);
      if (Array.isArray(list)) {
        target = list.find(t => t.type === 'page' && (t.url.startsWith('file:') || t.url.startsWith('http')));
        if (target) break;
      }
    } catch (e) {}
  }
  if (!target) { console.error('[verify] Browser did not expose a page target.'); try { proc.kill(); } catch (e) {} process.exit(1); }

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

  let seq = 0;
  const pending = new Map();
  const runtimeErrors = [];
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id); pending.delete(msg.id);
      msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
    } else if (msg.method === 'Runtime.exceptionThrown') {
      const d = msg.params.exceptionDetails;
      runtimeErrors.push('EXCEPTION: ' + ((d.exception && d.exception.description) || d.text));
    } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
      runtimeErrors.push('CONSOLE.ERROR: ' + msg.params.args.map(a => a.value !== undefined ? a.value : a.description).join(' '));
    }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async expression => {
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error('EVAL: ' + ((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text));
    return r.result.value;
  };
  const shot = async name => {
    if (!SHOTS) return;
    const r = await send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(SHOTS, name), Buffer.from(r.data, 'base64'));
    console.log('  [shot] ' + path.join(SHOTS, name));
  };

  await send('Runtime.enable');
  await send('Page.enable');
  await sleep(1200);

  const results = [];
  const check = (name, cond, detail) => {
    results.push({ name, ok: !!cond });
    console.log((cond ? 'PASS ' : 'FAIL ') + name + (detail !== undefined ? '  ' + (typeof detail === 'string' ? detail : JSON.stringify(detail)) : ''));
  };

  const info = await evalJs(`(function () {
    var s = document.querySelector('.shelf');
    return {
      docs: DATA.docs.length,
      groups: DATA.groups.length,
      site: DATA.site,
      nav: document.querySelectorAll('.nav-item').length,
      cards: document.querySelectorAll('.card').length,
      shelves: document.querySelectorAll('.shelf').length,
      chips: document.querySelectorAll('.chip').length,
      visibleCards: [].slice.call(document.querySelectorAll('.card')).filter(function (c) { return !c.hidden && !c.closest('.shelf').hidden; }).length,
      readerHidden: document.getElementById('readerView').hidden,
      homeHidden: document.getElementById('homeView').hidden,
      title: document.title
    };
  })()`);
  console.log('[verify] file:', FILE);
  console.log('[verify] site:', info.site && info.site.pageTitle, '| docs:', info.docs, '| groups:', info.groups);
  if (args.expect) check('doc count equals --expect ' + args.expect, info.docs === args.expect, info.docs);
  check('home view is visible on load', info.readerHidden === true && info.homeHidden === false);
  check('sidebar nav items == docs', info.nav === info.docs, info.nav);
  check('home cards == docs', info.cards === info.docs, info.cards);
  check('shelves == groups', info.shelves === info.groups, info.shelves);
  check('filter chips == groups + 1', info.chips === info.groups + 1, info.chips);
  check('all cards visible initially', info.visibleCards === info.docs, info.visibleCards);
  await shot('home.png');

  /* ---------- search ---------- */
  const kw = await evalJs(`(function () {
    var d = DATA.docs.reduce(function (a, b) { return b.text.length > a.text.length ? b : a; }, DATA.docs[0]);
    var m = d.text.slice(30).match(/[\\u4e00-\\u9fa5]{4}/);
    return m ? m[0] : d.text.slice(30, 34);
  })()`);
  const s1 = await evalJs(`(function () {
    var i = document.getElementById('homeSearch'); i.value = ${JSON.stringify(kw)}; i.dispatchEvent(new Event('input', { bubbles: true }));
    return {
      visible: [].slice.call(document.querySelectorAll('.card')).filter(function (c) { return !c.hidden && !c.closest('.shelf').hidden; }).length,
      nav: [].slice.call(document.querySelectorAll('.nav-item')).filter(function (a) { return !a.hidden; }).length,
      side: document.getElementById('sideSearch').value,
      note: !document.getElementById('searchNote').hidden
    };
  })()`);
  check(`search "${kw}" filters cards`, s1.visible >= 1 && (info.docs <= 3 || s1.visible < info.docs), s1.visible);
  check('search syncs sidebar input and nav', s1.side === kw && s1.nav >= 1 && s1.note === true, { side: s1.side, nav: s1.nav });

  const s2 = await evalJs(`(function () {
    var i = document.getElementById('homeSearch'); i.value = 'zzz-no-such-doc-zzz'; i.dispatchEvent(new Event('input', { bubbles: true }));
    return { empty: !document.getElementById('emptyState').hidden, navEmpty: !document.getElementById('navEmpty').hidden };
  })()`);
  check('no-result query shows both empty states', s2.empty && s2.navEmpty, s2);

  const s3 = await evalJs(`(function () {
    var i = document.getElementById('homeSearch'); i.value = ''; i.dispatchEvent(new Event('input', { bubbles: true }));
    return [].slice.call(document.querySelectorAll('.card')).filter(function (c) { return !c.hidden && !c.closest('.shelf').hidden; }).length;
  })()`);
  check('clearing search restores all cards', s3 === info.docs, s3);

  /* ---------- group chip filter ---------- */
  if (info.groups > 1) {
    const g = await evalJs(`(function () {
      var chip = document.querySelectorAll('.chip')[1];
      chip.click();
      var cards = [].slice.call(document.querySelectorAll('.card')).filter(function (c) { return !c.hidden && !c.closest('.shelf').hidden; });
      var expect = DATA.docs.filter(function (d) { return d.group === chip.dataset.group; }).length;
      var res = { shown: cards.length, expect: expect, allMatch: cards.every(function (c) { return DATA.docs.find(function (d) { return d.id === c.dataset.id; }).group === chip.dataset.group; }) };
      document.querySelector('.chip[data-group="all"]').click();
      res.after = [].slice.call(document.querySelectorAll('.card')).filter(function (c) { return !c.hidden && !c.closest('.shelf').hidden; }).length;
      return res;
    })()`);
    check('group chip filters cards by group', g.shown === g.expect && g.allMatch && g.after === info.docs, g);
  }

  /* ---------- every article route ---------- */
  const all = await evalJs(`(function () {
    var docs = DATA.docs;
    var out = [];
    return (async function () {
      for (var i = 0; i < docs.length; i++) {
        var d = docs[i];
        location.hash = '#/doc/' + d.id;
        await new Promise(function (r) { setTimeout(r, 45); });
        var content = document.getElementById('artContent');
        var tocLinks = document.querySelectorAll('#tocNav a').length;
        var tocHidden = document.getElementById('tocAside').hidden;
        var tables = content.querySelectorAll('table').length;
        var wraps = content.querySelectorAll('.table-wrap').length;
        var blocks = content.querySelectorAll('.code-block').length;
        var copies = content.querySelectorAll('.code-copy').length;
        var active = document.querySelector('.nav-item.active');
        var pager = document.querySelectorAll('#pager a').length;
        var ok = !document.getElementById('readerView').hidden &&
          document.getElementById('homeView').hidden &&
          content.children.length > 0 &&
          document.getElementById('artTitle').textContent.length > 0 &&
          (d.toc.length === 0 ? tocHidden : (!tocHidden && tocLinks === d.toc.length)) &&
          tables === wraps && blocks === copies &&
          (!active || active.dataset.id === d.id) &&
          (docs.length === 1 ? pager === 0 : pager >= 1) &&
          document.documentElement.scrollWidth <= window.innerWidth + 1;
        if (!ok) out.push({ id: d.id, toc: d.toc.length, tocLinks: tocLinks, tables: tables, wraps: wraps, blocks: blocks, copies: copies, active: active && active.dataset.id, pager: pager, sw: document.documentElement.scrollWidth, iw: window.innerWidth });
      }
      return out;
    })();
  })()`);
  check('all ' + info.docs + ' articles open, render, TOC/table/code/pager OK', all.length === 0, all);

  /* ---------- reader: table / toc / progress ---------- */
  const tableDoc = await evalJs(`(DATA.docs.find(function (d) { return d.html.indexOf('<table') !== -1; }) || DATA.docs[0]).id`);
  await evalJs(`location.hash = '#/doc/${tableDoc}'`);
  await sleep(350);
  await evalJs(`(function () { var t = document.querySelector('#artContent .table-wrap, #artContent h2'); var y = t ? t.getBoundingClientRect().top + window.scrollY - 130 : 0; var max = Math.max(0, document.documentElement.scrollHeight - window.innerHeight); if (y <= 700 && max > 760) y = Math.min(820, max); else if (y <= 100 && max > 120) y = Math.min(260, max); window.scrollTo(0, Math.max(0, y)); })()`);
  await sleep(450);
  const r1 = await evalJs(`JSON.stringify({
    progress: document.getElementById('progressBar').style.width,
    tocActive: (document.querySelector('#tocNav a.active') || {}).textContent || '',
    toTop: document.getElementById('toTop').classList.contains('show'),
    atTop: window.scrollY > 100,
    maxScroll: Math.max(0, document.documentElement.scrollHeight - window.innerHeight)
  })`);
  const r1o = JSON.parse(r1);
  // Short documents (maxScroll <= 760px) cannot reach the 700px back-to-top threshold; only require it when reachable.
  const topOk = r1o.maxScroll < 120 ? true : (r1o.maxScroll <= 760 ? r1o.atTop : (r1o.atTop && r1o.toTop));
  check('scroll updates progress, TOC highlight and back-to-top', parseFloat(r1o.progress) > 0 && r1o.tocActive.length > 0 && topOk, r1o);
  await shot('reader.png');

  /* ---------- audio dock ---------- */
  const audioDoc = await evalJs(`(DATA.docs.find(function (d) { return d.audio; }) || {}).id || ''`);
  if (audioDoc) {
    await evalJs(`location.hash = '#/doc/${audioDoc}'`);
    await sleep(350);
    const a = await evalJs(`(function () {
      var b = document.querySelector('#artActions [data-audio]'); if (!b) return { err: 'no audio button' };
      b.click();
      var r = { dock: !document.getElementById('audioDock').hidden, src: document.getElementById('audioEl').getAttribute('src') || '', bodyClass: document.body.classList.contains('audio-on') };
      document.getElementById('audioClose').click();
      r.closed = document.getElementById('audioDock').hidden && !document.body.classList.contains('audio-on');
      return r;
    })()`);
    check('audio button opens dock with src and closes cleanly', a.dock && a.src && a.closed && a.bodyClass, a);
  } else {
    console.log('SKIP audio dock (no audio assets linked)');
  }

  /* ---------- theme + font ---------- */
  const tf = await evalJs(`(function () {
    var before = document.documentElement.dataset.theme;
    document.getElementById('themeBtn').click();
    var after = document.documentElement.dataset.theme;
    document.getElementById('themeBtn').click();
    var back = document.documentElement.dataset.theme;
    var s0 = parseFloat(getComputedStyle(document.getElementById('artContent')).fontSize);
    document.getElementById('fontUp').click();
    var s1 = parseFloat(getComputedStyle(document.getElementById('artContent')).fontSize);
    document.getElementById('fontDown').click();
    return { before: before, after: after, back: back, s0: s0, s1: s1 };
  })()`);
  check('theme toggle switches and restores', tf.before !== tf.after && tf.back === tf.before, tf.before + ' -> ' + tf.after + ' -> ' + tf.back);
  check('font size buttons change article font size', tf.s1 > tf.s0, tf.s0 + 'px -> ' + tf.s1 + 'px');

  /* ---------- back home ---------- */
  await evalJs(`document.querySelector('#crumb a').click()`);
  await sleep(450);
  const home = await evalJs(`JSON.stringify({
    home: !document.getElementById('homeView').hidden,
    readerHidden: document.getElementById('readerView').hidden,
    progressHidden: document.getElementById('progress').hidden,
    title: document.title,
    hash: location.hash
  })`);
  const ho = JSON.parse(home);
  check('breadcrumb returns home and restores title/progress', ho.home && ho.readerHidden && ho.progressHidden && ho.title === info.site.pageTitle, ho);

  /* ---------- mobile ---------- */
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await sleep(400);
  const m1 = await evalJs(`JSON.stringify({ overX: document.documentElement.scrollWidth > window.innerWidth + 1, w: window.innerWidth })`);
  const m1o = JSON.parse(m1);
  check('mobile home has no horizontal overflow', m1o.overX === false, m1o);
  await shot('mobile-home.png');
  await evalJs(`document.getElementById('menuBtn').click()`);
  await sleep(400);
  const m2 = await evalJs(`document.body.classList.contains('nav-open')`);
  check('mobile menu button opens the drawer', m2 === true);
  await shot('mobile-nav.png');
  await evalJs(`document.getElementById('scrim').click()`);
  await evalJs(`location.hash = '#/doc/' + DATA.docs[Math.min(6, DATA.docs.length - 1)].id`);
  await sleep(500);
  const m3 = await evalJs(`JSON.stringify({ overX: document.documentElement.scrollWidth > window.innerWidth + 1, open: document.body.classList.contains('nav-open'), reader: !document.getElementById('readerView').hidden })`);
  const m3o = JSON.parse(m3);
  check('mobile reader has no horizontal overflow', m3o.overX === false && m3o.open === false && m3o.reader === true, m3o);
  await shot('mobile-reader.png');

  /* ---------- console errors ---------- */
  check('no JavaScript exceptions or console errors', runtimeErrors.length === 0, runtimeErrors.slice(0, 3));

  const failed = results.filter(r => !r.ok);
  console.log(`\n[verify] ${results.length - failed.length}/${results.length} checks passed` + (failed.length ? ' — FAILED: ' + failed.map(f => f.name).join('; ') : ''));

  try { ws.close(); } catch (e) {}
  try { proc.kill(); } catch (e) {}
  await sleep(500);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e) {}
  process.exit(failed.length ? 1 : 0);
})().catch(err => {
  console.error('[verify] fatal:', err && err.stack || err);
  process.exit(1);
});
