import { expect, test } from "@playwright/test";

test.skip(process.env.STAGE4_TEST_ENABLED !== "1", "Requires the owned stage 4 integration harness");

test("real upload → embedding → hybrid search → selection → reindex → deletion", async ({ page }) => {
  test.setTimeout(150_000);
  await page.goto("/login");
  await page.getByLabel("Tên đăng nhập").fill("synthetic-admin");
  await page.getByLabel("Mật khẩu", { exact: true }).fill(process.env.STAGE2_TEST_PASSWORD!);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("button", { name: "Tạo notebook" }).click();
  await page.getByLabel("Tên notebook").fill("Stage4 browser retrieval");
  await page.getByRole("button", { name: "Tạo", exact: true }).click();
  await page.getByRole("link", { name: /Stage4 browser retrieval/ }).click();
  await page.getByLabel("Chọn tài liệu").setInputFiles({
    name: "solar-browser.txt", mimeType: "text/plain",
    buffer: Buffer.from("Điện mặt trời biến ánh sáng thành điện năng bằng các tấm quang điện.", "utf8")
  });
  await page.getByRole("button", { name: "Upload tài liệu", exact: true }).click();
  const search = page.getByRole("region", { name: "Tìm dẫn chứng" });
  await search.getByText(/Nguồn tìm kiếm/).click();
  await expect(search.locator("label").filter({ hasText: "solar-browser.txt" })).toContainText("Tìm kiếm được", { timeout: 90_000 });
  await search.getByLabel("Câu hỏi tìm kiếm").fill("How is sunlight converted to electrical power?");
  await search.getByRole("button", { name: "Tìm dẫn chứng", exact: true }).click();
  const results = search.getByRole("region", { name: "Kết quả tìm kiếm" });
  await expect(results.locator("pre").first()).toContainText("quang điện", { timeout: 25_000 });
  await expect(results).toContainText("hybrid");
  await search.getByRole("button", { name: "Bỏ chọn tất cả" }).click();
  await expect(results).toHaveCount(0);
  await search.getByRole("button", { name: "Tìm dẫn chứng", exact: true }).click();
  await expect(search.getByText("Không có đoạn phù hợp trong phạm vi đã chọn.")).toBeVisible();
  await search.getByRole("button", { name: "Tất cả nguồn" }).click();
  const reindexResponse = page.waitForResponse(response =>
    response.request().method() === "POST" && response.url().endsWith("/reindex"));
  await search.getByRole("button", { name: "Index lại solar-browser.txt", exact: true }).click();
  const reindexed = await reindexResponse;
  expect(reindexed.status()).toBe(202);
  const build = (await reindexed.json()).build_id as string;
  await expect.poll(async () => {
    const states = await page.request.get(`/api/v1${new URL(page.url()).pathname}/search/sources`);
    return (await states.json()).items.find((item: { build_id: string; status: string }) => item.build_id === build)?.status;
  }, { timeout: 90_000 }).toBe("ready");
  await search.getByRole("button", { name: "Làm mới trạng thái index" }).click();
  await expect(search.locator("label").filter({ hasText: "solar-browser.txt" })).toContainText("Tìm kiếm được", { timeout: 90_000 });
  const rebuiltSearch = page.waitForResponse(response =>
    response.request().method() === "POST" && response.url().endsWith("/search"));
  await search.getByRole("button", { name: "Tìm dẫn chứng", exact: true }).click();
  const rebuilt = await rebuiltSearch;
  expect(rebuilt.status()).toBe(200);
  expect((await rebuilt.json()).results[0].unit_id).toMatch(new RegExp(`^${build}-`));
  const card = page.locator("article.source-card").filter({ hasText: "solar-browser.txt" });
  await card.getByRole("button", { name: "Xóa tài liệu", exact: true }).click();
  await card.getByRole("button", { name: "Xác nhận xóa tài liệu" }).click();
  await expect(card).toHaveCount(0);
  await search.getByRole("button", { name: "Làm mới trạng thái index" }).click();
  await expect(search.getByText("Chưa có tài liệu. Hãy upload ở phần trên.")).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Xóa notebook", exact: true }).click();
  await page.getByRole("button", { name: "Xác nhận xóa", exact: true }).click();
});
