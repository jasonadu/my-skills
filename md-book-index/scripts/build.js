#!/usr/bin/env node
/**
 * build.js — turn a folder of Markdown files into one modern, self-contained index.html
 *
 * Usage:
 *   node scripts/build.js --root <dir-with-markdown> [--config <config.json>] [--out <index.html>] [--stats-only]
 *
 * Config lookup order: --config / BOOK_CONFIG  ->  <root>/book.config.json  ->  built-in defaults.
 * Requires the `marked` package (run `npm install` in the skill folder once).
 */
'use strict';

const fs = require('fs');
const path = require('path');

let marked;
try {
  ({ marked } = require('marked'));
} catch (e) {
  try {
    ({ marked } = require(path.join(__dirname, '..', 'node_modules', 'marked')));
  } catch (e2) {
    console.error('[build] Missing dependency "marked". Run: npm install  (inside the skill folder)');
    process.exit(1);
  }
}

/* ------------------------------------------------------------------ */
/* CLI + config                                                        */
/* ------------------------------------------------------------------ */
function parseArgs(argv) {
  const out = {};
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--root') out.root = argv[++i];
    else if (a === '--config') out.config = argv[++i];
    else if (a === '--out') out.out = argv[++i];
    else if (a === '--stats-only') out.statsOnly = true;
    else if (a === '--help' || a === '-h') out.help = true;
  }
  return out;
}
const args = parseArgs(process.argv);

if (args.help) {
  console.log('Usage: node scripts/build.js --root <dir> [--config <config.json>] [--out <index.html>] [--stats-only]');
  process.exit(0);
}

const ROOT = path.resolve(args.root || process.env.BOOK_ROOT || process.cwd());
const OUT = path.resolve(args.out || process.env.BOOK_OUT || path.join(ROOT, 'index.html'));
const STATS_ONLY = !!(args.statsOnly || process.env.BOOK_STATS_ONLY);
const TEMPLATE = path.join(__dirname, '..', 'assets', 'template.html');

function loadConfig() {
  let file = args.config || process.env.BOOK_CONFIG;
  if (!file) {
    const guess = path.join(ROOT, 'book.config.json');
    if (fs.existsSync(guess)) file = guess;
  }
  if (!file) return {};
  file = path.resolve(file);
  if (!fs.existsSync(file)) {
    console.error('[build] Config not found: ' + file);
    process.exit(1);
  }
  if (file.endsWith('.js') || file.endsWith('.cjs')) return require(file);
  const txt = fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '');
  try { return JSON.parse(txt); } catch (e) { console.error('[build] Invalid JSON in ' + file + ': ' + e.message); process.exit(1); }
}

const config = loadConfig();

marked.use({ gfm: true, breaks: false });

/* ------------------------------------------------------------------ */
/* small utilities                                                     */
/* ------------------------------------------------------------------ */
function escapeHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function stripInline(s) {
  return s
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/<https?:\/\/[^>]+>/g, '')
    .replace(/<[^>]+>/g, '')
    .replace(/[*_`~]/g, '')
    .replace(/\\([\\`*_{}\[\]()#+\-.!])/g, '$1')
    .replace(/\s+/g, ' ')
    .trim();
}

function clip(s, n) {
  if (s.length <= n) return s;
  const cut = s.slice(0, n);
  const m = cut.match(/^.*[。！？；.!?;]/);
  return m && m[0].length >= n * 0.55 ? m[0] : cut.replace(/[，,、：:\s]+$/, '') + '…';
}

function decodeEntities(s) {
  return s
    .replace(/&nbsp;/g, ' ')
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&')
    .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(+d))
    .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)));
}

function htmlToText(html) {
  return decodeEntities(
    html.replace(/<(script|style)[\s\S]*?<\/\1>/gi, ' ')
      .replace(/<\/(p|div|h[1-6]|li|tr|blockquote|pre|table|ul|ol)>/gi, '\n')
      .replace(/<br\s*\/?>/gi, '\n')
      .replace(/<[^>]+>/g, ' ')
  ).replace(/[ \t\u00a0]+/g, ' ').replace(/\n\s*\n+/g, '\n').trim();
}

