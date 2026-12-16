import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sidebarIsPinned } from '../../src/features/dashboard/sidebarMode.ts';

test('automatic mode opens navigation pages and compacts articles', () => {
  assert.equal(sidebarIsPinned('auto', false), true);
  assert.equal(sidebarIsPinned('auto', true), false);
});

test('the article starts compact, including paused and completed drafts', () => {
  assert.equal(sidebarIsPinned('auto', true), false);
  assert.equal(sidebarIsPinned('collapsed', true), false);
});

test('explicit pin and collapse choices apply to every page', () => {
  assert.equal(sidebarIsPinned('pinned', false), true);
  assert.equal(sidebarIsPinned('pinned', true), true);
  assert.equal(sidebarIsPinned('collapsed', false), false);
  assert.equal(sidebarIsPinned('collapsed', true), false);
});
