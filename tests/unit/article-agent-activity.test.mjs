import { test } from 'node:test';
import assert from 'node:assert/strict';
import { activeArticleAgents } from '../../src/features/articles/articleAgents.ts';

const event = (node, kind, activityId = 'run') => ({ node, kind, activityId });
const article = (trace, extra = {}) => ({ status: 'writing', activityId: 'run', trace, ...extra });

test('concurrent agents remain active until each task completes', () => {
  const trace = [event('writer', 'started'), event('web-search', 'started')];
  assert.deepEqual([...activeArticleAgents(article(trace), true)].sort(), ['research', 'writer']);
  trace.push(event('web-search', 'completed'));
  assert.deepEqual([...activeArticleAgents(article(trace), true)], ['writer']);
  trace.push(event('writer', 'completed'));
  assert.deepEqual([...activeArticleAgents(article(trace, { status: 'checking', activeActivity: { node: 'fact-check' } }), true)], ['check']);
});

test('retried nodes do not remain active after their successful completion', () => {
  const trace = [event('writer', 'started'), event('writer', 'started'), event('writer', 'completed')];
  const current = article(trace, { status: 'checking', activeActivity: { node: 'fact-check' } });
  assert.deepEqual([...activeArticleAgents(current, true)], ['check']);
});

test('old activities and terminal articles cannot keep agents working', () => {
  const item = article([event('web-search', 'started', 'old')], { activeActivity: { node: 'editor' } });
  assert.deepEqual([...activeArticleAgents(item, true)], ['editor']);
  assert.deepEqual([...activeArticleAgents(item, false)], []);
  assert.deepEqual([...activeArticleAgents(undefined, true)], []);
});

test('live parallel nodes display Writer and Fact-checker together', () => {
  const current = article([], { activeActivity: { node: 'writer', runningNodes: ['writer', 'claim-extraction'] } });
  assert.deepEqual([...activeArticleAgents(current, true)].sort(), ['check', 'writer']);
});