function countWords(text) {
  const cjk = (text.match(/[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/g) || []).length;
  const latin = (text.replace(/[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/g, ' ').match(/[A-Za-z0-9_]+/g) || []).length;
  return cjk + latin;
}

function naturalCompare(a, b) {
  return a.localeCompare(b, 'zh-CN', { numeric: true, sensitivity: 'base' });
}

/* ------------------------------------------------------------------ */
/* site + groups                                                       */
/* ------------------------------------------------------------------ */
const folderName = path.basename(ROOT);
const site = Object.assign({
  lang: 'zh-CN',
  title: folderName,
  subtitle: 'Markdown Reading Library',
  pageTitle: folderName + ' · 阅读手册',
  description: '',
  brand: (folderName.match(/[A-Za-z]/) || [folderName[0] || 'M'])[0].toUpperCase(),
  eyebrow: 'Reading Library',
  heroPrefix: '',
  heroHighlight: folderName,
  heroDesc: '把散落在文件夹里的 Markdown 文档，整理成一套可检索、可离线阅读的现代阅读站。',
  stats: [],
  docsLabel: '篇文档',
  wordsLabel: '万字',
  footer: '本地静态页面 · 内容来自同目录 Markdown · 支持离线阅读'
}, config.site || {});

const configuredGroups = Array.isArray(config.groups) && config.groups.length
  ? config.groups
  : [{ id: 'all', name: '全部章节', en: 'LIBRARY', desc: '全部文档', order: 0 }];

const idMap = Array.isArray(config.idMap) ? config.idMap : [];
const summaryOverrides = config.summaries || {};
const titleOverrides = config.titles || {};

function groupIdOf(g) { return g.id || g.name; }

function matchGroupByPrefix(file) {
  for (const g of configuredGroups) {
    for (const rule of g.match || []) {
      if (typeof rule === 'string' && file.startsWith(rule)) return g;
    }
  }
  return null;
}

function classify(file) {
  // 1) numeric prefix: 01｜xxx / 01. xxx / 01-xxx ...
  const nm = file.match(/^(\d{1,3})\s*[｜|.、\-_：:]\s*/);
  if (nm) {
    const n = parseInt(nm[1], 10);
    let g = null;
    for (const cand of configuredGroups) {
      for (const rule of cand.match || []) {
        if (rule && typeof rule === 'object' && Array.isArray(rule.num) && n >= rule.num[0] && n <= rule.num[1]) { g = cand; break; }
      }
      if (g) break;
    }
    if (!g) g = configuredGroups[configuredGroups.length - 1];
    return { group: groupIdOf(g), num: String(n).padStart(2, '0'), order: n, id: 'd' + String(n).padStart(2, '0') };
  }
  // 2) explicit idMap entry by filename prefix
  const im = idMap.find(m => typeof m.match === 'string' && file.startsWith(m.match));
  if (im) {
    const g = im.group
      ? configuredGroups.find(x => groupIdOf(x) === im.group) || configuredGroups[0]
      : matchGroupByPrefix(file) || configuredGroups[0];
    return { group: groupIdOf(g), num: im.num || '·', order: im.order != null ? im.order : 500, id: im.id || 'doc-' + Math.abs(hash(file)) };
  }
  // 3) group by filename prefix
  const g = matchGroupByPrefix(file);
  if (g) {
    const known = (config.idSlugs || {})[file] || null;
    return { group: groupIdOf(g), num: '·', order: 600, id: known || ('doc-' + Math.abs(hash(file))) };
  }
  // 4) fallback
  const fallback = configuredGroups.find(x => x.id === config.defaultGroup) || configuredGroups[configuredGroups.length - 1];
  return { group: groupIdOf(fallback), num: '·', order: 900, id: 'doc-' + Math.abs(hash(file)) };
}

function hash(s) {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return h;
}

/* ------------------------------------------------------------------ */
/* parse markdown files                                                */
/* ------------------------------------------------------------------ */
const files = fs.readdirSync(ROOT).filter(f => f.toLowerCase().endsWith('.md')).sort(naturalCompare);
if (!files.length) {
  console.error(`[build] No .md files found in ${ROOT}\n        Pass the folder that contains the Markdown files: --root <dir> (or set BOOK_ROOT).`);
  process.exit(1);
}
const docs = [];

for (const file of files) {
  const raw = fs.readFileSync(path.join(ROOT, file), 'utf8').replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
  const meta = classify(file);
  const base = file.replace(/\.md$/i, '');
  const lines = raw.split('\n');

  // --- H1 -> title
  let h1 = '', h1Index = -1;
  for (let i = 0; i < lines.length; i++) {
    if (/^#\s+/.test(lines[i])) { h1 = lines[i].replace(/^#\s+/, ''); h1Index = i; break; }
  }
  let title = stripInline(h1).replace(/\s*：\s*/g, '：').replace(/\s+/g, ' ').trim() || stripInline(base);
  if (titleOverrides[meta.id]) title = titleOverrides[meta.id];

  // --- summary: config override -> "> 释题：..." -> first usable paragraph
  let summary = '', summaryInBody = false;
  if (summaryOverrides[meta.id]) {
    summary = summaryOverrides[meta.id];
  } else {
    const head = lines.slice(0, Math.min(lines.length, 40));
    for (let i = 0; i < head.length; i++) {
      if (/^>\s*.*释题/.test(head[i])) {
        const q = [head[i]];
        let j = i + 1;
        while (j < head.length && /^>/.test(head[j])) { q.push(head[j]); j++; }
        summary = stripInline(q.join(' ')).replace(/^>\s*/, '').replace(/^释题[：:]\s*/, '').trim();
        summaryInBody = true;
        break;
      }
    }
  }
  if (summary) summary = clip(summary, 110);
  if (!summary) {
    const body = h1Index >= 0 ? lines.slice(h1Index + 1) : lines;
    const blocks = body.join('\n').split(/\n\s*\n/);
    for (const b of blocks) {
      const t = b.trim();
      if (!t) continue;
      if (/^(#|!\[|>|\||```|[-*+]\s|\d+[.)、]\s|<)/.test(t)) continue;
      const plain = stripInline(t).replace(/^你好，我是[^。！？\s]{1,12}[。，,！!]?\s*/, '').trim();
      if (plain.length < 14) continue;
      summary = clip(plain, 84);
      break;
    }
  }
  if (!summary) summary = clip(stripInline(title), 84);

  // --- markdown body (drop H1)
  const bodyLines = lines.slice();
  if (h1Index >= 0) bodyLines.splice(h1Index, 1);
  let md = bodyLines.join('\n');

  // local images that are not shipped with the folder would render broken -> drop them
  const dropMissingLocalImages = config.keepLocalImages !== true;
  if (dropMissingLocalImages) {
    md = md.replace(/^[ \t]*!\[[^\]]*\]\((?!https?:\/\/)[^)]*\)[ \t]*$/gm, '');
    md = md.replace(/!\[[^\]]*\]\((?!https?:\/\/)[^)]*\)/g, '');
  }

  let html = marked.parse(md);

  // remote images: lazy load, no referrer (hotlink friendly), hide if they fail
  html = html.replace(/<img\s+([^>]*?)>/g, (m, attrs) => {
    const a = attrs.replace(/\s*loading="[^"]*"/g, '').replace(/\s*referrerpolicy="[^"]*"/g, '');
    return `<img ${a} loading="lazy" referrerpolicy="no-referrer" decoding="async" onerror="this.style.display='none'">`;
  });
  html = html.replace(/<p>\s*<\/p>/g, '');

  // external links open in a new tab
  html = html.replace(/<a\s+href="(https?:\/\/[^"]+)"([^>]*)>/g, (m, href, rest) => {
    const r = rest.replace(/\s*target="[^"]*"/g, '').replace(/\s*rel="[^"]*"/g, '');
    return `<a href="${href}"${r} target="_blank" rel="noopener noreferrer">`;
  });

  // tables -> horizontal scroll wrapper
  html = html.replace(/<table>/g, '<div class="table-wrap"><table>').replace(/<\/table>/g, '</table></div>');

  // heading ids + table of contents (h2 / h3)
  const toc = [];
  let sec = 0;
  html = html.replace(/<h([23])>([\s\S]*?)<\/h\1>/g, (m, lvl, inner) => {
    sec++;
    const id = 'sec-' + sec;
    toc.push({ id, text: decodeEntities(inner.replace(/<[^>]+>/g, '')).trim(), level: +lvl });
    return `<h${lvl} id="${id}">${inner}</h${lvl}>`;
  });

  // code blocks -> language label + copy button
  html = html.replace(/<pre><code( class="language-([^"]+)")?>([\s\S]*?)<\/code><\/pre>/g, (m, cls, lang, code) => {
    const label = lang && lang !== 'plain' && lang !== 'plaintext' ? lang : '';
    return `<div class="code-block">${label ? `<span class="code-lang">${label}</span>` : ''}<button class="code-copy" type="button" aria-label="复制代码">复制</button><pre><code${cls || ''}>${code}</code></pre></div>`;
  });

  const text = htmlToText(html);
  const words = countWords(text);
  const minutes = Math.max(1, Math.round(words / 400));

  docs.push({
    id: meta.id,
    num: meta.num,
    order: meta.order,
    group: meta.group,
    title,
    summary,
    summaryInBody,
    html,
    toc,
    text: text.replace(/\s+/g, ' '),
    words,
    minutes,
    pdf: fs.existsSync(path.join(ROOT, base + '.pdf')) ? encodeURI(base + '.pdf') : null,
    audio: fs.existsSync(path.join(ROOT, base + '.mp3')) ? encodeURI(base + '.mp3') : null,
    _file: file
  });
}

