import { expect, test, type Page } from "@playwright/test";

const password = process.env.STAGE2_TEST_PASSWORD;
test.skip(!process.env.STAGE2_BASE_URL || !password, "Run through scripts/smoke_stage2.py --browser with a disposable DB.");

async function login(page: Page, username: string) {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill(username);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Notebook của tôi" })).toBeVisible();
}

test("admin provisions user; real browser CRUD, owner isolation and durable logout", async ({ browser }) => {
  const adminContext = await browser.newContext({ baseURL: process.env.STAGE2_BASE_URL });
  const userContext = await browser.newContext({ baseURL: process.env.STAGE2_BASE_URL });
  const admin = await adminContext.newPage();
  const user = await userContext.newPage();
  const errors: string[] = [];
  for (const page of [admin, user]) page.on("pageerror", error => errors.push(error.message));
  try {
    await login(admin, "synthetic-admin");
    const cookies = await adminContext.cookies();
    expect(cookies.find(c => c.name === "da_access")?.httpOnly).toBe(true);
    expect(cookies.find(c => c.name === "da_refresh")?.httpOnly).toBe(true);
    expect(cookies.find(c => c.name === "da_access")?.sameSite).toBe("Lax");
    await admin.getByRole("link", { name: "Quản lý tài khoản" }).click();
    await admin.getByLabel("Tên đăng nhập").fill("synthetic-user");
    await admin.getByLabel("Tên hiển thị").fill("Synthetic User");
    await admin.getByLabel("Mật khẩu ban đầu").fill(password!);
    await admin.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    await expect(admin.getByText("Synthetic User", { exact: true })).toBeVisible();
    await admin.getByRole("link", { name: "Notebook của tôi" }).click();
    await admin.getByRole("button", { name: "Tạo notebook" }).click();
    await admin.getByLabel("Tên notebook").fill("Admin private notebook");
    await admin.getByRole("button", { name: "Tạo", exact: true }).click();
    await admin.getByRole("link", { name: /Admin private notebook/ }).click();
    await expect(admin.getByRole("heading", { name: "Nguồn tài liệu" })).toBeVisible();
    const privatePath = new URL(admin.url()).pathname;
    await login(user, "synthetic-user");
    await user.goto(privatePath);
    await expect(user.getByRole("alert")).toContainText("Không tìm thấy nội dung");
    await user.getByRole("link", { name: "Notebook của tôi", exact: true }).first().click();
    await user.getByRole("button", { name: "Tạo notebook" }).click();
    await user.getByLabel("Tên notebook").fill("My real browser notebook");
    await user.getByLabel("Mô tả").fill("Synthetic only");
    await user.getByRole("button", { name: "Tạo", exact: true }).click();
    await user.getByRole("link", { name: /My real browser notebook/ }).click();
    await user.reload();
    await expect(user.getByRole("heading", { name: "My real browser notebook" })).toBeVisible();
    await user.getByRole("button", { name: "Chỉnh sửa" }).click();
    await user.getByLabel("Tên notebook").fill("Renamed in browser");
    await user.getByRole("button", { name: "Lưu thay đổi" }).click();
    await expect(user.getByRole("heading", { name: "Renamed in browser" })).toBeVisible();
    await user.getByRole("button", { name: "Xóa notebook", exact: true }).click();
    await user.getByRole("button", { name: "Xác nhận xóa" }).click();
    await expect(user.getByText("Chưa có notebook phù hợp")).toBeVisible();
    await user.getByRole("link", { name: "Phiên đăng nhập" }).click();
    await expect(user.getByText("Phiên hiện tại", { exact: true })).toBeVisible();
    await user.getByRole("button", { name: "Thu hồi phiên" }).click();
    await expect(user.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();
    await admin.getByRole("button", { name: "Đăng xuất" }).click();
    await expect(admin.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    await adminContext.close();
    await userContext.close();
  }
});

test("two tabs refresh an expired access cookie without replay, then logout clears both tabs", async ({ browser }) => {
  const context = await browser.newContext({ baseURL: process.env.STAGE2_BASE_URL });
  try {
    const first = await context.newPage();
    await login(first, "synthetic-admin");
    const second = await context.newPage();
    await second.goto("/notebooks");
    await expect(second.getByRole("heading", { name: "Notebook của tôi" })).toBeVisible();
    await context.clearCookies({ name: "da_access" });
    await Promise.all([first.reload(), second.reload()]);
    for (const page of [first, second]) {
      await expect(page.getByRole("heading", { name: "Notebook của tôi" })).toBeVisible();
    }
    await first.getByRole("button", { name: "Đăng xuất" }).click();
    for (const page of [first, second]) {
      await expect(page.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();
      await expect(page.getByRole("link", { name: /Admin private notebook/ })).toHaveCount(0);
    }
  } finally { await context.close(); }
});

test("switching accounts in one tab does not retain the old account's notebook state in another tab", async ({ browser }) => {
  const context = await browser.newContext({ baseURL: process.env.STAGE2_BASE_URL });
  try {
    const first = await context.newPage();
    await login(first, "synthetic-admin");
    const cookies = await context.cookies();
    const csrf = cookies.find(c => c.name === "da_csrf")!.value;
    const created = await context.request.post("/api/v1/admin/users", {
      headers: { Origin: process.env.STAGE2_BASE_URL!, "X-CSRF-Token": csrf },
      data: { username: "tabs-user", display_name: "Tabs User", password },
    });
    expect(created.status()).toBe(201);
    await first.getByRole("button", { name: "Tạo notebook" }).click();
    await first.getByLabel("Tên notebook").fill("Tab-private admin");
    await first.getByRole("button", { name: "Tạo", exact: true }).click();
    await expect(first.getByRole("link", { name: /Tab-private admin/ })).toBeVisible();
    const second = await context.newPage();
    await second.goto("/notebooks");
    await expect(second.getByRole("link", { name: /Tab-private admin/ })).toBeVisible();
    await first.getByRole("button", { name: "Đăng xuất" }).click();
    await expect(second.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();
    await login(first, "tabs-user");
    await expect(second.getByRole("heading", { name: "Notebook của tôi" })).toBeVisible();
    await expect(second.getByText("Chưa có notebook phù hợp")).toBeVisible();
    await expect(second.getByRole("link", { name: /Tab-private admin/ })).toHaveCount(0);
    await expect(second.getByRole("link", { name: "Quản lý tài khoản" })).toHaveCount(0);
  } finally { await context.close(); }
});
