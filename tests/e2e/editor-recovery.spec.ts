import { test, expect } from '@playwright/test';

test('writer resumes only editor after connection failure, reviewer cannot resume', async ({ page, browser, baseURL }) => {
  await page.request.post('/api/auth/login', { data: { username: 'user', password: '123' } });
  const state = await (await page.request.get('/api/workspace')).json();
  const saved = structuredClone(state.articles.find((a: { id: string }) => a.id === 'a3'));
  const article = { ...saved, engine: 'ai', model: 'offline-fixture', writerContractVersion: 1,
    status: 'failed', stageIndex: 2, runCallCount: 24,
    lastFailure: { stage: 'editor', code: 'connection' }, lastError: 'Biên tập toàn bài: mất kết nối giả lập.' };
  const stubWorkspace = async (route: import('@playwright/test').Route) => {
    const response = await route.fetch();
    const workspace = await response.json();
    workspace.ai = { ...workspace.ai, configured: true, model: 'offline-fixture' };
    workspace.articles = workspace.articles.map((a: { id: string }) => a.id === article.id ? article : a);
    await route.fulfill({ response, json: workspace });
  };
  await page.route('**/api/workspace', stubWorkspace);
  let editorRequests = 0;
  await page.route('**/api/articles/a3/editor', async route => {
    editorRequests++;
    expect(route.request().postDataJSON()).toEqual({});
    article.status = 'checking';
    article.runCallCount = 0;
    await route.fulfill({ json: article });
  });
  await page.route('**/api/articles/a3/run', () => { throw new Error('Must not restart the entire article'); });
  await page.goto('/#articles/a3');
  await expect(page.getByRole('alert').filter({ hasText: 'Biên tập toàn bài: mất kết nối giả lập.' })).toBeVisible();
  const resume = page.getByRole('button', { name: 'Tiếp tục biên tập', exact: true });
  await expect(resume).toBeEnabled();
  await expect(page.getByText(/Bản thảo và kết quả kiểm chứng được giữ lại/)).toBeVisible();
  await resume.click();
  await expect(resume).toHaveCount(0);
  expect(editorRequests).toBe(1);
  expect(article.content).toEqual(saved.content);
  expect(article.verification).toEqual(saved.verification);
  article.status = 'failed';
  const reviewer = await browser.newContext({ baseURL });
  try {
    const login = await reviewer.request.post('/api/auth/login', { data: { username: 'user2', password: '123' } });
    expect(login.ok()).toBeTruthy();
    const reviewPage = await reviewer.newPage();
    await reviewPage.route('**/api/workspace', stubWorkspace);
    await reviewPage.goto('/#articles/a3');
    await expect(reviewPage.getByRole('heading', { name: article.title, exact: true })).toBeVisible();
    await expect(reviewPage.getByRole('button', { name: 'Tiếp tục biên tập', exact: true })).toHaveCount(0);
    await reviewPage.unrouteAll({ behavior: 'wait' });
  } finally {
    await reviewer.close();
    await page.unrouteAll({ behavior: 'wait' });
  }
});