// stable ordering: group order -> in-group order -> title
const groupOrder = new Map(configuredGroups.map((g, i) => [groupIdOf(g), i]));
docs.sort((a, b) =>
  ((groupOrder.get(a.group) ?? 999) - (groupOrder.get(b.group) ?? 999)) ||
  (a.order - b.order) ||
  naturalCompare(a._file, b._file)
);

// unique ids (in case of collisions)
const seen = new Set();
for (const d of docs) {
  let id = d.id, k = 2;
  while (seen.has(id)) id = d.id + '-' + (k++);
  d.id = id; seen.add(id);
}
docs.forEach(d => delete d._file);

const groups = configuredGroups
  .map(g => ({ id: groupIdOf(g), name: g.name, en: g.en || '', desc: g.desc || '' }))
  .filter(g => docs.some(d => d.group === g.id));

/* ------------------------------------------------------------------ */
/* report                                                              */
/* ------------------------------------------------------------------ */
const totalWords = docs.reduce((s, d) => s + d.words, 0);
console.log(`[build] root: ${ROOT}`);
console.log(`[build] docs: ${docs.length}, groups: ${groups.length}, words: ${totalWords} (${(totalWords / 10000).toFixed(1)} 万)`);
for (const g of groups) {
  const items = docs.filter(d => d.group === g.id);
  console.log(`\n## ${g.name} (${g.id}) — ${items.length}`);
  for (const d of items) {
    console.log(`  ${String(d.num).padEnd(4)} ${d.id.padEnd(18)} ${d.minutes}min  toc:${String(d.toc.length).padEnd(2)} ${d.audio ? 'A' : '-'}${d.pdf ? 'P' : '-'}  ${d.title}`);
    console.log(`       summary: ${d.summary}${d.summaryInBody ? '  [释题 / in body]' : ''}`);
  }
}
if (STATS_ONLY) process.exit(0);

