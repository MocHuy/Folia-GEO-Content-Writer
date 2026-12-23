import {test, expect} from '@playwright/test';
import {computeAgentTiming} from '../../src/features/articles/agentTiming';
import type {Article} from '../../src/types';

test('parallel work and idle gaps do not inflate the total timer', () => {
  const article = {activityId:'run', agentTiming:{runId:'run',spans:[
    ['research',0,10000],['curator',2000,6000],['writer',20000,25000],
  ]}} as Article;
  const timing = computeAgentTiming(article,false,50000)!;
  expect(timing.total).toBe(15000);
  expect(timing.agents.research).toBe(6000);
  expect(timing.agents.curator).toBe(4000);
  expect(timing.agents.writer).toBe(5000);
});

test('a live agent advances, stops after completion and resets for a new run', () => {
  const article = {activityId:'run', agentTiming:{runId:'run',spans:[['writer',0,2000]]},
    activeActivity:{agentTiming:{runId:'run',spans:[['writer',0,2000]],active:[['check',5000]]}}} as Article;
  expect(computeAgentTiming(article,true,8000)?.total).toBe(5000);
  expect(computeAgentTiming(article,true,9000)?.working.has('check')).toBe(true);
  expect(computeAgentTiming(article,false,9000)?.total).toBe(2000);
  expect(computeAgentTiming({...article,activityId:'next'},true,9000)?.total).toBe(0);
  expect(computeAgentTiming(undefined,false,9000)).toBeNull();
});
