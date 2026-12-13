import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sidebarIsPinned } from '../../src/features/dashboard/sidebarMode.ts';

test('all pages outside the article always keep their sidebar pinned', () => {
  for (const mode of ['auto', 'pinned', 'collapsed']) {
    assert.equal(sidebarIsPinned(mode, false), true);
  }
});

test('the article starts compact, including paused and completed drafts', () => {
  assert.equal(sidebarIsPinned('auto', true), false);
  assert.equal(sidebarIsPinned('collapsed', true), false);
});

test('the user may manually pin the current article visit', () => {
  assert.equal(sidebarIsPinned('pinned', true), true);
});