/* ------------------------------------------------------------------ */
/* fill template + embed data                                          */
/* ------------------------------------------------------------------ */
const template = fs.readFileSync(TEMPLATE, 'utf8');
const staticStats = (site.stats || []).map(s =>
  `<div><b>${escapeHtml(s.value)}</b><span>${escapeHtml(s.label)}</span></div>`
).join('\n        ');

const tokens = {
  LANG: escapeHtml(site.lang || 'zh-CN'),
  PAGE_TITLE: escapeHtml(site.pageTitle || site.title),
  META_DESCRIPTION: escapeHtml(site.description || htmlToText(String(site.heroDesc || site.title))),
  BRAND: escapeHtml(site.brand || ''),
  SITE_TITLE: escapeHtml(site.title || ''),
  SITE_SUBTITLE: escapeHtml(site.subtitle || ''),
  EYEBROW: escapeHtml(site.eyebrow || ''),
  HERO_PREFIX: escapeHtml(site.heroPrefix || ''),
  HERO_HIGHLIGHT: escapeHtml(site.heroHighlight || site.title || ''),
  HERO_DESC: String(site.heroDesc || ''),
  STATIC_STATS: staticStats,
  DOCS_LABEL: escapeHtml(site.docsLabel || '篇文档'),
  WORDS_LABEL: escapeHtml(site.wordsLabel || '万字'),
  FOOTER: escapeHtml(site.footer || '')
};

let out = template.replace(/\{\{([A-Z_]+)\}\}/g, (m, key) => (key in tokens ? tokens[key] : m));

const DATA = {
  site: {
    title: site.title,
    pageTitle: site.pageTitle || site.title,
    subtitle: site.subtitle
  },
  groups,
  docs
};
const json = JSON.stringify(DATA).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
if (!out.includes('/*__DATA__*/null')) { console.error('[build] template is missing /*__DATA__*/null placeholder'); process.exit(1); }
out = out.replace('/*__DATA__*/null', () => json);

fs.writeFileSync(OUT, out, 'utf8');
console.log(`\n[build] written ${OUT} (${(Buffer.byteLength(out) / 1024 / 1024).toFixed(2)} MB)`);
