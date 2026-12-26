import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import assert from "node:assert/strict";
const temp = mkdtempSync(join(tmpdir(), "tam-e2e-"));
const front = "http://127.0.0.1:3000",
  back = "http://127.0.0.1:8000";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const processes = [];
let browser;
async function start(url, cmd, args, cwd) {
  if (await fetch(url).catch(() => null))
    throw Error("Port already in use " + url);
  const p = spawn(cmd, args, {
    cwd,
    windowsHide: true,
    stdio: "inherit",
    env: {
      ...process.env,
      AGY_ENABLED: "false",
      DATA_DIR: temp,
      TELEGRAM_BOT_TOKEN: "",
      EMBEDDING_MODEL: "",
      NEXT_TELEMETRY_DISABLED: "1",
    },
  });
  processes.push(p);
  for (let i = 0; i < 60; i++) {
    if (p.exitCode !== null) throw Error("Failed startup");
    if ((await fetch(url).catch(() => null))?.ok) return;
    await sleep(400);
  }
  throw Error("Timeout " + url);
}
try {
  await start(
    back + "/api/status",
    resolve("../backend/.venv/Scripts/python.exe"),
    [
      "-m",
      "uvicorn",
      "app.main:app",
      "--port",
      "8000",
      "--log-level",
      "warning",
    ],
    resolve("../backend"),
  );
  await start(
    front,
    process.execPath,
    ["node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1"],
    process.cwd(),
  );
  browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({
    viewport: { width: 1400, height: 900 },
  });
  const errors = [];
  page.on("pageerror", (e) => {
    errors.push(e.message);
    console.error(e);
  });
  page.setDefaultTimeout(9000);
  await page.goto(front);
  await page.getByText("Đã kết nối").waitFor();
  await page.waitForTimeout(900);
  console.log(temp);
  const shot = (name) => page.screenshot({ path: join(temp, name + ".png") });
  const sprite = page.locator(".tam-sprite");
  await sprite.waitFor();
  assert.match(
    await sprite.evaluate((el) => getComputedStyle(el).backgroundImage),
    /tam-student-sprites\.png/,
  );
  await page.evaluate(async () => {
    const sheet = new Image();
    sheet.src = "/tam-student-sprites.png";
    await sheet.decode();
    if (sheet.naturalWidth * 2 !== sheet.naturalHeight * 3)
      throw new Error("Expected a 3 × 2 sprite sheet");
  });
  await page.evaluate(() => document.fonts.ready);
  assert.equal(
    await page.evaluate(
      () => getComputedStyle(document.documentElement).colorScheme,
    ),
    "dark",
  );
  await shot("home");
  await page.getByRole("button", { name: "Chào Tấm" }).click();
  await page.locator('.tam-sprite[data-frame="5"]').waitFor();
  await shot("happy");
  await page.waitForTimeout(2000);
  await page.setViewportSize({ width: 390, height: 844 });
  await shot("mobile");
  await page.setViewportSize({ width: 1366, height: 720 });
  await shot("laptop");
  await page.setViewportSize({ width: 1400, height: 900 });
  await page.locator('nav a[href="/vault"]').click();
  await page.getByText("Nạp demo 3 tháng").click();
  await page.getByText("Gỡ dữ liệu mẫu").waitFor();
  await page.locator("input[type=file]").setInputFiles({
    name: "test.md",
    mimeType: "text/markdown",
    buffer: Buffer.from("Ghi chú về Tấm"),
  });
  await page.getByText("test.md").waitFor();
  await shot("vault");
  await page.locator('nav a[href="/graph"]').click();
  await page.locator(".network canvas").first().waitFor();
  await page.waitForTimeout(900);
  await shot("graph");
  const slider = page.getByRole("slider");
  await slider.press("Home");
  await page.waitForTimeout(500);
  await shot("first");
  const node = await page.locator(".network").evaluate((el) => {
    for (const c of el.querySelectorAll("canvas")) {
      const ctx = c.getContext("2d");
      const bytes = ctx.getImageData(0, 0, c.width, c.height).data;
      for (let i = 0; i < bytes.length; i += 4) {
        if (
          bytes[i + 3] === 255 &&
          bytes[i] === 189 &&
          bytes[i + 1] === 154 &&
          bytes[i + 2] === 255
        )
          return { x: (i / 4) % c.width, y: Math.floor(i / 4 / c.width) + 6 };
      }
    }
  });
  assert.ok(node);
  await page.locator(".network").click({ position: node });
  await page.locator(".inspector .excerpt").first().waitFor();
  await shot("inspector");
  await slider.press("End");
  await page.locator('nav a[href="/timeline"]').click();
  await page.getByText("39 ký ức", { exact: true }).waitFor();
  await page.getByPlaceholder("Tìm trong ký ức").fill("cơ sở dữ liệu");
  await page.waitForTimeout(500);
  await shot("timeline");
  await page.locator('nav a[href="/"]').click();
  await page
    .locator("textarea")
    .fill(
      "Trước đây mình từng định dùng cơ sở dữ liệu gì cho đồ án, và sau đó vì sao mình đổi?",
    );
  await page.locator("textarea").press("Enter");
  await page
    .locator(".reply")
    .getByText(/PostgreSQL/)
    .first()
    .waitFor();
  await shot("chat");
  await page.reload();
  await page.locator(".evidence a").first().waitFor();
  await page.locator(".evidence a").first().click();
  await page.locator('.moment[data-focus="true"]').waitFor();
  assert.equal(
    await page.locator('.moment[data-focus="true"]').getAttribute("id"),
    new URL(page.url()).hash.slice(1),
  );
  await shot("citation");
  assert.deepEqual(errors, []);
  console.log("E2E OK");
} finally {
  await browser?.close();
  for (const p of processes) p.kill();
}
