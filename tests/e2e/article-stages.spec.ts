import { test, expect } from '@playwright/test';
import { articleGroup, articleGroupForFilter } from '../../src/features/articles/state';
import type { Article } from '../../src/types';

test('article categories separate drafts, approvals, issues, refreshes and approved articles', () => {
  const base = {
    status: 'review', aiDisclosure: true, contentVersion: 1, contentHash: 'v1',
    verification: { complete: true, contentVersion: 1, contentHash: 'v1' },
    claims: [{ checked: true, verdict: 'supported' }], approvalReasons: [],
  } as unknown as Article;
  const cases: [Partial<Article>, string][] = [
    [{ status: 'draft' }, 'drafting'],
    [{ status: 'writing' }, 'drafting'],
    [{}, 'approval'],
    [{ n5SubmissionId: 'submission' }, 'approval'],
    [{ claims: [] }, 'issues'],
    [{ status: 'failed' }, 'issues'],
    [{ status: 'rejected' }, 'issues'],
    [{ status: 'published', approvalCurrent: true }, 'published'],
    [{ status: 'published', approvalCurrent: false }, 'refresh'],
    [{ status: 'published', approvalCurrent: true,
      wordpressPublication: { current: true } as Article['wordpressPublication'] }, 'wordpress'],
    [{ status: 'published', approvalCurrent: true,
      wordpressPublication: { current: false } as Article['wordpressPublication'] }, 'published'],
    [{ status: 'published', approvalCurrent: false,
      wordpressPublication: { current: true } as Article['wordpressPublication'] }, 'refresh'],
    [{ status: 'published', approvalCurrent: true,
      refreshProposal: { status: 'pending', requiresWriter: false } as Article['refreshProposal'] }, 'refresh'],
    [{ status: 'published', approvalCurrent: true,
      refreshProposal: { status: 'pending', requiresWriter: true } as Article['refreshProposal'] }, 'refresh'],
  ];
  for (const [patch, expected] of cases) {
    expect(articleGroup({ ...base, ...patch }), JSON.stringify(patch)).toBe(expected);
  }
});

test('sidebar shortcuts distinguish UC08 from draft approval and approved articles', () => {
  expect(articleGroupForFilter('submitted')).toBe('approval');
  expect(articleGroupForFilter('review')).toBe('refresh');
  expect(articleGroupForFilter('published')).toBe('published');
  expect(articleGroupForFilter('wordpress')).toBe('wordpress');
  expect(articleGroupForFilter('failed')).toBe('issues');
});
