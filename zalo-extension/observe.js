(() => {
  const send = (type, data = {}) =>
    chrome.runtime.sendMessage({ type, ...data });
  const recent = new Map();
  let running = false,
    timer,
    lastNote = "";
  let crawl = { active: false, stop: false, status: "" };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  async function scan(hint = {}) {
    timer = undefined;
    if (running || document.hidden) return { pushed: 0 };
    running = true;
    let pushed = 0;
    try {
      const state = await send("state");
      if (!state?.enabled) {
        recent.clear();
        lastNote = "";
        return { pushed: 0 };
      }
      const { rows, note, conversation, diag } = readZaloView(hint);
      if (!rows) {
        if (note && note !== lastNote) await send("note", { note });
        lastNote = note || "";
        return { pushed: 0, conversation, note, diag };
      }
      const updates = [];
      for (const row of rows) {
        const key = JSON.stringify([row.conversation_id, row.id]);
        const hash = await crypto.subtle.digest(
          "SHA-256",
          new TextEncoder().encode(JSON.stringify(row)),
        );
        const fingerprint = String.fromCharCode(...new Uint8Array(hash));
        if (recent.get(key) !== fingerprint)
          updates.push({ row, key, fingerprint });
      }
      for (let i = 0; i < updates.length; i += 40) {
        if (document.hidden) break;
        const batch = updates.slice(i, i + 40);
        const result = await send("push", {
          messages: batch.map((u) => u.row),
        });
        if (!result?.ok) break;
        lastNote = "";
        pushed += batch.length;
        for (const { key, fingerprint } of batch) {
          recent.set(key, fingerprint);
          if (recent.size > 4000) recent.delete(recent.keys().next().value);
        }
      }
      return { pushed, conversation, totalVisible: rows.length, diag };
    } catch {
      if (!chrome.runtime?.id) {
        observer.disconnect();
        clearInterval(interval);
      }
      return { pushed: 0 };
    } finally {
      running = false;
    }
  }

  function findScrollable() {
    const candidates = [
      document.querySelector("#messageViewContainer > .transform-gpu"),
      document.querySelector("#messageViewScroll"),
      document.querySelector("#messageViewContainer"),
      document.querySelector("#messageView"),
      document.querySelector("#messageList"),
      document.querySelector(".chat-message-list"),
      document.querySelector("[role='log']"),
    ].filter(Boolean);
    for (const el of candidates) {
      let cur = el;
      for (let d = 0; d < 4 && cur; d++) {
        const overflowY = getComputedStyle(cur).overflowY;
        if (
          cur.scrollHeight > cur.clientHeight + 20 &&
          (overflowY === "scroll" || overflowY === "auto")
        )
          return cur;
        cur = cur.parentElement;
      }
    }
    for (const el of candidates) {
      let cur = el;
      for (let d = 0; d < 4 && cur; d++) {
        if (cur.scrollHeight > cur.clientHeight + 20) return cur;
        cur = cur.parentElement;
      }
      if (el) return el;
    }
    return null;
  }

  async function reportCrawl(status) {
    crawl.status = status;
    await send("crawl_note", { note: status, active: crawl.active });
  }

  async function crawlHistory(maxSteps = 40) {
    if (crawl.active) return;
    crawl = { active: true, stop: false, status: "Đang quét lịch sử hội thoại…" };
    await reportCrawl(crawl.status);
    let totalPushed = 0;
    let stuck = 0;
    try {
      const box = findScrollable();
      const first = await scan();
      totalPushed += first.pushed;
      if (!box) {
        await reportCrawl(
          "Không tìm thấy khung tin nhắn để cuộn. Hãy mở một cuộc trò chuyện.",
        );
        return;
      }
      const cutoff = Date.now() - 92 * 86400000;
      for (let step = 1; step <= maxSteps && !crawl.stop && !document.hidden; step++) {
        const beforeHeight = box.scrollHeight;
        const beforeTop = box.scrollTop;
        box.scrollTop = Math.max(0, box.scrollTop - Math.max(box.clientHeight * 0.85, 500));
        await sleep(750);
        const res = await scan();
        totalPushed += res.pushed;
        const view = readZaloView();
        const oldest = view.rows?.reduce(
          (min, r) => (r.sent_at && Date.parse(r.sent_at) < min ? Date.parse(r.sent_at) : min),
          Infinity,
        );
        await reportCrawl(
          `Quét lịch sử (${res.conversation || "hội thoại"}) · bước ${step}/${maxSteps} · +${totalPushed} tin`,
        );
        if (oldest && oldest < cutoff) break;
        if (box.scrollTop === 0 && box.scrollHeight === beforeHeight && beforeTop === 0) {
          stuck += 1;
          if (stuck >= 2) break;
        } else {
          stuck = 0;
        }
      }
      await reportCrawl(
        crawl.stop
          ? `Đã dừng quét lịch sử · đồng bộ +${totalPushed} tin.`
          : `Hoàn tất quét lịch sử · đồng bộ +${totalPushed} tin.`,
      );
    } finally {
      crawl.active = false;
      crawl.stop = false;
      await send("crawl_note", { note: crawl.status, active: false });
    }
  }

  async function crawlRecentChats(maxChats = 12) {
    if (crawl.active) return;
    crawl = { active: true, stop: false, status: "Đang quét các hội thoại gần đây…" };
    await reportCrawl(crawl.status);
    let totalPushed = 0;
    let visited = 0;
    try {
      const rawItems = Array.from(document.querySelectorAll(".conv-item"));
      const fallbackItems = rawItems.length
        ? rawItems
        : Array.from(
            document.querySelectorAll(
              ".msg-item, [data-id='div_TabMsg_ThrdChItem']",
            ),
          );
      const items = fallbackItems.filter(
        (el) =>
          !!el.getClientRects().length &&
          getComputedStyle(el).visibility === "visible",
      );
      if (!items.length) {
        const res = await scan();
        await reportCrawl(
          `Không thấy danh sách hội thoại bên trái. Đã đồng bộ +${res.pushed} tin ở chat hiện tại.`,
        );
        return;
      }
      const list = items.slice(0, maxChats);
      let lastDiag = "";
      for (let i = 0; i < list.length && !crawl.stop && !document.hidden; i++) {
        const item = list[i];
        const hint = {
          conversation: (
            item.querySelector(
              ".conv-item-title__name .truncate, .conv-item-title__name, .conv-item-title, .truncate",
            )?.innerText || ""
          )
            .split("\n")[0]
            .trim(),
          sidebarTime: (
            item.querySelector(
              ".conv-item-title__more .preview-time, .conv-item-title__more, .conv-item__time, .msg-item__time, time",
            )?.innerText || ""
          ).trim(),
        };
        item.click();
        await sleep(1200);
        const res = await scan(hint);
        if (res.diag) lastDiag = res.diag;
        totalPushed += res.pushed;
        visited += 1;
        // Gently scroll up 2 steps to capture recent messages above the fold
        const box = findScrollable();
        if (box && !crawl.stop) {
          for (let s = 0; s < 2 && !crawl.stop; s++) {
            box.scrollTop = Math.max(0, box.scrollTop - 600);
            await sleep(550);
            const more = await scan(hint);
            if (more.diag) lastDiag = more.diag;
            totalPushed += more.pushed;
          }
          box.scrollTop = box.scrollHeight;
        }
        await reportCrawl(
          `Đồng bộ ${visited}/${list.length} · ${res.conversation || hint.conversation || "Hội thoại"} (+${totalPushed} tin)`,
        );
      }
      await reportCrawl(
        crawl.stop
          ? `Đã dừng · quét ${visited} hội thoại (+${totalPushed} tin).`
          : totalPushed
            ? `Hoàn tất · đã quét ${visited} hội thoại gần đây (+${totalPushed} tin).`
            : `Hoàn tất · đã quét ${visited} hội thoại (+0 tin · ${lastDiag || "không đọc được khung chat"}).`,
      );
    } finally {
      crawl.active = false;
      crawl.stop = false;
      await send("crawl_note", { note: crawl.status, active: false });
    }
  }

  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    if (msg?.type === "sync_now") {
      scan().then((r) => reply({ ok: true, ...r }));
      return true;
    }
    if (msg?.type === "sync_history") {
      void crawlHistory(msg.steps || 40);
      reply({ ok: true });
      return false;
    }
    if (msg?.type === "sync_recent") {
      void crawlRecentChats(msg.limit || 12);
      reply({ ok: true });
      return false;
    }
    if (msg?.type === "stop_auto") {
      crawl.stop = true;
      reply({ ok: true });
      return false;
    }
    if (msg?.type === "crawl_status") {
      reply({ active: crawl.active, status: crawl.status });
      return false;
    }
  });

  function schedule() {
    if (!timer && !document.hidden) timer = setTimeout(scan, 800);
  }
  const observer = new MutationObserver(schedule);
  observer.observe(document.body, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: ["data-status", "data-edited", "data-message-id"],
  });
  document.addEventListener("visibilitychange", schedule);
  const interval = setInterval(schedule, 12000);
  schedule();
})();
