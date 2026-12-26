// Isolated content script. Only inspect the rendered conversation, never page storage or network.
function readZaloView() {
  const visible = (node) =>
    !!node?.getClientRects().length &&
    !node.closest("[hidden],[aria-hidden=true]") &&
    getComputedStyle(node).visibility === "visible";
  const shown = (root, selectors) =>
    Array.from(root.querySelectorAll(selectors)).find(visible);
  const label = (node) => node?.innerText?.trim() || "";
  const hash32 = (str) => {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (h >>> 0).toString(36);
  };
  const root = shown(
    document,
    "#messageViewScroll, #messageViewContainer, #messageView, #messageList, #message-view, .chat-message-list, [data-id='div_Main_TabMsg'], [data-component='message-list'], [role='log']",
  );
  if (!root)
    return {
      note: "Mở một hội thoại trên Zalo Web. Nếu đã mở, thử tải lại trang.",
    };
  const header = shown(
    document,
    "#header-title, .header-title .title, [data-id='txt_Main_ChatTitle'], .chat-info__name, .chat-header__name, #header .header-title, .chat-header .header-title, .header-title, [data-component='conversation-name']",
  );
  const active = shown(
    document,
    ".conv-item.selected, .conv-item.active, .conv-item--selected, .msg-item.selected, .msg-item.active, [data-id='div_Main_ConvItem'].selected, [aria-selected='true'][data-conversation-id], [data-conv-id].active, [aria-selected='true']",
  );
  const roomId = (n) =>
    n?.dataset?.conversationId || n?.dataset?.convId || n?.dataset?.threadId;
  const room = root.closest(
    "[data-conversation-id],[data-conv-id],[data-thread-id]",
  );
  const conversation = (
    label(header) ||
    label(
      shown(
        active || root,
        ".conv-item-title__name, .conv-item-title, .truncate",
      ),
    )
  )
    .split("\n")[0]
    .trim()
    .slice(0, 256);
  const explicitRoomId =
    roomId(room) ||
    roomId(header) ||
    roomId(active) ||
    active?.dataset?.id ||
    active?.id?.match(/^(?:conv-item|conversation|conversation-item)[_-](.+)$/)?.[1];
  const conversation_id =
    explicitRoomId ||
    (conversation ? "room_" + hash32(conversation.toLowerCase()) : "");
  if (!conversation_id || !conversation || conversation_id.length > 256)
    return {
      note: "Chưa nhận diện được tên hoặc mã hội thoại. Tấm chưa nhập tin từ trang này.",
    };

  const daySelector =
    ".chat-date, .chat-date__text, .chat-date-divider, .date-separator, .message-date, [data-date-separator], .chat-message__date";
  const itemSelector =
    "[data-message-id],[data-msg-id],[id^='bb_msg_id_'],[id^='mtc-'],[id^='message-frame_'],[id^='message-frame-'],[id^='chat-item_'],[id^='chat-item-'],.chat-item,.message-frame";
  const two = (n) => String(n).padStart(2, "0");
  const vnToday = (offsetDays = 0) =>
    new Date(Date.now() + (offsetDays * 24 + 7) * 3600000)
      .toISOString()
      .slice(0, 10);

  function parseDay(value) {
    if (!value) return "";
    const full = value.match(/\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b/);
    if (full) return full[3] + "-" + two(full[2]) + "-" + two(full[1]);
    if (/^\d{4}-\d\d-\d\d/.test(value)) return value.slice(0, 10);
    if (/hôm nay|today|vừa xong|phút|giờ/i.test(value)) return vnToday(0);
    if (/hôm qua|yesterday/i.test(value)) return vnToday(-1);
    const short = value.match(/\b(\d{1,2})[/-](\d{1,2})\b/);
    if (short) {
      const dd = Number(short[1]),
        mm = Number(short[2]);
      if (dd >= 1 && dd <= 31 && mm >= 1 && mm <= 12) {
        const nowVn = new Date(Date.now() + 7 * 3600000);
        let year = nowVn.getUTCFullYear();
        const candidate = `${year}-${two(mm)}-${two(dd)}`;
        if (candidate > vnToday(0)) year -= 1;
        return `${year}-${two(mm)}-${two(dd)}`;
      }
    }
    return "";
  }

  function extractTimeInfo(row, frame, currentDay, fallbackDay) {
    const time = shown(
      row,
      "time, [data-sent-at], .card-send-time__sendTime, .card-send-time, .message-time, .chat-item__time, .time, .message-frame__time",
    );
    const exact =
      frame.dataset?.sentAt ||
      row.dataset?.sentAt ||
      time?.dataset?.sentAt ||
      time?.dateTime ||
      frame.dataset?.timestamp ||
      row.dataset?.timestamp ||
      time?.dataset?.timestamp ||
      "";
    if (/^\d{10}$|^\d{13}$/.test(exact))
      return {
        sentAt: new Date(
          Number(exact) * (exact.length === 10 ? 1000 : 1),
        ).toISOString(),
        explicitDay: "",
      };
    if (
      /^\d{4}-\d\d-\d\d[T ]\d\d:\d\d/.test(exact) &&
      Number.isFinite(Date.parse(exact))
    )
      return { sentAt: exact, explicitDay: exact.slice(0, 10) };
    const value = (time?.title || "") + " " + label(time);
    const explicitDay =
      parseDay(value) || parseDay(row.dataset?.date || "") || "";
    const date = explicitDay || currentDay || fallbackDay;
    const hm = value.match(/\b([01]?\d|2[0-3]):([0-5]\d)\b/);
    if (date && hm)
      return {
        sentAt: date + "T" + two(hm[1]) + ":" + hm[2] + ":00+07:00",
        explicitDay: date,
      };
    return { sentAt: "", explicitDay };
  }

  function extractText(row) {
    const body = shown(
      row,
      ".text-is-selectable, .message-content .text, .text-message, .message-text, .chat-message__text, [data-component='message-text'], .message-frame .text, .card--text .text",
    );
    if (
      body &&
      !body.closest(
        ".quote,.quoted-message,.reply-preview,[contenteditable=true]",
      )
    ) {
      const t = label(body);
      if (t) return t;
    }
    const fileTitle = shown(
      row,
      ".file-message__content-title, .card-file-name, .file-name, .file-message__name",
    );
    if (
      fileTitle &&
      !fileTitle.closest(
        ".quote,.quoted-message,.reply-preview,[contenteditable=true]",
      )
    ) {
      const name = label(fileTitle);
      if (name) return "[Tệp] " + name;
    }
    const linkTitle = shown(
      row,
      ".link-preview__title, .card--link .title, .message-link",
    );
    if (
      linkTitle &&
      !linkTitle.closest(
        ".quote,.quoted-message,.reply-preview,[contenteditable=true]",
      )
    ) {
      const title = label(linkTitle);
      if (title) return "[Liên kết] " + title;
    }
    return "";
  }

  // Only infer fallbackDay from active sidebar item if the viewport has NO date dividers at all
  const hasAnyDivider = Array.from(root.querySelectorAll(daySelector)).some(
    visible,
  );
  const sidebarTime = active
    ? label(
        shown(
          active,
          ".conv-item-title__more, .conv-item__time, .msg-item__time, time",
        ),
      )
    : "";
  const fallbackDay = !hasAnyDivider ? parseDay(sidebarTime) : "";

  let day = "";
  const drafts = [];
  const seenNodes = new Set();

  for (const el of root.querySelectorAll(daySelector + "," + itemSelector)) {
    if (
      !visible(el) ||
      el.closest(
        "textarea, [contenteditable=true], .quote, .quoted-message, .reply-preview",
      )
    )
      continue;
    if (el.matches(daySelector)) {
      const parsed = parseDay(label(el));
      if (parsed) day = parsed;
      continue;
    }
    const row = el.closest(".chat-item, [id^='bb_msg_id_'], [id^='mtc-']") || el;
    if (seenNodes.has(row)) continue;
    if (row.closest("[contenteditable=true], .reply-preview, .quote")) continue;
    const frame = row.matches(".chat-item")
      ? shown(
          row,
          "[data-message-id],[data-msg-id],[id^='bb_msg_id_'],[id^='mtc-'],[id^='message-frame']",
        ) || el
      : el;
    seenNodes.add(row);

    const explicitId =
      frame.dataset?.messageId ||
      frame.dataset?.msgId ||
      frame.dataset?.qid ||
      frame.dataset?.cid ||
      row.dataset?.messageId ||
      row.dataset?.msgId ||
      frame.id?.match(
        /^(?:message-frame|chat-item|bb_msg_id|mtc)[_-](.+)$/,
      )?.[1] ||
      row.id?.match(
        /^(?:message-frame|chat-item|bb_msg_id|mtc)[_-](.+)$/,
      )?.[1];

    const recalled =
      frame.dataset?.status === "recalled" ||
      row.dataset?.status === "recalled" ||
      !!shown(
        row,
        ".message-recalled,.message-undo,.msg-recalled,[data-status='recalled']",
      );
    const text = recalled ? "" : extractText(row);
    const { sentAt, explicitDay } = extractTimeInfo(
      row,
      frame,
      day,
      fallbackDay,
    );
    const isMe =
      row.classList.contains("me") ||
      frame.classList.contains("me") ||
      !!row.closest(".me, .message-view__message--me, [data-id*='Me']");
    const rawSender = label(
      shown(
        row,
        ".message-sender, .chat-item__name, .sender-name, .card-name, .message-view__sender, [data-component='sender-name']",
      ),
    ).slice(0, 256);
    const rawSenderId = (
      frame.dataset?.senderId ||
      row.dataset?.senderId ||
      ""
    ).slice(0, 256);
    const edited =
      frame.dataset?.edited === "true" ||
      row.dataset?.edited === "true" ||
      !!shown(row, ".message-edited, .msg-edited, [data-edited=true]");

    drafts.push({
      explicitId,
      recalled,
      text,
      sent_at: sentAt,
      day: explicitDay || day || fallbackDay,
      isMe,
      sender: rawSender,
      sender_id: rawSenderId,
      edited,
    });
  }

  // Pass 2: Inherit sender and burst timestamp within the SAME day & side (me/other)
  let lastIncomingSender = "";
  let lastIncomingSenderId = "";
  let lastDay = "";
  for (let i = 0; i < drafts.length; i++) {
    const d = drafts[i];
    if (d.day !== lastDay) {
      lastIncomingSender = "";
      lastIncomingSenderId = "";
      lastDay = d.day;
    }
    if (d.isMe) {
      if (!d.sender) d.sender = "Tôi";
      if (!d.sender_id) d.sender_id = "self";
    } else if (d.sender) {
      lastIncomingSender = d.sender;
      lastIncomingSenderId = d.sender_id;
    } else if (lastIncomingSender) {
      d.sender = lastIncomingSender;
      if (!d.sender_id) d.sender_id = lastIncomingSenderId;
    }
    // If Zalo omitted time on an earlier bubble of a burst, borrow from next/prev bubble of same day + side
    if (!d.sent_at && d.day) {
      for (let j = i + 1; j < Math.min(drafts.length, i + 6); j++) {
        if (drafts[j].day !== d.day || drafts[j].isMe !== d.isMe) break;
        if (drafts[j].sent_at) {
          d.sent_at = drafts[j].sent_at;
          break;
        }
      }
      if (
        !d.sent_at &&
        i > 0 &&
        drafts[i - 1].day === d.day &&
        drafts[i - 1].isMe === d.isMe &&
        drafts[i - 1].sent_at
      ) {
        d.sent_at = drafts[i - 1].sent_at;
      }
    }
  }

  const rows = [];
  const seen = new Set();
  const nowMs = Date.now();
  for (const d of drafts) {
    if (!d.recalled && (!d.text || !d.sent_at || d.text.length > 16000))
      continue;
    if (d.sent_at && Date.parse(d.sent_at) > nowMs + 60000) continue;
    const id =
      d.explicitId ||
      "dom_" +
        hash32(
          [conversation_id, d.sent_at, d.sender, d.text.slice(0, 120)].join(
            "|",
          ),
        );
    if (!id || id.length > 256 || seen.has(id)) continue;
    seen.add(id);
    rows.push({
      conversation_id,
      conversation,
      id,
      sent_at: d.sent_at,
      text: d.text,
      recalled: d.recalled,
      edited: d.edited,
      sender: d.sender,
      sender_id: d.sender_id,
    });
  }
  return rows.length
    ? { rows, conversation }
    : {
        note: "Chưa có tin đủ mã, ngày giờ và nội dung. Thử cuộn tới mốc ngày hoặc dùng nút Quét lịch sử.",
      };
}
