import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH || "playwright");
const origin = process.env.SUPERWIKI_WEB_URL || "http://localhost:5173";
const apiBase = process.env.SUPERWIKI_VISUAL_API_BASE || "";
const token = process.env.SUPERWIKI_VISUAL_TOKEN;
assert.ok(token, "Set SUPERWIKI_VISUAL_TOKEN for the real local API");
const output = fileURLToPath(new URL("../tmp/shell-updates/", import.meta.url));
await fs.mkdir(output, { recursive: true });
const report = { simulatedUpdateResponses: true, checks: [], screenshots: [], errors: [] };
const browser = await chromium.launch({
  headless: true,
  ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  for (const [width, height] of [[1440, 900], [960, 640]]) {
    const context = await browser.newContext({ viewport: { width, height } });
    await context.addInitScript(({ token, apiBase }) => {
      localStorage.setItem("superwiki_admin_token", token);
      localStorage.setItem("superwiki_api_base_url", apiBase);
    }, { token, apiBase });
    let update = null;
    let readinessOverride = null;
    let forcedRequests = 0;
    await context.route("**/api/v1/admin/updates/check*", async (route) => {
      if (new URL(route.request().url()).searchParams.get("force_refresh") === "true") forcedRequests++;
      return update ? route.fulfill({ json: update }) : route.continue();
    });
    await context.route("**/readyz", (route) => readinessOverride
      ? route.fulfill({ json: readinessOverride }) : route.continue());
    const page = await context.newPage();
    page.on("pageerror", (error) => report.errors.push(`${width}: ${error.message}`));
    page.on("console", (message) => {
      if (message.type() === "error") report.errors.push(`${width}: ${message.text()}`);
    });
    await page.goto(origin, { waitUntil: "networkidle" });
    await page.waitForFunction(() => document.querySelector(".core-status")?.textContent.includes("向量数据库已连接"));
    const version = await page.locator(".brand-version").innerText();
    assert.match(version, /^v\d+\.\d+\.\d+/);
    assert.equal(await page.locator(".brand-subtitle").count(), 0);
    assert.equal(await page.locator("[role=dialog]").count(), 0);
    assert.equal((await page.locator(".breadcrumb").innerText()).trim(), "产品知识库");

    async function capture(name) {
      await page.evaluate(() => document.fonts.ready);
      const layout = await page.evaluate(() => {
        const rect = (selector) => document.querySelector(selector).getBoundingClientRect();
        const title = rect(innerWidth > 1050 ? ".brand-copy strong" : ".compact-brand");
        const version = rect(".brand-version");
        const dialog = document.querySelector(".update-dialog")?.getBoundingClientRect();
        return {
          sidebar: getComputedStyle(document.querySelector(".sidebar")).backgroundColor,
          main: getComputedStyle(document.querySelector(".main")).backgroundColor,
          brandCenterDelta: Math.abs((title.x + title.width / 2) - (version.x + version.width / 2)),
          documentWidth: document.documentElement.scrollWidth,
          dialogInBounds: !dialog || (dialog.left >= 0 && dialog.right <= innerWidth && dialog.top >= 0 && dialog.bottom <= innerHeight),
        };
      });
      assert.equal(layout.sidebar, "rgb(24, 24, 27)");
      assert.equal(layout.main, "rgb(255, 255, 255)");
      assert.ok(layout.brandCenterDelta < 1);
      assert.equal(layout.documentWidth, width);
      assert.ok(layout.dialogInBounds);
      const filename = `${name}-${width}.png`;
      await page.screenshot({ path: path.join(output, filename) });
      report.screenshots.push(filename);
      report.checks.push({ name, width, ...layout });
    }
    await capture("shell");

    for (const [route, title] of [["imports", "资料审核"], ["proposals", "修改审核"],
      ["search", "检索与证据"], ["fields", "字段词典"], ["settings", "检索与 MCP 设置"]]) {
      await page.goto(`${origin}/#${route}`, { waitUntil: "networkidle" });
      assert.equal((await page.locator(".breadcrumb").innerText()).trim(), title);
    }
    await page.getByRole("button", { name: "核心服务连接设置", exact: true }).click();
    assert.equal(await page.locator('[name="superwiki_api_base"]').getAttribute("autocomplete"), "off");
    assert.equal(await page.locator('[name="superwiki_local_token"]').getAttribute("autocomplete"), "new-password");
    await page.keyboard.press("Escape");

    const productsResponse = await page.request.get(`${apiBase || origin}/api/v1/admin/products`, {
      headers: { "X-Local-Admin-Token": token },
    });
    const products = await productsResponse.json();
    if (products[0]) {
      await page.goto(`${origin}/#products/${products[0].product_id}`, { waitUntil: "networkidle" });
      assert.match(await page.locator(".breadcrumb").innerText(), /^产品知识库\s*\//);
      await page.locator(".breadcrumb-link").click();
      await page.waitForURL("**/#products");
    }

    readinessOverride = { status: "ok", db: "unreachable", version: version.slice(1) };
    await page.reload({ waitUntil: "networkidle" });
    assert.match(await page.locator(".core-status").textContent(), /向量数据库未连接/);
    assert.equal(await page.locator(".core-status .dot-red").count(), 1);
    readinessOverride = null;

    // Only update API responses are simulated; products and images remain real.
    update = {
      status: "ok", current_version: version.slice(1), latest_version: "v0.2.0",
      has_update: true, force_update: false, release_name: "SuperWiki v0.2.0（验收模拟）",
      release_notes: "改进产品资料审核与字段证据展示。\n优化连接状态与跨平台路径处理。",
      release_url: "https://github.com/fleixweb/superwiki/releases/tag/v0.2.0",
      published_at: "2026-12-01T12:00:00Z",
    };
    await page.reload({ waitUntil: "networkidle" });
    await page.getByRole("dialog").waitFor();
    await capture("update-optional");
    const download = page.getByRole("link", { name: "前往 GitHub 下载新版", exact: true });
    assert.equal(await download.getAttribute("target"), "_blank");
    assert.equal(await download.getAttribute("href"), update.release_url);
    await page.getByRole("button", { name: "稍后提醒" }).click();
    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.getByRole("dialog").count(), 0);
    await page.getByRole("button", { name: "发现新版本", exact: true }).click();
    await page.keyboard.press("Escape");
    await page.getByRole("dialog").waitFor({ state: "hidden" });

    update = { ...update, force_update: true, min_required_version: "0.2.0" };
    await page.reload({ waitUntil: "networkidle" });
    await page.getByRole("dialog").waitFor();
    assert.equal(await page.locator(".update-dialog .dialog-close").count(), 0);
    await page.keyboard.press("Escape");
    await page.mouse.click(8, 8);
    await page.keyboard.press("Control+k");
    assert.equal(await page.getByRole("dialog").count(), 1);
    assert.match(await page.getByRole("dialog").innerText(), /请更新 SuperWiki/);
    await capture("update-required");

    update = { status: "unavailable", current_version: version.slice(1), has_update: false, force_update: false };
    await page.getByRole("button", { name: "重新检测版本" }).click();
    await page.getByRole("status").filter({ hasText: "暂时无法连接版本服务" }).waitFor();
    assert.equal(forcedRequests, 1);
    assert.equal(await page.getByRole("dialog").count(), 1);
    await capture("update-required-offline");

    update = { ...update, status: "ok" };
    await page.getByRole("button", { name: "重新检测版本" }).click();
    await page.getByRole("dialog").waitFor({ state: "hidden" });
    assert.equal(forcedRequests, 2);
    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.getByRole("dialog").count(), 0);
    update = { ...update, status: "unavailable" };
    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.getByRole("dialog").count(), 0);
    report.checks.push({ width, optionalOncePerSession: true, forcedDismissBlocked: true,
      offlineGatePreserved: true, forceRefreshRequested: true, unavailableSilent: true,
      readinessChecksDatabase: true, breadcrumbsChecked: true, autofillPreserved: true });
    await context.close();
  }
  assert.deepEqual(report.errors, []);
} finally {
  await browser.close();
  await fs.writeFile(path.join(output, "report.json"), JSON.stringify(report, null, 2));
}
console.log(JSON.stringify(report, null, 2));
