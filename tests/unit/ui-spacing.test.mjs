import assert from 'node:assert/strict';
import { test } from 'node:test';
import { spacingRules, tightSiblings } from '../../scripts/ui-spacing.mjs';

const notice = '<section className="notice"><h1>Tiêu đề</h1>\n<p>Mô tả</p>\n<button>Quay lại</button></section>';
const lines = (css, source = notice) => tightSiblings(source, spacingRules(css)).map(issue => issue.line);

test('flags both missing gaps; button padding and horizontal margins do not count', () => {
  assert.deepEqual(lines('button { padding: 8px; } .notice p { margin: 0 12px; }'), [2, 3]);
  assert.deepEqual(lines('.other { display: grid; gap: 8px; }'), [2, 3]);
});

test('recognizes stack gap or spacing on the corresponding sibling only', () => {
  assert.deepEqual(lines('.notice { display: grid; gap: 8px; }'), []);
  assert.deepEqual(lines('.notice > p + p { margin-top: 8px; }'), [2, 3]);
  assert.deepEqual(lines('.notice > h1 + p { margin-block-start: 8px; } .notice > p + button { margin-top: 16px; }'), []);
  assert.deepEqual(lines('.notice > h1 { margin: 0 0 8px; }'), [3]);
});

test('respects line-local suppression and avoids guessing conditional siblings', () => {
  assert.deepEqual(lines('', notice.replace('Mô tả', 'Mô tả{/* ui-lint-ignore */}')), [3]);
  assert.deepEqual(lines('', '<section>{ready && <p>OK</p>}{!ready && <p>Chờ</p>}</section>'), []);
});
