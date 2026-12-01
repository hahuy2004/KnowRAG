import { expect, test } from "@playwright/test";

test.skip(process.env.STAGE3_TEST_ENABLED !== "1", "Requires the owned stage 3 integration harness");
const password = process.env.STAGE2_TEST_PASSWORD!;

async function login(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill("synthetic-admin");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Notebook của tôi" })).toBeVisible();
}

async function notebook(page: import("@playwright/test").Page, name: string) {
  await page.getByRole("button", { name: "Tạo notebook" }).click();
  await page.getByLabel("Tên notebook").fill(name);
  await page.getByRole("button", { name: "Tạo", exact: true }).click();
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await expect(page.getByRole("heading", { name: "Nguồn tài liệu" })).toBeVisible();
}

test("upload, parse, inspect text, download, rename and delete through the browser", async ({ page }) => {
  await login(page);
  await notebook(page, "Stage3 browser lifecycle");
  await page.getByLabel("Chọn tài liệu").setInputFiles({
    name: "browser-synthetic.txt", mimeType: "text/plain",
    buffer: Buffer.from("Nội dung tài liệu riêng tiếng Việt. 日本語 provenance.", "utf8")
  });
  await page.getByRole("button", { name: "Upload tài liệu", exact: true }).click();
  const card = page.locator("article.source-card").filter({ has: page.getByRole("heading", { name: "browser-synthetic.txt" }) });
  await expect(card.getByRole("status")).toContainText("Đã trích xuất", { timeout: 30_000 });
  await card.getByRole("button", { name: "Xem nội dung" }).click();
  const preview = page.getByRole("region", { name: "Nội dung trích xuất" });
  await expect(preview.locator("pre")).toContainText("日本語");
  await preview.getByRole("button", { name: "Văn bản gốc đã trích xuất" }).click();
  await expect(preview.locator("pre")).toContainText("tiếng Việt");
  const downloading = page.waitForEvent("download");
  await card.getByRole("button", { name: "Tải xuống" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("browser-synthetic.txt");
  await card.getByRole("button", { name: "Đổi tên" }).click();
  await card.getByLabel("Tên tài liệu").fill("Renamed browser source");
  await card.getByRole("button", { name: "Lưu tên" }).click();
  await expect(card).toHaveCount(0);
  const renamed = page.locator("article.source-card").filter({ hasText: "Renamed browser source" });
  await renamed.getByRole("button", { name: "Xóa tài liệu", exact: true }).click();
  await renamed.getByRole("button", { name: "Xác nhận xóa tài liệu" }).click();
  await expect(page.getByText("Notebook chưa có tài liệu.")).toBeVisible();
  await page.getByRole("button", { name: "Xóa notebook", exact: true }).click();
  await page.getByRole("button", { name: "Xác nhận xóa", exact: true }).click();
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
});

test("scan PDF shows an explicit OCR limitation and can be retried or deleted", async ({ page }) => {
  await login(page);
  await notebook(page, "Stage3 scan rejection");
  await page.getByLabel("Chọn tài liệu").setInputFiles(process.env.STAGE3_SCAN_FIXTURE!);
  await page.getByRole("button", { name: "Upload tài liệu", exact: true }).click();
  const card = page.locator("article.source-card");
  await expect(card.getByText("PDF có trang ảnh chưa đọc được. OCR chưa có ở stage 3.")).toBeVisible({ timeout: 30_000 });
  await expect(card.getByRole("button", { name: "Xem nội dung" })).toHaveCount(0);
  await card.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(card.getByText("PDF có trang ảnh chưa đọc được. OCR chưa có ở stage 3.")).toBeVisible({ timeout: 30_000 });
  await card.getByRole("button", { name: "Xóa tài liệu", exact: true }).click();
  await card.getByRole("button", { name: "Xác nhận xóa tài liệu" }).click();
  await expect(page.getByText("Notebook chưa có tài liệu.")).toBeVisible();
  await page.getByRole("button", { name: "Xóa notebook", exact: true }).click();
  await page.getByRole("button", { name: "Xác nhận xóa", exact: true }).click();
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
});
