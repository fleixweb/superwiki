import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE_PATH || "playwright"
);
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const output = path.join(root, "tmp/visual");
const origin = process.env.SUPERWIKI_WEB_URL || "http://localhost:5173";
const token = process.env.SUPERWIKI_VISUAL_TOKEN;
assert.ok(
  token,
  "Set SUPERWIKI_VISUAL_TOKEN to authenticate against the real local API",
);
await fs.mkdir(output, { recursive: true });

async function read(endpoint) {
  const response = await fetch(`${origin}/api/v1/admin/${endpoint}`, {
    headers: { "X-Local-Admin-Token": token },
    signal: AbortSignal.timeout(10000),
  });
  assert.equal(response.status, 200, endpoint);
  return response.json();
}
const [products, imports, proposals, fields, runtimeInfo] = await Promise.all([
  read("products"),
  read("imports"),
  read("proposals"),
  read("fields"),
  read("settings/runtime-info"),
]);
const imageProduct = products.find((item) => item.images?.length);
const modelProduct = products.find((item) => item.model_code);
const pendingJob = imports.find((item) => item.status === "review_required");
const imageJob = imports.find((item) => item.status === "published");
const detailFixture = imageProduct
  ? await read(`products/${imageProduct.product_id}?audience=internal`)
  : null;
const browser = await chromium.launch({
  headless: true,
  ...(process.env.CHROMIUM_PATH
    ? { executablePath: process.env.CHROMIUM_PATH }
    : {}),
  args: ["--no-sandbox", "--no-proxy-server"],
});
const report = {
  generatedAt: new Date().toISOString(),
  data: {
    products: products.length,
    imports: imports.length,
    proposals: proposals.length,
    fields: fields.length,
  },
  screenshots: [],
  errors: [],
  missingAssets: [],
  requests: [],
  checks: [],
};

