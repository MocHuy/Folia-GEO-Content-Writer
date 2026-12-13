import { expect, test } from '@playwright/test';

const password = 'Abcdefg!';
const newPassword = 'Hijklm@8';

test('registration shows email and only warns about invalid handles after leaving the field', async ({ page }) => {
  await page.goto('/#register', { waitUntil: 'domcontentloaded' });
  await expect(page.getByLabel('Email cá nhân')).toBeVisible();
  const handle = page.locator('#login-username');
  await expect(page.locator('#register-handle-warning')).toHaveCount(0);
  await handle.fill('bad-name');
  await expect(page.locator('#register-handle-warning')).toHaveCount(0);
  await page.locator('#register-email').focus();
  await expect(page.locator('#register-handle-warning')).toContainText('1 đến 30 ký tự');
  await expect(page.locator('#register-handle-warning')).toContainText('a-z, A-Z, 0-9, . và _');
  await expect(page.locator('#register-handle-warning')).toContainText('hai dấu . liên tiếp');
  await handle.fill(`valid_${Date.now().toString(36)}`);
  await expect(page.locator('#register-handle-warning')).toHaveCount(0);
  await page.locator('#register-email').focus();
  await expect(page.getByText(/có thể sử dụng|Tên tài khoản hợp lệ/)).toHaveCount(0);
});

test('registration explains password requirements and mismatched confirmation', async ({ page }) => {
  await page.goto('/#register', { waitUntil: 'domcontentloaded' });
  await page.locator('#login-password').fill('abcdefgh');
  await page.locator('#register-confirm').focus();
  await expect(page.getByRole('status').filter({ hasText: 'ít nhất 1 chữ in hoa' })).toBeVisible();
  await page.locator('#login-password').fill('Abcdefgh');
  await expect(page.getByRole('status').filter({ hasText: 'ít nhất 1 ký tự đặc biệt' })).toBeVisible();
  await page.locator('#login-password').fill(password);
  await page.locator('#register-confirm').fill('Different!');
  await expect(page.getByText('Mật khẩu không khớp.', { exact: true })).toBeVisible();
  await expect(page.locator('button[type=submit]')).toBeDisabled();
  await page.locator('#register-confirm').fill(password);
  await expect(page.getByText('Mật khẩu không khớp.', { exact: true })).toHaveCount(0);
});

test('wrong credentials show a warning that clears when edited', async ({ page }) => {
  await page.goto('/#login', { waitUntil: 'domcontentloaded' });
  await page.locator('#login-username').fill('user');
  await page.locator('#login-password').fill('incorrect');
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Email, Tên tài khoản hoặc mật khẩu chưa đúng.');
  await expect(page.locator('#login-password')).toHaveAttribute('aria-invalid', 'true');
  await page.locator('#login-password').fill('123');
  await expect(page.getByRole('alert')).toBeEmpty();
});

test('register shows recovery codes once and profile changes password', async ({ page, browser }) => {
  const username = `security_${Date.now().toString(36)}`;
  await page.goto('/#register', { waitUntil: 'domcontentloaded' });
  await page.locator('#register-email').fill(username + '@example.org');
  await page.locator('#register-name').fill('Security Test');
  await page.locator('#login-username').fill(username);
  await page.locator('#login-password').fill(password);
  await page.locator('#register-confirm').fill(password);
  await page.locator('button[type=submit]').click();
  await expect(page.locator('#register-code')).toBeVisible();
  const otp = await (await page.request.get('/api/__qa/otp?email=' + username + '@example.org')).json();
  await page.locator('#register-code').fill(otp.otp === '000000' ? '111111' : '000000');
  await page.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Mã OTP chưa đúng');
  await page.locator('#register-code').fill(otp.otp);
  await page.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click();
  const codes = page.getByRole('region', { name: 'Mã khôi phục tài khoản' });
  await expect(codes.locator('code')).toHaveCount(5);
  const recoveryCode = await codes.locator('code').first().innerText();
  await codes.getByRole('button', { name: 'Đã lưu mã, tiếp tục' }).click();
  await expect(page.locator('#login-username')).toHaveCount(0);
  await page.goto('/#profile', { waitUntil: 'domcontentloaded' });
  const panel = page.getByRole('region', { name: 'Bảo mật tài khoản' });
  await expect(panel).toBeVisible();
  const other = await browser.newContext({ baseURL: new URL(page.url()).origin });
  try {
    expect((await other.request.post('/api/auth/login', { data: { username, password } })).status()).toBe(200);
    await panel.locator('summary').filter({ hasText: 'Đổi mật khẩu' }).click();
    await panel.getByLabel('Mật khẩu hiện tại', { exact: true }).fill(password);
    await panel.getByLabel('Mật khẩu mới', { exact: true }).fill(newPassword);
    await panel.getByLabel('Nhập lại mật khẩu mới', { exact: true }).fill(newPassword);
    await panel.getByRole('button', { name: 'Đổi mật khẩu', exact: true }).click();
    await expect(panel.getByRole('status')).toContainText('Đã đổi mật khẩu');
    expect((await other.request.get('/api/auth/me')).status()).toBe(401);
    expect((await page.request.get('/api/auth/me')).status()).toBe(200);
    expect(await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }))).not.toContain(recoveryCode);
  } finally { await other.close(); }
});

