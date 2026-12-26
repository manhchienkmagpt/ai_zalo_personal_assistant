const setup = document.querySelector("#setup"),
  quickButton = document.querySelector("#quick"),
  form = document.querySelector("form"),
  input = document.querySelector("input"),
  tools = document.querySelector("#tools"),
  recentButton = document.querySelector("#recent"),
  historyButton = document.querySelector("#history"),
  stopButton = document.querySelector("#stop"),
  pauseButton = document.querySelector("#pause"),
  pill = document.querySelector("#pill"),
  output = document.querySelector("output");

async function activeZaloTab() {
  if (!chrome.tabs?.query) return null;
  const tabs = await chrome.tabs.query({
    active: true,
    currentWindow: true,
  });
  const active = tabs.find((t) => t.url?.startsWith("https://chat.zalo.me/"));
  if (active) return active;
  const all = await chrome.tabs.query({ url: "https://chat.zalo.me/*" });
  return all[0] || null;
}

async function sendToZalo(type, extra = {}) {
  const tab = await activeZaloTab();
  if (!tab?.id) {
    output.textContent = "Hãy mở tab chat.zalo.me rồi bấm quét nhé.";
    return false;
  }
  try {
    await chrome.tabs.sendMessage(tab.id, { type, ...extra });
    return true;
  } catch {
    output.textContent = "Hãy tải lại tab chat.zalo.me (F5) rồi thử lại.";
    return false;
  }
}

async function render() {
  const { token, paused, crawling, note } = await chrome.storage.local.get([
    "token",
    "paused",
    "crawling",
    "note",
  ]);
  const paired = !!token;
  setup.hidden = paired;
  tools.hidden = !paired;
  pauseButton.hidden = !paired;
  stopButton.hidden = !paired || !crawling;
  recentButton.disabled = !!paused || !!crawling;
  historyButton.disabled = !!paused || !!crawling;
  pauseButton.textContent = paused ? "Bật lại đồng bộ" : "Tạm dừng đồng bộ";
  pill.dataset.on = String(paired && !paused);
  pill.textContent = !paired
    ? "Chưa ghép"
    : paused
      ? "Đang tạm dừng"
      : crawling
        ? "Đang quét…"
        : "Tự động bật";
  output.textContent = paused ? "Đang tạm dừng." : note || "";
}

quickButton.onclick = async () => {
  quickButton.disabled = true;
  output.textContent = "Đang kết nối với máy chủ Tấm…";
  try {
    const result = await chrome.runtime.sendMessage({ type: "quick_pair" });
    if (result?.error) {
      output.textContent = result.error;
      return;
    }
    await render();
    const tab = await activeZaloTab();
    if (tab?.id) {
      await sendToZalo("sync_recent", { limit: 12 });
    } else {
      output.textContent =
        "Đã kết nối Tấm! Mở chat.zalo.me để tin nhắn tự động đồng bộ.";
    }
  } finally {
    quickButton.disabled = false;
  }
};

form.onsubmit = async (e) => {
  e.preventDefault();
  const code = input.value.trim();
  input.value = "";
  const result = await chrome.runtime.sendMessage({ type: "pair", code });
  if (result.error) output.textContent = result.error;
  else await render();
};

pauseButton.onclick = async () => {
  await chrome.runtime.sendMessage({ type: "toggle_pause" });
};
recentButton.onclick = () => sendToZalo("sync_recent", { limit: 12 });
historyButton.onclick = () => sendToZalo("sync_history", { steps: 40 });
stopButton.onclick = () => sendToZalo("stop_auto");

chrome.storage.onChanged.addListener(render);
render();
chrome.runtime.sendMessage({ type: "check" }).then(render);
