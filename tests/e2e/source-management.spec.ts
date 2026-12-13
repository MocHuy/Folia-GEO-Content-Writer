import { test, expect } from '@playwright/test';

test.use({ reducedMotion: 'reduce' });

test('compact source page supports sorting, pagination and contextual panels at desktop and mobile widths', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  const account = { username: `layout_${Date.now().toString(36)}`, password: 'Folia sample password 2026!' };
  await page.request.post('/api/__qa/account', { data: account });
  await page.request.post('/api/auth/login', { data: account });
  const room = await (await page.request.post('/api/newsrooms', { data: { name: 'Tòa soạn kiểm thử giao diện', brand: {
    name: 'Dữ liệu giao diện mẫu', description: 'Nguồn kiểm thử bố cục', audience: 'Người đọc', voice: 'Rõ ràng',
  } } })).json();
  const topics = ['công_nghệ', 'giáo_dục', 'sức_khỏe', 'kinh_tế'];
  const articles = ['Công nghệ trong giáo dục', 'Chăm sóc sức khỏe mỗi ngày', 'Xu hướng kinh tế xanh'].map((title, i) => ({ id: `a${i}`, title }));
  const names = ['Nghiên cứu về ứng dụng AI trong học tập', 'Chất lượng giấc ngủ và thói quen hàng ngày', 'Triển vọng kinh tế tuần hoàn', 'Tiếp cận giáo dục ở vùng nông thôn'];
  const domains = Array.from({ length: 24 }, (_, i) => ({ domain: `nguon-${String(i + 1).padStart(2, '0')}.example`,
    organization: `Tổ chức nghiên cứu mẫu ${i + 1}`, categories: [topics[i % 4], topics[(i + 1) % 4]], trustTier: ['A', 'B', 'C'][i % 3],
    policyStatus: i % 5 === 0 ? 'blocklist' : 'allowlist', urlCount: i + 2, articleCount: i + 1,
    citingArticleIds: ['a0'], assessedAt: new Date(Date.UTC(2026, 11, i + 1)).toISOString(), decisionReason: 'Căn cứ xét duyệt mẫu cho kiểm thử giao diện.' }));
  const rows = domains.map((domain, i) => ({ id: `m${i}`, articleId: articles[i % 3].id, articleTitle: articles[i % 3].title,
    originalUrl: `https://${domain.domain}/nghien-cuu?lang=vi`, normalizedUrl: `https://${domain.domain}/nghien-cuu?lang=vi`,
    domain: domain.domain, title: names[i % 4], author: 'Ban nghiên cứu mẫu', categories: domain.categories, trustTier: domain.trustTier,
    tierMode: 'inherited', sourceKind: 'external_source', contentStatus: i % 6 === 0 ? 'not_fetched' : 'ready',
    snapshotId: 'snapshot1', sourceId: `s${i}`, cited: i % 3 !== 0, citations: Array.from({ length: i }, () => ({ location: 'body.1' })),
    token: 'fixture-token', fetchedAt: domain.assessedAt, publishedAt: '2026-11-26T08:00:00Z' }));
  await page.route('**/api/workspace', async route => {
    const response = await route.fetch();
    const workspace = await response.json();
    await route.fulfill({ json: { ...workspace, sourceMembershipCount: rows.length, sources: [
      { id: 'brand-profile', title: 'Hồ sơ thương hiệu mẫu', origin: 'brand-profile', collection: 'Thương hiệu',
        content: 'Đây là tài liệu nội bộ dùng kiểm thử bố cục đọc tài liệu thương hiệu.', updatedAt: '2026-12-04T08:00:00Z', originalUrl: null },
      { id: 'old-external', title: 'Nguồn bên ngoài không gắn bài', origin: 'web', collection: 'Web', content: 'Legacy source', originalUrl: 'https://outside.example/orphan' },
    ] } });
  });
  await page.route('**/api/research/discovery', route => route.fulfill({ json: { discoveryCandidates: [], domainAssessments: [], sourceDomains: [] } }));
  await page.route('**/api/research/manage/**', async route => {
    const action = new URL(route.request().url()).pathname.split('/').at(-1);
    if (action === 'list') return route.fulfill({ json: { domains, urls: rows, topics, articles } });
    if (action === 'detail') return route.fulfill({ json: { source: { content: 'Nội dung mẫu dùng để kiểm tra bố cục panel chi tiết. Đây là dữ liệu kiểm thử, không phải kết quả nghiên cứu thực tế.', snapshotId: 'snapshot1' }, usedExcerpts: [], history: [] } });
    if (action === 'stats') {
      const records = [{ articleId: 'a0', articleTitle: articles[0].title }];
      const categories = topics.map((label, i) => ({ label, count: 12 - i * 2, records }));
      return route.fulfill({ json: { domains: domains.slice(0, 6).map((d, i) => ({ label: d.domain, count: 18 - i * 2, records })),
        urls: rows.slice(0, 5).map((r, i) => ({ label: r.originalUrl + '&long=' + 'duong-dan-rat-dai-'.repeat(25), count: 12 - i, records })),
        domainCategories: categories, urlCategories: categories, articleCategories: categories } });
    }
    return route.fulfill({ status: 404, json: { error: 'Unexpected fixture request' } });
  });
  await page.goto(`/#newsrooms/${room.id}/knowledge`, { waitUntil: 'domcontentloaded' });
  const manager = page.getByRole('region', { name: 'Kho tri thức', exact: true });
  await manager.getByRole('button', { name: /^Tên miền/ }).click();
  await expect(manager.locator('tbody tr')).toHaveCount(20);
  await expect(manager.locator('tbody tr').first()).toContainText('nguon-24.example');
  await manager.getByText('Sắp xếp và lọc', { exact: true }).click();
  await manager.getByRole('radio', { name: 'Tên A-Z', exact: true }).check();
  await manager.getByRole('button', { name: 'Xong', exact: true }).click();
  await expect(manager.locator('tbody tr').first()).toContainText('nguon-01.example');
  await manager.getByRole('button', { name: 'Trang sau', exact: true }).click();
  await expect(manager.locator('tbody tr')).toHaveCount(4);
  await expect(manager.locator('tbody tr').first()).toContainText('nguon-21.example');
  await manager.getByRole('button', { name: 'Trang trước', exact: true }).click();
  await manager.getByText('Sắp xếp và lọc', { exact: true }).click();
  await manager.getByRole('radio', { name: 'Trích dẫn nhiều nhất', exact: true }).check();
  await manager.getByRole('button', { name: 'Xong', exact: true }).click();
  await expect(manager.locator('tbody tr').first()).toContainText('nguon-24.example');
  await page.screenshot({ path: '.local/source-management-redesign-domains.png' });
  await manager.getByRole('button', { name: /^URL/ }).click();
  await page.screenshot({ path: '.local/source-management-redesign-list.png' });
  await manager.locator('.source-title-button').first().click();
  const sourcePanel = manager.getByRole('complementary', { name: names[3], exact: true });
  await expect(sourcePanel).toBeVisible();
  const tableBounds = await manager.locator('.source-table-wrap').boundingBox();
  const panelBounds = await sourcePanel.boundingBox();
  expect(panelBounds!.x).toBeGreaterThan(tableBounds!.x + tableBounds!.width);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.screenshot({ path: '.local/source-management-redesign-panel.png' });
  await page.keyboard.press('Escape');
  await manager.getByRole('button', { name: 'Thống kê', exact: true }).click();
  await expect(manager.locator('.source-stat-card')).toHaveCount(5);
  await expect(manager.locator('.source-stat-rows button')).toHaveCount(17);
  await expect(manager.locator('.source-stat-card').first()).toBeVisible();
  const overflow = await manager.locator('.source-stat-card').evaluateAll(cards => cards.map(card => ({ width: card.clientWidth, scroll: card.scrollWidth })));
  expect(overflow.every(card => card.scroll <= card.width + 1)).toBeTruthy();
  const method = manager.locator('.source-method-note');
  await method.getByText('Cách tính thống kê', { exact: true }).click();
  const gaps = await method.locator(':scope > p').evaluateAll(paragraphs => paragraphs.map(p =>
    p.getBoundingClientRect().top - p.previousElementSibling!.getBoundingClientRect().bottom));
  expect(gaps).toHaveLength(3);
  for (const gap of gaps) expect(gap).toBeGreaterThanOrEqual(8);
  await method.getByText('Cách tính thống kê', { exact: true }).click();
  await page.screenshot({ path: '.local/source-management-redesign-stats.png', fullPage: true });
  await manager.getByRole('button', { name: 'Tài liệu thương hiệu', exact: true }).click();
  await expect(manager.locator('.source-shared-content')).toBeVisible();
  await expect(manager.locator('.source-row')).toHaveCount(1);
  await expect(manager.locator('.knowledge-detail-empty')).toContainText('Nội dung tài liệu');
  const emptyPanel = await manager.locator('.knowledge-detail-empty').boundingBox();
  expect(emptyPanel!.height).toBeGreaterThanOrEqual(280);
  await expect(manager.getByText('Nguồn bên ngoài không gắn bài')).toHaveCount(0);
  await page.screenshot({ path: '.local/article-scope-brand-documents.png', fullPage: true });
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await manager.getByRole('button', { name: 'Danh sách tài liệu', exact: true }).click();
  await manager.getByRole('button', { name: 'Thêm tài liệu', exact: true }).click();
  const attachPanel = manager.getByRole('complementary', { name: 'Thêm tài liệu', exact: true });
  await attachPanel.getByLabel('Đường dẫn tài liệu', { exact: true }).fill('https://new-source.example/article');
  await attachPanel.getByRole('button', { name: 'Kiểm tra', exact: true }).click();
  const discovery = manager.getByRole('complementary', { name: 'Khám phá và xét duyệt tài liệu', exact: true });
  await expect(discovery.getByLabel('URL cần đánh giá', { exact: true })).toHaveValue('https://new-source.example/article');
  await discovery.getByRole('button', { name: 'Đóng chi tiết', exact: true }).click();
  await expect(attachPanel.getByLabel('Đường dẫn tài liệu', { exact: true })).toHaveValue('https://new-source.example/article');
  await attachPanel.getByRole('button', { name: 'Đóng chi tiết', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: '.local/source-management-redesign-mobile.png' });
  const mobileLayout = await page.evaluate(() => ({ width: window.innerWidth, scrollWidth: document.documentElement.scrollWidth,
    bounds: Array.from(document.querySelectorAll('.source-table-wrap, .source-data-table, .source-manager-main, .source-manager-layout, .source-manager, .main-content, .main-shell, body, html')).map(element => {
      const rect = element.getBoundingClientRect(); const style = getComputedStyle(element);
      return { tag: element.tagName, class: element.className, x: rect.x, width: rect.width, scroll: element.scrollWidth, overflow: style.overflow, position: style.position };
    }) }));
  expect(mobileLayout.scrollWidth, JSON.stringify(mobileLayout.bounds)).toBeLessThanOrEqual(mobileLayout.width + 1);
  await manager.locator('.source-title-button').first().click();
  await expect(sourcePanel.getByRole('heading')).toBeInViewport();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('source lists, internal citation drilldown, pinned update and archive impact', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  const account = { username: `source_${Date.now().toString(36)}`, password: 'Folia sample password 2026!' };
  expect((await page.request.post('/api/__qa/account', { data: account })).status()).toBe(201);
  await page.request.post('/api/auth/login', { data: account });
  const created = await page.request.post('/api/newsrooms', { data: { name: 'Nguồn kiểm thử', brand: {
    name: 'Tòa soạn thử nghiệm', description: 'Thông tin giáo dục công nghệ', audience: 'Người đọc', voice: 'Rõ ràng',
  } } });
  expect(created.ok()).toBeTruthy();
  const room = await created.json();
  const row = { id: 'm1', articleId: 'a', articleTitle: 'Bài thử nghiệm', originalUrl: 'https://example.com/page?lang=vi',
    normalizedUrl: 'https://example.com/page?lang=vi', domain: 'example.com', title: 'Nguồn giáo dục', author: 'Tác giả thử',
    categories: ['công_nghệ', 'giáo_dục'], trustTier: 'B', tierMode: 'inherited', sourceKind: 'external_source', contentStatus: 'ready',
    snapshotId: 'old', candidateSnapshotId: 'new', sourceId: 's1', cited: true, citations: [], token: 'member-token' };
  let archived = false;
  let adopted = false;
  const mutations: unknown[] = [];
  const domain = () => ({ domain: 'example.com', organization: 'Nhà xuất bản', categories: ['công_nghệ'], trustTier: 'B',
    policyStatus: 'allowlist', urlCount: 1, articleCount: 1, citingArticleIds: ['a'], archivedAt: archived ? '2026-12-04T00:00:00Z' : undefined });
  await page.route('**/api/research/manage/**', async route => {
    const action = new URL(route.request().url()).pathname.split('/').at(-1);
    const body = route.request().method() === 'POST' ? route.request().postDataJSON() : {};
    if (action === 'list') return route.fulfill({ json: { domains: [domain()], urls: [row],
      articles: [{ id: 'a', title: 'Bài thử nghiệm' }], topics: ['công_nghệ', 'giáo_dục'] } });
    if (action === 'detail') return route.fulfill({ json: { source: { content: 'Nội dung bằng chứng cũ.', snapshotId: 'old' },
      candidate: adopted ? undefined : { title: 'Bản cập nhật', content: 'Nội dung mới cần chọn.' },
      usedExcerpts: [{ quote: 'Nội dung bằng chứng cũ.', location: 'body.1', usedAt: '2026-12-04T00:00:00Z' }], history: [] } });
    if (action === 'stats') return route.fulfill({ json: { domains: [{ label: 'example.com', count: 1, records: [{ articleId: 'a', articleTitle: 'Bài thử nghiệm' }] }] } });
    if (action === 'impact') return route.fulfill({ json: { token: 'impact-token', articles: [{ id: 'a', title: 'Bài thử nghiệm' }], urls: [row] } });
    if (action === 'domain') { mutations.push(body); archived = true; return route.fulfill({ json: { ok: true } }); }
    if (action === 'member') { mutations.push(body); adopted = true; return route.fulfill({ json: { ok: true } }); }
    return route.fulfill({ status: 404, json: { error: 'Unexpected action' } });
  });
  await page.goto(`/#newsrooms/${room.id}/knowledge`, { waitUntil: 'domcontentloaded' });
  const manager = page.getByRole('region', { name: 'Kho tri thức', exact: true });
  await expect(manager).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('navigation', { name: 'Điều hướng tòa soạn' }).getByRole('button', { name: /Kho tri thức/ })).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('navigation', { name: 'Điều hướng tòa soạn' }).getByRole('button', { name: 'Bài viết', exact: true }).and(page.locator('[aria-current="page"]'))).toHaveCount(0);
  await manager.getByRole('button', { name: /^Tên miền/ }).click();
  await expect(manager.getByRole('cell', { name: 'Nguồn tin cậy', exact: true })).toBeVisible();
  await manager.getByRole('button', { name: /^URL/ }).click();
  await expect(manager.getByRole('button', { name: 'Nguồn giáo dục', exact: true })).toBeVisible();
  await expect(manager.getByRole('combobox')).toHaveCount(0);
  await manager.getByText('Sắp xếp và lọc', { exact: true }).click();
  await manager.getByLabel('Chủ đề', { exact: true }).selectOption('giáo_dục');
  await manager.getByRole('button', { name: 'Xong', exact: true }).click();
  await manager.getByRole('button', { name: 'Nguồn giáo dục', exact: true }).click();
  const detail = page.getByRole('complementary', { name: 'Nguồn giáo dục', exact: true });
  await expect(detail.getByRole('link', { name: row.originalUrl, exact: true })).toBeVisible();
  await detail.getByText('Phiên bản mới đang chờ chọn', { exact: true }).click();
  await expect(detail.getByText('Nội dung mới cần chọn.', { exact: true })).toBeVisible();
  await expect(detail.getByText('Nội dung bằng chứng cũ.', { exact: true }).first()).toBeVisible();
  expect(mutations).toEqual([]);
  await detail.getByRole('button', { name: 'Dùng phiên bản mới', exact: true }).click();
  await expect(detail).toBeHidden();
  expect(mutations[0]).toMatchObject({ articleId: 'a', membershipId: 'm1', token: 'member-token', action: 'adopt' });
  await manager.getByRole('button', { name: 'Thống kê', exact: true }).click();
  await manager.locator('.source-stat-leader button').first().click();
  await expect(page.getByRole('complementary', { name: 'example.com (1)', exact: true }).getByRole('link', { name: 'Bài thử nghiệm' })).toBeVisible();
  await page.keyboard.press('Escape');
  await manager.getByRole('button', { name: 'Danh sách tài liệu', exact: true }).click();
  await manager.getByRole('button', { name: /^Tên miền/ }).click();
  await manager.getByRole('button', { name: 'example.com', exact: true }).click();
  const domainDetail = page.getByRole('complementary', { name: 'example.com', exact: true });
  await domainDetail.getByText('Bài viết liên quan', { exact: true }).click();
  await expect(domainDetail.getByRole('link', { name: 'Bài thử nghiệm' })).toBeVisible();
  await domainDetail.locator('summary[aria-label="Thao tác với tên miền"]').click();
  await domainDetail.getByRole('button', { name: 'Lưu trữ', exact: true }).click();
  await domainDetail.getByLabel('Lý do', { exact: true }).fill('Nguồn ngừng hoạt động');
  await domainDetail.getByRole('button', { name: 'Xác nhận thay đổi' }).click();
  await expect(domainDetail).toBeHidden();
  expect(mutations[1]).toMatchObject({ domain: 'example.com', token: 'impact-token', action: 'archive', reason: 'Nguồn ngừng hoạt động' });
  await expect(manager.getByText('Chưa có tên miền được quản lý')).toBeVisible();
  await manager.getByText('Sắp xếp và lọc', { exact: true }).click();
  await manager.getByRole('checkbox', { name: 'Đã lưu trữ' }).check();
  await manager.getByRole('button', { name: 'Xong', exact: true }).click();
  await expect(manager.getByRole('button', { name: 'example.com', exact: true })).toBeVisible();
  await page.screenshot({ path: '.local/source-management-desktop.png', fullPage: true });
});

