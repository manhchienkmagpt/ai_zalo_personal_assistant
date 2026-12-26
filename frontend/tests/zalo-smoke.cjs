// Run from frontend after npm run build. Uses its own temporary store, never a live Zalo account.
const { chromium } = require("playwright-core");
const { spawn } = require("node:child_process");
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const home = fs.mkdtempSync(
  path.join(require("node:os").tmpdir(), "tam-smoke-"),
);
const services = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function service(bin, args, cwd) {
  const proc = spawn(bin, args, {
    cwd,
    env: {
      ...process.env,
      DATA_DIR: home,
      ZALO_INBOX: path.join(home, "zalo", "inbox"),
      ZALO_SYNC_SECONDS: "0",
      AGY_ENABLED: "false",
      EMBEDDING_MODEL: "",
      TELEGRAM_BOT_TOKEN: "",
      NEXT_TELEMETRY_DISABLED: "1",
    },
    windowsHide: true,
    stdio: ["ignore", "ignore", "inherit"],
  });
  services.push(proc);
}
async function main() {
  let browser;
  try {
    for (const port of [8000, 3000]) {
      const addr = "http://127.0.0.1:" + port;
      if (await fetch(addr).catch(() => null))
        throw Error("Port already in use: " + port);
    }
    service(
      path.resolve("../backend/.venv/Scripts/python.exe"),
      [
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
        "--log-level",
        "warning",
      ],
      "../backend",
    );
    service(
      process.execPath,
      [
        "node_modules/next/dist/bin/next",
        "start",
        "-H",
        "127.0.0.1",
        "-p",
        "3000",
      ],
      process.cwd(),
    );
    for (let n = 0; n < 60; n++) {
      if (services.some((s) => s.exitCode !== null))
        throw Error("Could not start isolated test services");
      if (
        (await fetch("http://127.0.0.1:8000/api/status").catch(() => null))?.ok
      )
        break;
      await sleep(250);
    }
    browser = await chromium.launch({
      channel: "chrome",
      headless: true,
      args: ["--disable-background-networking"],
    });
    const page = await browser.newPage({
      viewport: { width: 1360, height: 860 },
    });
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const btn = (name) => page.getByRole("button", { name, exact: true });
    const snap = async (name) => {
      if (process.env.TAM_SHOTS)
        await page.screenshot({
          path: path.join(process.env.TAM_SHOTS, name + ".png"),
          fullPage: true,
        });
    };
    const closed = async () => btn("Đóng").click();
    const submit = async (q) => {
      await page.locator("textarea").fill(q);
      await btn("Gửi câu hỏi").click();
    };
    await page.goto("http://127.0.0.1:3000", { waitUntil: "networkidle" });
    await page.waitForTimeout(3100);
    await snap("tam-entry");
    await btn("Dữ liệu Zalo").click();
    const fixture = {
      conversation_id: "c",
      conversation: "Nhóm đồ án",
      exported_at: new Date().toISOString(),
      messages: [
        {
          id: "1",
          sender_id: "u",
          sender: "Minh",
          sent_at: new Date(Date.now() - 60000).toISOString(),
          text: "Hạn nộp đồ án là 17h thứ Sáu. Cần nộp báo cáo PDF và mã nguồn. Sau đó đóng gói thành tệp ZIP và kiểm tra lại trước khi gửi. Nhóm mình nhớ kiểm tra lại cả bản trình chiếu để chuẩn bị cho buổi thuyết trình nhé.",
        },
      ],
    };
    await page.locator("input[type=file]").setInputFiles({
      name: "test.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(fixture)),
    });
    await page
      .getByText(/1 tin nhắn · 0 tệp/)
      .last()
      .waitFor();
    await snap("tam-data");
    await closed();
    await submit("Hạn nộp đồ án khi nào?");
    await page.locator(".za-sources summary").first().waitFor();
    await page.locator(".za-line").click();
    await btn("Tiếp").waitFor();
    await page.keyboard.press("Space");
    await page.waitForTimeout(200);
    await page.locator(".za-line").click();
    await snap("tam-reply");
    await page.locator("summary").first().click();
    await page.getByText(/Trích tin nhắn/).waitFor();
    await snap("tam-source");
    await btn("Nhật ký trò chuyện").click();
    await page.locator("dialog .za-user").waitFor();
    await closed();
    await btn("Đồ thị tri thức Zalo").click();
    await page.getByText(/giới hạn 3 tháng/).waitFor();
    await page.waitForTimeout(450);
    await snap("tam-graph");
    await closed();
    await page.locator("textarea").fill("bản nháp");
    await btn("Chatbot").click();
    assert.equal(await page.locator("textarea").inputValue(), "bản nháp");
    await snap("tam-chat");
    await btn("Cuộc trò chuyện mới").click();
    assert.equal(await page.locator("textarea").inputValue(), "");
    await submit("xin chào");
    await page.locator(".za-reply").waitFor();
    await btn("Lịch sử trò chuyện").click();
    await page.locator("dialog button").filter({ hasText: "Hạn nộp" }).click();
    assert.equal(await page.locator("textarea").inputValue(), "bản nháp");
    await btn("Kiểu game").click();
    await page.locator(".za-sources summary").first().waitFor();
    // Delay delivery of a real response until another conversation is visible.
    let release, ready;
    const deliver = new Promise((r) => {
      release = r;
    });
    const intercepted = new Promise((r) => {
      ready = r;
    });
    await page.route("**/api/zalo/threads/*", async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      const response = await route.fetch();
      ready();
      await deliver;
      await route.fulfill({ response });
    });
    await submit("Hạn nộp đồ án?");
    await Promise.race([
      intercepted,
      sleep(5000).then(() => {
        throw Error("No reply");
      }),
    ]);
    await btn("Lịch sử trò chuyện").click();
    await page.locator("dialog button").filter({ hasText: "xin chào" }).click();
    await page
      .getByText(/Tấm đây!/)
      .first()
      .waitFor({ state: "attached" });
    release();
    await page.waitForFunction(() =>
      document.querySelector("textarea").placeholder.includes("Nhắn tin"),
    );
    assert.equal(await page.locator(".za-sources summary").count(), 0);
    await btn("Lịch sử trò chuyện").click();
    await page.locator("dialog button").filter({ hasText: "Hạn nộp" }).click();
    await page.locator(".za-sources summary").first().waitFor();
    await page.locator("textarea").fill("bản nháp");
    await page.keyboard.press("Space");
    assert.equal(await page.locator("textarea").inputValue(), "bản nháp ");
    await page.locator("textarea").blur();
    await page.keyboard.press("Space");
    for (const [width, height] of [
      [390, 844],
      [320, 568],
      [768, 1024],
      [1280, 720],
    ]) {
      await page.setViewportSize({ width, height });
      await snap("tam-" + width);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await btn("Nhật ký trò chuyện").click();
      await closed();
    }
    await page.setViewportSize({ width: 1360, height: 860 });
    await require("./zalo-bridge.cjs")(page);
    assert.deepEqual(errors, []);
    console.log("Zalo UI smoke passed");
  } finally {
    await browser?.close();
    for (const proc of services) if (proc.exitCode === null) proc.kill();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