test('forgot password uses a one-time code and displays a replacement set', async ({ page }) => {
  const username = `recover_${Date.now().toString(36)}`;
  const registered = await page.request.post('/api/__qa/account', { data: { username, password } });
  expect(registered.status()).toBe(201);
  const code = (await registered.json()).recoveryCodes[0];
  await page.goto('/#login', { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: 'Quên mật khẩu?' }).click();
  const form = page.getByRole('region', { name: 'Khôi phục mật khẩu' });
  await form.getByLabel('Tài khoản cần khôi phục').fill(username);
  await form.getByLabel('Mã khôi phục', { exact: true }).fill(code);
  await form.getByLabel('Mật khẩu mới', { exact: true }).fill(newPassword);
  await form.getByLabel('Nhập lại mật khẩu mới', { exact: true }).fill(newPassword);
  await form.getByRole('button', { name: 'Đặt lại mật khẩu' }).click();
  const codes = page.getByRole('region', { name: 'Mã khôi phục tài khoản' });
  await expect(codes.locator('code')).toHaveCount(5);
  expect(await codes.locator('code').allTextContents()).not.toContain(code);
  await codes.getByRole('button', { name: 'Đã lưu mã, tiếp tục' }).click();
  await expect(page.locator('#login-username')).toBeVisible();
  expect((await page.request.post('/api/auth/login', { data: { username, password: newPassword } })).status()).toBe(200);
});

test('login displays server throttling feedback', async ({ page }) => {
  await page.route('**/api/auth/login', route => route.fulfill({ status: 429,
    json: { error: 'Đã thử quá nhiều lần.', retryAfter: 60 }, headers: { 'Retry-After': '60' } }));
  await page.goto('/#login', { waitUntil: 'domcontentloaded' });
  await page.locator('#login-username').fill('limited_account');
  await page.locator('#login-password').fill('wrong');
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Thử lại sau khoảng 1 phút');
});

test('admin confirms password before issuing a user recovery code', async ({ page }) => {
  const username = `assisted_${Date.now().toString(36)}`;
  expect((await page.request.post('/api/__qa/account', { data: { username, password } })).status()).toBe(201);
  expect((await page.request.post('/api/auth/login', { data: { username: 'admin', password: '123' } })).status()).toBe(200);
  await page.goto('/#admin/users', { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: `Cấp mã khôi phục cho ${username}`, exact: true }).click();
  const panel = page.getByRole('region', { name: 'Cấp mã khôi phục người dùng' });
  await panel.getByLabel('Mật khẩu quản trị viên').fill('123');
  await panel.getByRole('button', { name: 'Xác minh và cấp mã' }).click();
  await expect(panel.locator('code')).toBeVisible();
  expect((await panel.locator('code').innerText()).replaceAll('-', '')).toHaveLength(32);
  await panel.getByRole('button', { name: 'Đóng khôi phục' }).click();
  await expect(panel).toHaveCount(0);
  await page.getByRole('button', { name: 'Bảo mật tài khoản', exact: true }).click();
  const security = page.getByRole('dialog', { name: 'Bảo mật tài khoản' });
  await expect(security.locator('summary').filter({ hasText: 'Đổi mật khẩu' })).toBeVisible();
});
