const storage = chrome.storage.local;
const ready = storage.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });

async function setBadge(text, color) {
  try {
    await chrome.action.setBadgeText({ text });
    if (color) await chrome.action.setBadgeBackgroundColor({ color });
  } catch {
    // Ignore when badge API is unavailable in headless contexts.
  }
}

async function refreshBadge() {
  const { token, paused, crawling } = await storage.get([
    "token",
    "paused",
    "crawling",
  ]);
  if (!token) return setBadge("", "#6b4f3a");
  if (paused) return setBadge("||", "#d99a3a");
  if (crawling) return setBadge("...", "#4ea8de");
  return setBadge("ON", "#2d9c75");
}

async function post(action, credential, body) {
  const response = await fetch(
    "http://127.0.0.1:8000/api/zalo/bridge/" + action,
    {
      method: "POST",
      redirect: "error",
      credentials: "omit",
      cache: "no-store",
      headers: {
        "X-Tam-Extension": chrome.runtime.id,
        ...credential,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(15000),
    },
  );
  if (response.status === 403) return null;
  if (!response.ok) throw Error("sync");
  return response.json();
}

async function handle(message, sender) {
  await ready;
  const popup = sender.url === chrome.runtime.getURL("popup.html");
  const web =
    sender.tab &&
    sender.frameId === 0 &&
    sender.url?.startsWith("https://chat.zalo.me/");
  const { token, paused, syncedTotal } = await storage.get([
    "token",
    "paused",
    "syncedTotal",
  ]);

  if (popup && message.type === "quick_pair") {
    const result = await post("quick-pair", {}, {});
    if (!result?.token)
      return {
        error:
          "Không ghép nối nhanh được. Kiểm tra Tấm đang chạy trên máy này hoặc dùng mã ghép nối thủ công.",
      };
    await storage.set({
      token: result.token,
      paused: false,
      crawling: false,
      note: "Đã kết nối! Đang chờ đồng bộ từ chat.zalo.me.",
    });
    await refreshBadge();
    return { ok: true };
  }

  if (popup && message.type === "pair") {
    const result = await post("pair", { "X-Tam-Code": message.code }, {});
    if (!result?.token) return { error: "Mã sai hoặc đã hết hạn." };
    await storage.set({
      token: result.token,
      paused: false,
      crawling: false,
      note: "Đã ghép. Mở hoặc tải lại một hội thoại Zalo Web.",
    });
    await refreshBadge();
    return { ok: true };
  }

  if (popup && message.type === "toggle_pause") {
    await storage.set({ paused: !paused, crawling: false });
    await refreshBadge();
    return { ok: true };
  }

  if (
    token &&
    ((popup && message.type === "check") ||
      (web && message.type === "push" && !paused))
  ) {
    const valid = await post("check", { "X-Tam-Token": token }, {});
    if (!valid) {
      await storage.remove("token");
      await storage.set({
        paused: false,
        crawling: false,
        note: "Đã ngắt kết nối. Ghép lại trong Tấm.",
      });
      await refreshBadge();
      return { enabled: false };
    }
    await refreshBadge();
    if (popup) return valid;
  }

  if (!web) return { error: "Không có quyền." };
  if (!token || paused) return { enabled: false };
  if (message.type === "state") return { enabled: true };
  if (message.type === "note") {
    await storage.set({ note: message.note });
    return { ok: true };
  }
  if (message.type === "crawl_note") {
    await storage.set({
      note: message.note,
      crawling: Boolean(message.active),
    });
    await refreshBadge();
    return { ok: true };
  }
  if (message.type !== "push") return { ok: false };
  const report = await post(
    "push",
    { "X-Tam-Token": token },
    { messages: message.messages },
  );
  if (!report) {
    await storage.remove("token");
    await storage.set({
      crawling: false,
      note: "Đã ngắt kết nối. Ghép lại trong Tấm.",
    });
    await refreshBadge();
    return { enabled: false };
  }
  const added = report.added || 0;
  const note =
    new Date().toLocaleTimeString("vi-VN") +
    " · " +
    added +
    " tin mới, " +
    (report.updated || 0) +
    " sửa, " +
    (report.recalled || 0) +
    " thu hồi, " +
    (report.unchanged || 0) +
    " đã có, " +
    ((report.invalid || 0) +
      (report.outside || 0) +
      (report.undated || 0) +
      (report.conflict || 0)) +
    " bỏ qua.";
  await storage.set({
    note,
    syncedTotal: (syncedTotal || 0) + added,
    lastSync: new Date().toISOString(),
  });
  await refreshBadge();
  return { ok: true };
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  handle(msg, sender)
    .then(reply)
    .catch(async () => {
      const error =
        "Chưa đồng bộ được. Kiểm tra Tấm đang chạy và định dạng tin.";
      await storage.set({ note: error, crawling: false });
      await setBadge("!", "#c84b31");
      reply({ error });
    });
  return true;
});

chrome.runtime.onStartup?.addListener(() => {
  void refreshBadge();
});
void refreshBadge();
