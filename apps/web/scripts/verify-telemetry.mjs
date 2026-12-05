import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH || "playwright");
const origin = process.env.SUPERWIKI_WEB_URL || "http://localhost:5173";
const token = process.env.SUPERWIKI_VISUAL_TOKEN;
assert.ok(token, "Set SUPERWIKI_VISUAL_TOKEN to read the real local API");
const output = fileURLToPath(new URL("../tmp/telemetry/", import.meta.url));
await fs.mkdir(output, { recursive: true });
const browser = await chromium.launch({ headless: true,
  ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
  args: ["--no-sandbox", "--no-proxy-server"] });
const report = { simulatedTelemetrySettings: true, screenshots: [], errors: [], checks: [] };

try {
  for (const [width, height] of [[1440, 900], [960, 640]]) {
    const context = await browser.newContext({ viewport: { width, height } });
    await context.addInitScript(credential => {
      localStorage.setItem("superwiki_admin_token", credential);
      localStorage.setItem("superwiki_api_base_url", "");
    }, token);
    let preferences = {
      runtime_mode: "desktop", telemetry_supported: true, telemetry_enabled: true,
      integrity_reporting_enabled: true,
      anonymous_install_id: "11111111-1111-4111-8111-111111111111",
      build_info: { build_type: "source_build", integrity_status: "unsigned_source", build_id: null },
    };
    const writes = [];
    await context.route("**/api/v1/admin/settings/telemetry", async route => {
      if (route.request().method() === "PUT") {
        const payload = route.request().postDataJSON();
        writes.push(payload);
        preferences = { ...preferences, ...payload,
          ...(payload.reset_install_id ? { anonymous_install_id: "22222222-2222-4222-8222-222222222222" } : {}) };
      }
      return route.fulfill({ json: preferences });
    });
    let checks = 0;
    await context.route("**/api/v1/admin/updates/check*", route => {
      if (route.request().url().includes("force_refresh=true")) checks++;
      return route.fulfill({ json: { status: "no_release", current_version: "0.1.0", has_update: false, force_update: false } });
    });
    const page = await context.newPage();
    page.on("pageerror", error => report.errors.push(error.message));
    page.on("console", message => { if (message.type() === "error") report.errors.push(message.text()); });
    await page.goto(`${origin}/#settings`, { waitUntil: "networkidle" });
    const section = page.locator(".telemetry-settings");
    await section.getByText("源码构建", { exact: true }).waitFor();
    assert.equal(await page.locator(".integrity-notice").count(), 0);
    assert.equal(await section.getByRole("switch").count(), 2);
    assert.match(await section.innerText(), /不采集业务数据/);

    async function capture(name) {
      await section.scrollIntoViewIfNeeded();
      const geometry = await page.evaluate(() => {
        const elements = [...document.querySelectorAll(".telemetry-settings *, .integrity-notice")];
        const overflow = elements.filter(element => {
          const rect = element.getBoundingClientRect();
          return rect.width && (rect.left < 0 || rect.right > innerWidth + 1);
        }).map(element => element.className);
        return { overflow, documentWidth: document.documentElement.scrollWidth,
          sidebar: getComputedStyle(document.querySelector(".sidebar")).backgroundColor,
          main: getComputedStyle(document.querySelector(".main")).backgroundColor };
      });
      assert.deepEqual(geometry.overflow, []);
      assert.equal(geometry.documentWidth, width);
      assert.equal(geometry.sidebar, "rgb(24, 24, 27)");
      assert.equal(geometry.main, "rgb(255, 255, 255)");
      const filename = `${name}-${width}.png`;
      await page.screenshot({ path: path.join(output, filename) });
      report.screenshots.push(filename);
      report.checks.push({ name, width, ...geometry });
    }
    await capture("source-build");
    await section.getByRole("switch", { name: "匿名使用与环境统计", exact: true }).click();
    await section.getByRole("switch", { name: "匿名使用与环境统计", exact: true }).getAttribute("data-state");
    assert.equal(writes.at(-1).telemetry_enabled, false);
    assert.equal(await section.getByRole("switch", { name: "构建完整性状态上报", exact: true }).isDisabled(), true);
    await section.getByRole("button", { name: "重置匿名 ID" }).click();
    await section.getByText("22222222-2222-4222-8222-222222222222").waitFor();
    assert.equal(writes.at(-1).reset_install_id, true);
    await section.getByRole("button", { name: "立即检查更新" }).click();
    await section.getByText("暂无公开发行版本。").waitFor();
    assert.equal(checks, 1);
    preferences = { ...preferences, build_info: { build_type: "custom_build", integrity_status: "modified", build_id: "a".repeat(64) } };
    await page.reload({ waitUntil: "networkidle" });
    await page.locator(".integrity-notice").waitFor();
    assert.match(await page.locator(".integrity-notice").innerText(), /SuperWiki 个人桌面版官方免费获取/);
    await capture("custom-build");
    preferences = { ...preferences, runtime_mode: "self_hosted", telemetry_supported: false,
      build_info: { build_type: "official_release", integrity_status: "verified", build_id: "b".repeat(64) } };
    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.locator(".integrity-notice").count(), 0);
    assert.equal(await section.getByRole("switch").count(), 0);
    assert.match(await section.innerText(), /自托管模式不创建匿名身份/);
    await capture("self-hosted");
    await context.close();
  }
  assert.deepEqual(report.errors, []);
} finally {
  await browser.close();
  await fs.writeFile(path.join(output, "report.json"), JSON.stringify(report, null, 2));
}
console.log(JSON.stringify(report, null, 2));