try {
  for (const [width, height] of [
    [1440, 900],
    [960, 640],
  ]) {
    const context = await browser.newContext({ viewport: { width, height } });
    await context.addInitScript((credential) => {
      localStorage.setItem("superwiki_admin_token", credential);
      localStorage.setItem("superwiki_api_base_url", "");
    }, token);
    await context.route("**/*", (route) => {
      const request = route.request();
      const url = new URL(request.url());
      const readOperation =
        url.pathname === "/api/v1/admin/search" ||
        /^\/api\/v1\/admin\/workflows\/[^/]+\/run$/.test(url.pathname);
      if (
        !["GET", "HEAD", "OPTIONS"].includes(request.method()) &&
        !readOperation
      ) {
        report.errors.push(
          `Unexpected write blocked: ${request.method()} ${url.pathname}`,
        );
        return route.abort();
      }
      return route.continue();
    });
    const page = await context.newPage();
    page.on("pageerror", (error) =>
      report.errors.push(`${width}: ${error.message}`),
    );
    page.on("console", (message) => {
      if (!["error", "warning"].includes(message.type())) return;
      if (
        message.location().url.includes("/api/v1/assets/") &&
        message.text().includes("404")
      )
        return;
      report.errors.push(`${width}: ${message.type()}: ${message.text()}`);
    });
    page.on("response", (response) => {
      const endpoint = new URL(response.url()).pathname;
      if (response.status() === 404 && endpoint.startsWith("/api/v1/assets/"))
        report.missingAssets.push(endpoint);
      else if (response.status() >= 400)
        report.errors.push(`${width}: HTTP ${response.status()} ${endpoint}`);
    });
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (
        url.pathname.startsWith("/api/v1/assets/") ||
        url.searchParams.has("audience")
      )
        report.requests.push({
          width,
          path: `${url.pathname}${url.search}`,
          authenticated:
            !!request.headers()["x-local-admin-token"] ||
            !!request.headers().authorization,
        });
    });
    const activePanel = () => page.locator(".page-panel:not([hidden])");
    async function capture(name) {
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(100);
      const checks = await page.evaluate(() => {
        const visible = (element) =>
          element.getClientRects().length &&
          getComputedStyle(element).visibility !== "hidden" &&
          !element.closest('[aria-hidden="true"]');
        const panel = document.querySelector(".page-panel:not([hidden])");
        const elements = [...panel.querySelectorAll("*")].filter(visible);
        const overflow = elements
          .filter((element) => {
            const rect = element.getBoundingClientRect();
            return rect.right > innerWidth + 2 || rect.left < -2;
          })
          .map((element) => `${element.tagName}.${element.className}`);
        const monoChinese = elements
          .filter(
            (element) =>
              getComputedStyle(element).fontFamily.includes("Mono") &&
              [...element.childNodes].some(
                (node) =>
                  node.nodeType === Node.TEXT_NODE &&
                  /[\u3400-\u9fff]/.test(node.textContent),
              ),
          )
          .map((element) => element.textContent.slice(0, 70));
        const primary = [...document.querySelectorAll(".btn-primary")]
          .filter(visible)
          .map((element) => element.textContent.trim());
        return {
          width: innerWidth,
          documentWidth: document.documentElement.scrollWidth,
          sidebar: getComputedStyle(document.querySelector(".sidebar"))
            .backgroundColor,
          main: getComputedStyle(document.querySelector(".main"))
            .backgroundColor,
          topbar: document.querySelector(".topbar").getBoundingClientRect()
            .height,
          primary,
          overflow,
          monoChinese,
        };
      });
      report.checks.push({ name, width, ...checks });
      const filename = `${name}-${width}.png`;
      await page.screenshot({ path: path.join(output, filename) });
      report.screenshots.push(filename);
      console.log(JSON.stringify({ screenshot: filename, ...checks }));
    }
    async function navigate(key) {
      await page.goto(`${origin}/#${key}`, { waitUntil: "networkidle" });
      await activePanel()
        .locator(".loading-rows")
        .waitFor({ state: "hidden", timeout: 10000 })
        .catch(() => {});
    }
    await navigate("products");
    assert.ok(
      await activePanel()
        .getByText(`全部产品 ${products.length}`, { exact: false })
        .count(),
    );
    await capture("products");
    await page.getByRole("button", { name: "新建产品", exact: true }).click();
    await capture("create-product");
    await page.getByRole("button", { name: "取消", exact: true }).click();
    if (products[0]) {
      await activePanel()
        .getByRole("checkbox", {
          name: `选择 ${products[0].display_name}`,
          exact: true,
        })
        .check();
      await activePanel().getByRole("button", { name: "预览发布范围" }).click();
      await capture("product-publish-scope");
      await page.getByRole("button", { name: "取消", exact: true }).click();
      await activePanel().getByRole("button", { name: "取消选择" }).click();
    }
    if (imageProduct) {
      await navigate(`products/${imageProduct.product_id}`);
      await activePanel().locator(".featured-image").waitFor();
      await page.waitForFunction(() =>
        [...document.querySelectorAll(".page-panel:not([hidden]) img")].every(
          (image) => image.complete && image.naturalWidth > 0,
        ),
      );
      await capture("product-detail");
      const expectedFieldCount = Object.entries(detailFixture.fields).filter(
        ([key, value]) =>
          key !== "images" &&
          value !== null &&
          value !== "" &&
          value !== undefined,
      ).length;
      assert.ok(
        (await activePanel().locator(".property-row").count()) >=
          expectedFieldCount,
        "real product fields must all be visible",
      );
      await activePanel().locator(".featured-image").click();
      await capture("product-image-lightbox");
      await page.getByRole("button", { name: "关闭", exact: true }).click();
      await Promise.all([
        page.waitForResponse(
          (response) =>
            response
              .url()
              .includes(`/${imageProduct.product_id}?audience=external`) &&
            response.status() === 200,
        ),
        activePanel()
          .getByRole("button", { name: "客户视角", exact: true })
          .click(),
      ]);
      await page.waitForTimeout(100);
      assert.equal(
        await activePanel().locator(".featured-image").count(),
        0,
        "catalog image must be hidden externally",
      );
      await capture("product-external");
      for (const key of detailFixture.internal_only_keys) {
        const rawValue = detailFixture.fields[key];
        if (typeof rawValue === "string" && rawValue.length > 1)
          assert.equal(
            await activePanel()
              .locator(".property-value")
              .filter({ hasText: rawValue })
              .count(),
            0,
            `internal field ${key} must be hidden`,
          );
      }
      await activePanel()
        .getByRole("button", { name: "内部视角", exact: true })
        .click();
      await page.waitForTimeout(150);
      await activePanel().getByRole("tab", { name: "版本记录" }).click();
      await capture("product-versions");
      await page.getByRole("button", { name: "字段词典", exact: true }).click();
      await page.locator('[data-page="fields"]:not([hidden])').waitFor();
      await page
        .getByRole("button", { name: "产品知识库", exact: true })
        .click();
      await page.waitForURL(`**/#products/${imageProduct.product_id}`);
      await page.locator('[data-page="products"]:not([hidden])').waitFor();
      assert.ok(
        await activePanel()
          .getByRole("tab", { name: "版本记录", selected: true })
          .count(),
        "detail tab must survive page navigation",
      );
    }
    await navigate("imports");
    if (imageJob) {
      await activePanel()
        .getByRole("combobox", { name: "选择导入批次" })
        .selectOption(imageJob.import_job_id);
      await page.waitForTimeout(250);
      await capture("imports-source-image");
    }
    if (pendingJob) {
      await activePanel()
        .getByRole("combobox", { name: "选择导入批次" })
        .selectOption(pendingJob.import_job_id);
      await page.waitForTimeout(250);
      await capture("imports-pending");
      await activePanel().getByRole("button", { name: "批量审核范围" }).click();
      await capture("import-batch-confirm");
      await page.getByRole("button", { name: "取消", exact: true }).click();
    }
    await navigate("proposals");
    await capture("proposals");
    await navigate("search");
    await activePanel()
      .getByRole("textbox", { name: "检索问题" })
      .fill(modelProduct?.model_code || products[0]?.display_name || "产品");
    await Promise.all([
      page.waitForResponse(
        (response) =>
          new URL(response.url()).pathname === "/api/v1/admin/search",
      ),
      activePanel().getByRole("button", { name: "检索", exact: true }).click(),
    ]);
    await page.waitForTimeout(200);
    await capture("search-results");
    if (process.env.VERIFY_WORKFLOW === "1") {
      await activePanel()
        .getByRole("textbox", { name: "检索问题" })
        .fill(products[0]?.display_name || "产品");
      for (const workflow of [
        "product_qa",
        "product_description_draft",
        "customer_reply_draft",
        "quotation_prep",
      ]) {
        await activePanel()
          .getByRole("combobox", { name: "RAG 工作流" })
          .selectOption(workflow);
        await Promise.all([
          page.waitForResponse(
            (response) => response.url().includes(`/workflows/${workflow}/run`),
            { timeout: 20000 },
          ),
          activePanel().getByRole("button", { name: "运行工作流" }).click(),
        ]);
        await page.waitForTimeout(100);
        await capture(`workflow-${workflow}`);
        assert.ok(
          await activePanel().locator(".citation").count(),
          "known published product should have real workflow citations",
        );
      }
    }
    await activePanel().getByRole("tab", { name: "操作审计时间线" }).click();
    await page.waitForTimeout(200);
    await capture("audit");
    await navigate("fields");
    assert.equal(
      await activePanel().locator(".list-row").count(),
      fields.length,
    );
    await capture("fields");
    await page.getByRole("button", { name: "新增字段", exact: true }).click();
    await capture("create-field");
    await page.getByRole("button", { name: "取消", exact: true }).click();
    await navigate("settings");
    await capture("settings");
    for (const client of ["Claude", "Codex", "Gemini", "通用 JSON"]) {
      await activePanel()
        .getByRole("button", { name: client, exact: true })
        .click();
      const snippet = await activePanel().locator("pre").textContent();
      assert.ok(path.isAbsolute(runtimeInfo.storage_root));
      if (client === "Codex") {
        assert.ok(
          snippet.includes(
            `SUPERWIKI_STORAGE_ROOT = ${JSON.stringify(runtimeInfo.storage_root)}`,
          ),
        );
      } else {
        assert.equal(
          JSON.parse(snippet).mcpServers.superwiki.env.SUPERWIKI_STORAGE_ROOT,
          runtimeInfo.storage_root,
        );
      }
    }
    await page
      .getByRole("button", { name: "本地核心连接设置", exact: true })
      .click();
    assert.equal(
      await page
        .locator('input[name="superwiki_api_base"]')
        .getAttribute("autocomplete"),
      "off",
    );
    assert.equal(
      await page
        .locator('input[name="superwiki_local_token"]')
        .getAttribute("autocomplete"),
      "new-password",
    );
    await capture("connection-popover");
    await page.getByRole("button", { name: "取消", exact: true }).click();
    await page.keyboard.press("Control+k");
    await page
      .locator("[cmdk-input]")
      .fill(modelProduct?.model_code || products[0]?.display_name || "产品");
    await capture("command-palette");
    if (modelProduct) {
      await page
        .locator("[cmdk-item]")
        .filter({ hasText: modelProduct.model_code })
        .click();
      await page.waitForURL(`**/#products/${modelProduct.product_id}`);
    }
    await context.close();
  }
} finally {
  await browser.close();
  await fs.writeFile(
    path.join(output, "report.json"),
    `${JSON.stringify(report, null, 2)}\n`,
  );
}
assert.deepEqual(report.errors, [], "Browser warnings, runtime or HTTP errors");
assert.deepEqual(
  report.missingAssets,
  [],
  "Every referenced image asset must be available",
);
for (const check of report.checks) {
  assert.equal(check.width, check.documentWidth, check.name);
  assert.deepEqual(check.overflow, [], `${check.name}: clipped element`);
  assert.deepEqual(
    check.monoChinese,
    [],
    `${check.name}: Chinese monospace text`,
  );
  assert.ok(
    check.primary.length <= 1,
    `${check.name}: multiple primary actions`,
  );
}
console.log(
  `Verified ${report.screenshots.length} screenshots against the real API; report: ${path.join(output, "report.json")}`,
);
