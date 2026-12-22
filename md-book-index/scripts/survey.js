#!/usr/bin/env node
/**
 * survey.js — quick reconnaissance of a Markdown source folder before writing a config.
 *
 * Usage: node scripts/survey.js [--root <dir>] [--json]
 *
 * Reports counts of .md files, same-named .pdf/.mp3 assets, headings, 释题-style lead
 * summaries, code fences, tables, image references (remote vs local), numeric-prefix
 * filenames and sample titles. No dependencies, never writes anything.
 */
'use strict';

const fs = require('fs');
const path = require('path');

let rootArg = process.cwd();
let asJson = false;
const argv = process.argv.slice(2);
for (let i = 0; i < argv.length; i++) {
  if (argv[i] === '--root') rootArg = argv[++i];
  else if (argv[i] === '--json') asJson = true;
  else if (argv[i] === '--help' || argv[i] === '-h') {
    console.log('Usage: node scripts/survey.js [--root <dir>] [--json]');
    process.exit(0);
  }
}
const ROOT = path.resolve(rootArg);
if (!fs.existsSync(ROOT)) {
  console.error('[survey] folder not found: ' + ROOT);
  process.exit(1);
}

const natural = (a, b) => a.localeCompare(b, 'zh-CN', { numeric: true, sensitivity: 'base' });
const allFiles = fs.readdirSync(ROOT);
const fileSet = new Set(allFiles);
const files = allFiles.filter(f => /\.md$/i.test(f)).sort(natural);
if (!files.length) {
  console.error('[survey] no .md files in ' + ROOT);
  process.exit(1);
}

function countWords(text) {
  const cjk = (text.match(/[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/g) || []).length;
  const latin = (text.replace(/[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/g, ' ').match(/[A-Za-z0-9_]+/g) || []).length;
  return cjk + latin;
}
function clip(s, n) { return s.length > n ? s.slice(0, n) + '…' : s; }
function stripMd(s) {
  return s.replace(/!\[[^\]]*\]\([^)]*\)/g, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[*_`~>#]/g, '').replace(/\s+/g, ' ').trim();
}

const report = {
  root: ROOT,
  counts: { md: files.length, pdf: 0, mp3: 0 },
  words: 0,
  features: { withH1: 0, with释题: 0, docsWithTables: 0, codeFenceLines: 0, images: 0, remoteImages: 0, localImages: 0 },
  filenamePatterns: { numericPrefix: 0, named: [] },
  docs: []
};

for (const file of files) {
  const base = file.replace(/\.md$/i, '');
  if (fileSet.has(base + '.pdf')) report.counts.pdf++;
  if (fileSet.has(base + '.mp3')) report.counts.mp3++;
  const raw = fs.readFileSync(path.join(ROOT, file), 'utf8').replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
  report.words += countWords(raw);

  const h1 = (raw.match(/^#\s+(.+)$/m) || [])[1] || '';
  if (h1) report.features.withH1++;
  const numMatch = file.match(/^(\d{1,3})\s*[｜|.、\-_：:]\s*/);
  if (numMatch) report.filenamePatterns.numericPrefix++;
  else report.filenamePatterns.named.push(file);

  // lead summary: first blockquote in the top 40 lines mentioning 释题
  let summary = '', summaryKind = '';
  const lines = raw.split('\n');
  for (let i = 0; i < Math.min(lines.length, 40); i++) {
    if (/^>\s*.*释题/.test(lines[i])) {
      const q = [lines[i]];
      let j = i + 1;
      while (j < lines.length && /^>/.test(lines[j])) { q.push(lines[j]); j++; }
      summary = stripMd(q.join(' ')).replace(/^释题[：:]\s*/, '');
      summaryKind = '释题';
      break;
    }
  }
  if (!summary) {
    const m = raw.match(/^>\s*(.+)$/m);
    if (m) { summary = clip(stripMd(m[1]), 60); summaryKind = 'blockquote'; }
  }
  if (summaryKind === '释题') report.features.with释题++;

  const tableRows = (raw.match(/^\s*\|.*\|\s*$/gm) || []).length;
  if (tableRows >= 2) report.features.docsWithTables++;
  const fences = (raw.match(/^\s*(?:>\s*)?```/gm) || []).length;
  report.features.codeFenceLines += fences;
  const imgs = [...raw.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)].map(m => m[1].trim());
  report.features.images += imgs.length;
  const local = imgs.filter(u => !/^https?:\/\//i.test(u)).length;
  report.features.localImages += local;
  report.features.remoteImages += imgs.length - local;

  report.docs.push({
    file,
    title: stripMd(h1) || base,
    pdf: fileSet.has(base + '.pdf'),
    mp3: fileSet.has(base + '.mp3'),
    summaryKind,
    summary: clip(summary, 70),
    codeFenceLines: fences,
    tableRows,
    images: imgs.length,
    localImages: local
  });
}

if (asJson) {
  console.log(JSON.stringify(report, null, 2));
  process.exit(0);
}

const f = report.features;
console.log(`[survey] ${ROOT}`);
console.log(`files   : ${report.counts.md} md | ${report.counts.pdf} pdf | ${report.counts.mp3} mp3 | ~${(report.words / 10000).toFixed(1)} 万字 (CJK + Latin tokens)`);
console.log(`features: ${f.withH1}/${files.length} have H1 | ${f.with释题} 释题 leads | tables in ${f.docsWithTables} docs | ${f.codeFenceLines} code fence lines | ${f.images} images (${f.remoteImages} remote, ${f.localImages} local)`);
console.log(`naming  : ${report.filenamePatterns.numericPrefix} numeric-prefixed, ${report.filenamePatterns.named.length} named`);
if (report.filenamePatterns.named.length) {
  console.log('named files (need idMap / prefix rules):');
  for (const n of report.filenamePatterns.named) console.log('  - ' + n);
  if (report.filenamePatterns.named.length > 25) console.log(`  … ${report.filenamePatterns.named.length - 25} more`);
}
console.log('\nfirst 12 documents:');
for (const d of report.docs.slice(0, 12)) {
  const flags = [d.pdf ? 'P' : '-', d.mp3 ? 'A' : '-', d.summaryKind || 'no-summary'].join(',');
  console.log(`  [${flags}] ${d.file}`);
  console.log(`      title  : ${clip(d.title, 70)}`);
  if (d.summary) console.log(`      summary: ${d.summary}`);
}
if (report.docs.length > 12) console.log(`  … ${report.docs.length - 12} more documents`);
console.log('\nnext: write a config (see presets/ and SKILL.md), then run build.js --stats-only');