test('article categories support multiple manual labels before a draft has content', async ({ page }) => {
  const account = { username: `labels_${Date.now().toString(36)}`, password: 'Folia sample password 2026!' };
  await page.request.post('/api/__qa/account', { data: account });
  await page.request.post('/api/auth/login', { data: account });
  const created = await page.request.post('/api/newsrooms', { data: { name: 'Chủ đề nhiều nhãn', brand: {
    name: 'Nhãn thử nghiệm', description: 'Giáo dục công nghệ', audience: 'Người đọc', voice: 'Rõ ràng',
  } } });
  const room = await created.json();
  const headers = { 'X-Folio-Newsroom': room.id };
  const draft = await page.request.post('/api/articles', { headers, data: { title: 'Công nghệ trong giáo dục', keyword: 'giáo dục', intent: 'informational', run: false } });
  expect(draft.ok(), await draft.text()).toBeTruthy();
  const article = await draft.json();
  const articleId = article.article?.id || article.id;
  await page.goto(`/#newsrooms/${room.id}/articles/${articleId}`, { waitUntil: 'domcontentloaded' });
  await page.getByText('Chủ đề bài: Chưa chọn', { exact: true }).click();
  await page.getByRole('checkbox', { name: 'công nghệ', exact: true }).check();
  await page.getByRole('checkbox', { name: 'giáo dục', exact: true }).check();
  await page.getByRole('button', { name: 'Lưu chủ đề', exact: true }).click();
  await expect(page.getByText('Chủ đề bài: công nghệ, giáo dục', { exact: true })).toBeVisible();
  const workspace = await (await page.request.get('/api/workspace', { headers })).json();
  expect(workspace.articles.find((a: { id: string }) => a.id === articleId).categories).toEqual(['công_nghệ', 'giáo_dục']);
});
