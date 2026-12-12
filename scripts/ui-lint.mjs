#!/usr/bin/env node
// Kiểm tra tĩnh các rule cơ học trong UI_RULES.md.
// Dùng: node scripts/ui-lint.mjs [thư mục src] [--verbose]
// Bỏ qua một dòng: thêm "ui-lint-ignore" vào dòng đó (comment).
import fs from "node:fs";
import path from "node:path";
import { spacingRules, tightSiblings } from './ui-spacing.mjs';

const args = process.argv.slice(2);
const verbose = args.includes("--verbose");
const root = path.resolve(args.find((a) => !a.startsWith("--")) ?? "src");

const walk = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "node_modules" ? [] : walk(p);
    return /\.(tsx?|css)$/.test(e.name) ? [p] : [];
  });

const hits = {}; // rule -> [{file, line, text}]
const add = (rule, file, line, text) =>
  (hits[rule] ??= []).push({ file: path.relative(root, file), line, text: text.trim().slice(0, 110) });

// Thay {expr} trong JSX/template bằng "X" để regex không đọc nhầm code.
const flatten = (s) => {
  let prev;
  do { prev = s; s = s.replace(/\$?\{[^{}<>]*\}/g, "X"); } while (s !== prev);
  return s;
};

// T8: " - " làm dấu ngăn trong chuỗi chữ hoặc chữ JSX. Phép trừ nằm trong {…} đã bị flatten.
const spacedHyphen = (line) => {
  const flat = flatten(line);
  if (!/ - /.test(flat) || /formula:/.test(flat)) return false;
  if ((flat.match(/(["'`])(?:(?!\1).)*\1/g) ?? []).some((text) => / - /.test(text))) return true;
  if (/<[A-Za-z][^<>]*>[^<>]* - [^<>]*</.test(flat)) return true;
  return !/[=;()<>]|\w\.\w/.test(flat) && /[\p{L}X]/u.test(flat);
};

const hexRe = /#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b/g;

const files = walk(root);
const spacing = files.filter(f => f.endsWith('.css')).flatMap(f => spacingRules(fs.readFileSync(f, 'utf8')));
for (const file of files) {
  const isCss = file.endsWith(".css");
  const source = fs.readFileSync(file, "utf8");
  if (file.endsWith('.tsx')) {
    for (const { line, text } of tightSiblings(source, spacing)) add('U8 stacked text without spacing', file, line, text);
  }
  const lines = source.split(/\r?\n/);
  let inRoot = false, inBlockComment = false;

  lines.forEach((raw, i) => {
    const n = i + 1;
    if (raw.includes("ui-lint-ignore")) return;
    let line = raw;

    // bỏ comment
    if (inBlockComment) { if (line.includes("*/")) { inBlockComment = false; line = line.slice(line.indexOf("*/") + 2); } else return; }
    line = line.replace(/\/\*.*?\*\//g, "");
    if (line.includes("/*") && !line.includes("*/")) { inBlockComment = true; line = line.slice(0, line.indexOf("/*")); }
    if (!isCss) line = line.replace(/(^|\s)\/\/.*$/, "$1");
    if (!line.trim()) return;

    if (isCss) {
      if (/^:root\b/.test(line.trim())) inRoot = true;
      if (inRoot && line.includes("}")) { inRoot = false; }
    }

    // T7: dấu chấm giữa làm dấu ngăn, kể cả khi viết bằng mã thoát
    if (/\u00b7|\\u00b7|\\xb7|&middot;|&#183;|&#xb7;/i.test(line)) add("T7 middle dot", file, n, raw);

    // T8: gạch ngang có khoảng cách làm dấu ngăn
    if (!isCss && spacedHyphen(line)) add("T8 spaced hyphen", file, n, raw);

    // T1: em dash và en dash
    if (/[—–]/.test(line)) add("T1 em/en dash", file, n, raw);

    if (!isCss) {
      const flat = flatten(line);
      const isCode = /^\s*(const|let|var|return|if|else|import|export|function|type|for|while|case)\b/.test(flat);
      const looksText = !isCode && (/["'`>]/.test(flat) || /^\s*[\p{L}\d/]/u.test(flat)) && !/Math\.|\.length|\.width|\.height|bounds\.|\) \* /.test(flat);
      // T2: "a / b" (có khoảng trắng hai bên dấu /)
      if (looksText && !/formula:/.test(line) && (/[\p{L}\d%X] \/ [\p{L}\dX]/u.test(flat) || /^\s*\/ [\p{L}\d]/u.test(flat))) add("T2 spaced slash", file, n, raw);
      // T3: dấu & trong chữ hiển thị
      if (looksText && /[\p{L}] &(?:amp;)? [\p{L}]/u.test(flat) && !/&&/.test(flat)) add("T3 ampersand", file, n, raw);
      // T4: ba chấm ASCII thay cho …
      if (looksText && /[\p{L}\d]\.\.\.(?=["'`<\s]|$)/u.test(flat)) add("T4 ascii ellipsis", file, n, raw);
      // S7: input date/time native
      if (/type=["'](date|time|datetime-local|month|week)["']/.test(line)) add("S7 native date/time input", file, n, raw);
      // C2: hex trong inline style
      if (/style=\{\{/.test(line) && hexRe.test(line)) add("C2 hex in inline style", file, n, raw);
      hexRe.lastIndex = 0;
    } else {
      // C2: hex ngoài :root
      if (!inRoot && !/^:root\b/.test(line.trim())) {
        const m = line.match(hexRe);
        if (m) add("C2 raw hex outside :root", file, n, raw);
      }
      if (/gradient\(/.test(line)) add("C3 gradient", file, n, raw);
      if (/text-transform:\s*uppercase/.test(line)) add("T5 uppercase", file, n, raw);
      const fs_ = line.match(/font-size:\s*(\d+(?:\.\d+)?)px/);
      if (fs_ && Number(fs_[1]) < 11) add("C4 font-size < 11px", file, n, raw);
      if (/outline[^;]*var\(--green\)/.test(line)) add("S9 focus uses semantic green", file, n, raw);
      if (/!important/.test(line)) add("C6 !important", file, n, raw);
      if (/--cobalt/.test(line)) add("C1 legacy --cobalt token", file, n, raw);
    }
  });

  // S1: rule CSS riêng cho select ngoài styles-controls.css
  if (isCss && !/styles-controls\.css$/.test(file)) {
    const css = fs.readFileSync(file, "utf8").replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " "));
    for (const m of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const sel = m[1].trim().replace(/\s+/g, " ");
      const isReset = /^(?:(?:button|input|textarea|select|a)\s*,?\s*)+$/.test(sel);
      if (!isReset && /(?:^|[\s,>+~(])select(?![\w-])/.test(sel) && !/::selection|:focus/.test(sel) && /(height|padding|font|border|background)/.test(m[2])) {
        const line = css.slice(0, m.index + m[1].length - m[1].trimStart().length).split("\n").length + 1;
        add("S1 select styled outside styles-controls.css", file, line, sel);
      }
    }
  }
}

const order = Object.keys(hits).sort();
let total = 0;
console.log(`ui-lint: ${root}\n`);
for (const rule of order) {
  const list = hits[rule];
  total += list.length;
  const files = new Set(list.map((h) => h.file)).size;
  console.log(`${rule.padEnd(46)} ${String(list.length).padStart(4)} chỗ, ${files} file`);
  if (verbose || list.length <= 12) for (const h of list) console.log(`    ${h.file}:${h.line}  ${h.text}`);
}
console.log(`\nTổng: ${total}`);
process.exit(total ? 1 : 0);
