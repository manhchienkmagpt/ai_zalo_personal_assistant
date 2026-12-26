// Chrome extension + API, using a synthetic page in an isolated profile.
const { chromium } = require("playwright-core"),
  path = require("node:path"),
  assert = require("node:assert/strict");
module.exports = async function checkBridge(app) {
  const context = await chromium.launchPersistentContext("", {
    channel: "chrome",
    headless: true,
    timeout: 12000,
    ignoreDefaultArgs: ["--disable-extensions"],
    args: [
      "--disable-background-networking",
      "--enable-unsafe-extension-debugging",
    ],
  });
  try {
    const client = await context.browser().newBrowserCDPSession();
    const { id } = await client.send("Extensions.loadUnpacked", {
      path: path.resolve("../zalo-extension"),
    });
    const popup = await context.newPage();
    popup.setDefaultTimeout(5000);
    await popup.goto("chrome-extension://" + id + "/popup.html");
    await app.getByRole("button", { name: "Dữ liệu Zalo" }).click();
    await app.getByRole("button", { name: "Tạo mã ghép nối" }).click();
    const code = await app.locator(".za-web code:visible").innerText();
    await popup.locator("input").fill(code);
    await popup.locator("form button").click();
    await popup.locator("#pause").waitFor();
    const session = await app.evaluate(() =>
      localStorage.getItem("tam.z.session"),
    );
    const status = () =>
      fetch("http://127.0.0.1:8000/api/zalo/status", {
        headers: { "X-Tam-Session": session },
      }).then((r) => r.json());
    assert((await status()).paired);
    const web = await context.newPage();
    await web.route("**/*", (route) =>
      route.request().url() === "https://chat.zalo.me/"
        ? route.fulfill({
            contentType: "text/html;charset=utf-8",
            body: `<!doctype html>
    <div class="chat-info__name">Nhóm sách</div>
    <div id="messageView" data-conversation-id="room">
    <div class="chat-item" data-message-id="missing"><div class="message-text">Không có ngày</div></div>
    <div class="chat-date">Hôm qua</div>
    <div hidden class="chat-item" data-message-id="hidden"><time>09:01</time><div class="message-text">Không hiển thị</div></div>
    <div class="chat-item"><div id="message-frame_123"><div class="sender-name">An</div><div class="text-is-selectable">Trả sách buổi sáng.</div><time>09:00</time></div></div>
    </div>`,
          })
        : route.abort(),
    );
    await web.goto("https://chat.zalo.me/");
    async function report(text) {
      try {
        await popup
          .locator("output")
          .filter({ hasText: text })
          .waitFor({ timeout: 6500 });
      } catch {
        throw Error("Bridge: " + (await popup.locator("output").innerText()));
      }
    }
    await report("1 tin mới");
    assert.equal((await status()).count, 2);
    await web.evaluate(() => {
      document.querySelector("#message-frame_123").dataset.edited = "true";
      document.querySelector(".text-is-selectable").textContent =
        "Trả sách buổi chiều.";
    });
    await report("1 sửa");
    assert.equal((await status()).count, 2);
    await popup.locator("#pause").click();
    await report("Đang tạm dừng");
    await web.evaluate(() => {
      document.querySelector("#message-frame_123").dataset.status = "recalled";
    });
    await web.waitForTimeout(1200);
    assert.equal((await status()).count, 2);
    await popup.locator("#pause").click();
    await web.evaluate(() => document.body.append(" "));
    await report("1 thu hồi");
    assert.equal((await status()).count, 1);
    // Verify real-world Zalo Web grouped messages (inherited sender & burst time) + file cards + outgoing .me
    await web.evaluate(() => {
      const view = document.querySelector("#messageView");
      view.removeAttribute("data-conversation-id");
      const wrap = document.createElement("div");
      wrap.innerHTML = `
        <div class="chat-item" id="bb_msg_id_201"><div class="sender-name">Hùng</div><div class="text-is-selectable">Mình gửi slide báo cáo nhé.</div></div>
        <div class="chat-item" id="bb_msg_id_202"><div class="file-message__content-title">bao-cao-kma.pdf</div><span class="card-send-time__sendTime">10:15</span></div>
        <div class="chat-item me" id="bb_msg_id_203"><div class="text-is-selectable">Ok cảm ơn cậu!</div><span class="card-send-time__sendTime">10:16</span></div>
      `;
      view.appendChild(wrap);
    });
    await report("3 tin mới");
    assert.equal((await status()).count, 4);
    await app
      .getByRole("button", { name: "Ngắt kết nối" })
      .click({ timeout: 15000 });
    await app.getByRole("button", { name: "Tạo mã ghép nối" }).waitFor();
    assert(!(await status()).paired);
    await popup.reload();
    await popup.locator("form").waitFor();
    console.log(
      "Chrome extension pairing, live sync, edit, pause, recall and revocation passed",
    );
  } finally {
    await context.close();
  }
};
