import { test } from 'node:test';
import assert from 'node:assert/strict';
import { needsAttention, readyToSubmit, waitingForReview, articleStateLabel } from '../../src/features/articles/state.ts';

const valid = {
  status: 'review', aiDisclosure: true, contentVersion: 2, contentHash: 'current',
  verification: { complete: true, contentVersion: 2, contentHash: 'current' },
  claims: [{ checked: true, verdict: 'supported' }], validationIssues: [], approvalReasons: [],
};
test('review status with unresolved claims belongs only to attention even after submission', () => {
  const article = { ...valid, n5SubmissionId: 'submission', claims: [{ checked: true, verdict: 'uncertain' }] };
  assert.equal(needsAttention(article), true);
  assert.equal(waitingForReview(article), false);
  assert.equal(readyToSubmit(article), false);
  assert.equal(articleStateLabel(article), 'Cần xử lý');
});
test('ready drafts move from ready to waiting only after submission', () => {
  assert.equal(readyToSubmit(valid), true);
  assert.equal(waitingForReview(valid), false);
  const submitted = { ...valid, n5SubmissionId: 'submission' };
  assert.equal(waitingForReview(submitted), true);
  assert.equal(readyToSubmit(submitted), false);
  assert.equal(needsAttention(submitted), false);
  assert.equal(articleStateLabel(submitted), 'Chờ duyệt');
});
test('stale verification sends a submitted article back to attention', () => {
  const article = { ...valid, n5SubmissionId: 'submission', contentVersion: 3 };
  assert.equal(waitingForReview(article), false);
  assert.equal(needsAttention(article), true);
});
test('a published refresh proposal waits for reviewer only when writer has finished', () => {
  const article = { ...valid, status: 'published', approvalCurrent: true,
    refreshProposal: { status: 'pending', requiresWriter: false } };
  assert.equal(waitingForReview(article), true);
  assert.equal(needsAttention(article), false);
  assert.equal(articleStateLabel(article), 'Chờ duyệt làm mới');
  for (const proposal of [{status:'rejected',requiresWriter:false}, {status:'approved',requiresWriter:false}, {status:'pending',requiresWriter:true}]) {
    assert.equal(waitingForReview({...article,refreshProposal:proposal}), false);
  }
});
test('rejected, failed and outdated published articles remain in attention', () => {
  for (const status of ['rejected','failed','paused_by_budget','failed_budget','published']) {
    const article = {...valid,status,approvalCurrent:false};
    assert.equal(needsAttention(article),true);
    assert.equal(waitingForReview(article),false);
  }
});
