import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readSidebarMode, sidebarIsPinned } from '../../src/features/dashboard/sidebarMode.ts';

test('automatic sidebar opens Home and collapses any article, including a paused draft', () => {
  assert.equal(readSidebarMode(null, null), 'auto');
  assert.equal(sidebarIsPinned('auto', false), true);
  assert.equal(sidebarIsPinned('auto', true), false);
});

test('manual pin and collapse work independently of the current page', () => {
  for (const articleOpen of [false, true]) {
    assert.equal(sidebarIsPinned('pinned', articleOpen), true);
    assert.equal(sidebarIsPinned('collapsed', articleOpen), false);
  }
});

test('saved modes preserve manual choices and migrate the previous pin setting', () => {
  assert.equal(readSidebarMode('collapsed', 'true'), 'collapsed');
  assert.equal(readSidebarMode('pinned', 'false'), 'pinned');
  assert.equal(readSidebarMode(null, 'true'), 'pinned');
  assert.equal(readSidebarMode(null, 'false'), 'collapsed');
  assert.equal(readSidebarMode('invalid', null), 'auto');
});
