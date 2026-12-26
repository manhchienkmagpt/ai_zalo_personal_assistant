import {
  BookOpen,
  Copy,
  ExternalLink,
  FolderSync,
  Link2,
  Unplug,
  ChevronDown,
  FileText,
  FolderOpen,
  RefreshCw,
  Upload,
  ShieldCheck,
} from "lucide-react";
import { useState } from "react";
import { dateTime, zalo, Report, Status, Turn } from "@/lib/zalo";
import Link from "next/link";

export function Sources({ turn }: { turn: Turn }) {
  const [open, setOpen] = useState(false);
  if (!turn.sources.length) return null;
  return (
    <div className="za-source-wrap">
      <div className="za-source-bar">
        <button
          type="button"
          className="za-source-toggle"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          <BookOpen size={13} />
          <span>Source ({turn.sources.length})</span>
          <ChevronDown size={13} className={open ? "za-rot" : ""} />
        </button>
      </div>
      {open && turn.sources.length > 0 && (
        <div className="za-source-list">
          {turn.sources.map((s, i) => (
            <details key={i}>
              <summary>
                {s.file ? <FileText /> : <BookOpen />}
                <span>
                  {s.group}
                  {s.sender && !s.sender.startsWith("PERSON_")
                    ? " · " + s.sender
                    : ""}{" "}
                  · {dateTime(s.sent)}
                </span>
                <ChevronDown />
              </summary>
              <div className="za-quote">
                <b>{s.file || s.sender || "Trích tin nhắn Zalo"}</b>
                {s.text}
                <div>
                  <small>
                    {s.watermark
                      ? "Nguồn ghi nhận lúc " + dateTime(s.watermark)
                      : "Chưa rõ thời điểm xuất"}
                  </small>
                </div>
              </div>
            </details>
          ))}
        </div>
      )}
    </div>
  );
}

function WebSync({
  status,
  reload,
}: {
  status: Status;
  reload: () => Promise<void>;
}) {
  const [code, setCode] = useState(""),
    [note, setNote] = useState(""),
    [busy, setBusy] = useState(false),
    [guide, setGuide] = useState(false);
  async function change(revoke: boolean) {
    setBusy(true);
    setNote("");
    setCode("");
    setGuide(false);
    try {
      const result = await zalo<{ code?: string }>(
        "bridge/" + (revoke ? "revoke" : "code"),
        {},
      );
      if (result.code) setCode(result.code);
      await reload();
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setNote("Đã sao chép.");
    } catch {
      setNote("Bấm vào dòng mã hoặc đường dẫn để tự sao chép.");
    }
  }
  return (
    <section className="za-web">
      <h3>
        <Link2 size={18} /> Tự động đồng bộ Zalo Web{" "}
        <small>{status.paired ? "Đã ghép nối" : "Chưa ghép nối"}</small>
      </h3>
      <p>
        Tin nhắn mới trên Zalo Web sẽ tự động lưu vào kho Tấm trên máy này. Bấm
        biểu tượng tiện ích để dùng nút <b>Quét các chat gần đây</b> hoặc{" "}
        <b>Quét lịch sử chat đang mở</b>.
      </p>
      {status.paired ? (
        <>
          <p>Lần nhận dữ liệu Web gần nhất · {dateTime(status.web_seen)}</p>
          <div className="za-actions">
            <a
              className="za-link-btn"
              href="https://chat.zalo.me/"
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink size={15} />
              Mở Zalo Web
            </a>
            <button disabled={busy} onClick={() => change(true)}>
              <Unplug />
              Ngắt kết nối
            </button>
          </div>
        </>
      ) : (
        <>
          <details
            open={guide}
            onToggle={(e) => setGuide((e.currentTarget as HTMLDetailsElement).open)}
          >
            <summary>Cài tiện ích 1 lần trên Chrome hoặc Edge (30 giây)</summary>
            <p>
              1. Mở <b>chrome://extensions</b> (hoặc <b>edge://extensions</b>)
              và bật <b>Chế độ dành cho nhà phát triển</b>.
            </p>
            <div className="za-actions">
              <button
                type="button"
                onClick={() => copy("chrome://extensions")}
              >
                <Copy />
                Sao chép chrome://extensions
              </button>
              <button type="button" onClick={() => copy("edge://extensions")}>
                <Copy />
                edge://extensions
              </button>
            </div>
            <p>
              2. Bấm <b>Tải tiện ích đã giải nén</b> và chọn thư mục tiện ích:
            </p>
            <code>{status.extension_path}</code>
            <button type="button" onClick={() => copy(status.extension_path)}>
              <Copy />
              Sao chép đường dẫn tiện ích
            </button>
            <p>
              3. Mở biểu tượng tiện ích Tấm rồi bấm{" "}
              <b>Kết nối &amp; đồng bộ ngay (1 bấm)</b> (không cần sao chép mã
              khi chạy trên máy này). Sau đó mở{" "}
              <a
                className="za-inline-link"
                href="https://chat.zalo.me/"
                target="_blank"
                rel="noreferrer"
              >
                chat.zalo.me
              </a>{" "}
              — tin nhắn sẽ tự động đồng bộ!
            </p>
          </details>
          {code && (
            <>
              <p>Mã dùng một lần trong 5 phút. Chỉ dán vào tiện ích Tấm.</p>
              <code>{code}</code>
            </>
          )}
          <div className="za-actions">
            {code && (
              <button type="button" onClick={() => copy(code)}>
                <Copy />
                Sao chép mã
              </button>
            )}
            <button disabled={busy} onClick={() => change(false)}>
              <Link2 />
              {code ? "Tạo mã mới" : "Tạo mã ghép nối"}
            </button>
          </div>
        </>
      )}
      {note && <div role="status">{note}</div>}
    </section>
  );
}

function formatInterval(seconds: number) {
  if (!seconds) return "chỉ khi bạn bấm Quét lại";
  if (seconds % 3600 === 0) {
    const h = seconds / 3600;
    return `mỗi ${h} giờ`;
  }
  if (seconds % 60 === 0) return `mỗi ${seconds / 60} phút`;
  return `mỗi ${seconds} giây`;
}

function ReceivedFilesSync({
  status,
  reload,
}: {
  status: Status;
  reload: () => Promise<void>;
}) {
  const [path, setPath] = useState(
      status.files_dir || status.suggested_files_dir || "",
    ),
    [busy, setBusy] = useState(false),
    [note, setNote] = useState("");
  async function save(target: string) {
    setBusy(true);
    setNote("");
    try {
      const res = await zalo<{ files_dir: string; report: Report }>(
        "files-dir",
        { path: target },
      );
      setPath(res.files_dir || status.suggested_files_dir || "");
      setNote(
        res.files_dir
          ? `Đã bật đồng bộ · ${(res.report.added || 0) + (res.report.updated || 0)} tài liệu mới/cập nhật.`
          : "Đã tắt đồng bộ thư mục tài liệu.",
      );
      await reload();
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function setIntervalMode(seconds: number) {
    setBusy(true);
    setNote("");
    try {
      await zalo<{ interval: number }>("sync-interval", { seconds });
      setNote(
        seconds
          ? `Đã chuyển sang tự động quét ${formatInterval(seconds)}.`
          : "Đã chuyển sang chế độ chỉ quét khi bạn bấm Quét lại.",
      );
      await reload();
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="za-web">
      <h3>
        <FolderSync size={18} /> Tự động đồng bộ tài liệu Zalo{" "}
        <small>{status.files_dir ? "Đang bật" : "Chưa bật"}</small>
      </h3>
      <p>
        Đọc PDF, DOCX, XLSX, TXT, ảnh mới tải về từ Zalo PC / Zalo Web (trong 3
        tháng gần nhất) · Chế độ quét:{" "}
        <b>{formatInterval(status.interval)}</b>.
      </p>
      <div className="za-actions">
        <button
          type="button"
          className={status.interval === 3600 ? "za-active-opt" : ""}
          disabled={busy || status.interval === 3600}
          onClick={() => setIntervalMode(3600)}
        >
          Tự động mỗi 1 giờ
        </button>
        <button
          type="button"
          className={status.interval === 0 ? "za-active-opt" : ""}
          disabled={busy || status.interval === 0}
          onClick={() => setIntervalMode(0)}
        >
          Chỉ quét khi tôi yêu cầu
        </button>
      </div>
      {status.files_dir ? (
        <>
          <div className="za-path">{status.files_dir}</div>
          <div className="za-actions">
            <button
              type="button"
              disabled={busy}
              onClick={() => save(status.files_dir || "")}
            >
              <RefreshCw />
              Quét tài liệu ngay
            </button>
            <button type="button" disabled={busy} onClick={() => save("")}>
              <Unplug />
              Tắt đồng bộ thư mục
            </button>
          </div>
        </>
      ) : (
        <>
          {status.suggested_files_dir && (
            <button
              type="button"
              disabled={busy}
              onClick={() => save(status.suggested_files_dir || "")}
            >
              <FolderSync />
              Bật tự động cho Zalo Received Files
            </button>
          )}
          <details>
            <summary>Hoặc chọn thư mục tài liệu khác trên máy</summary>
            <div className="za-folder-row">
              <input
                type="text"
                aria-label="Đường dẫn thư mục tài liệu Zalo"
                placeholder="VD: C:\Users\Ten\Documents\Zalo Received Files"
                value={path}
                onChange={(e) => setPath(e.target.value)}
              />
              <button
                type="button"
                disabled={busy || !path.trim()}
                onClick={() => save(path.trim())}
              >
                Lưu & Quét
              </button>
            </div>
          </details>
        </>
      )}
      {note && <div role="status">{note}</div>}
    </section>
  );
}
export function DataPanel({
  status,
  reload,
}: {
  status?: Status;
  reload: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false),
    [note, setNote] = useState("");
  async function run(file?: File) {
    setBusy(true);
    setNote("");
    try {
      const data = new FormData();
      if (file) data.set("file", file);
      const r = await zalo<Report>(file ? "import" : "sync", file ? data : {});
      const issues = [
        [r.undated, "thiếu ngày gửi"],
        [r.outside, "ngoài thời hạn"],
        [r.missing, "tệp chưa tìm thấy"],
        [r.failed_files, "tệp chưa đọc được"],
        [r.invalid, "tin lỗi"],
        [r.conflict, "xung đột phiên bản"],
        [r.failed_inputs, "bản xuất lỗi"],
        [r.unavailable, "thư mục chưa kết nối"],
      ]
        .filter(([v]) => v)
        .map(([n, s]) => n + " " + s);
      setNote(
        r.busy
          ? "Tấm đang đồng bộ."
          : [
              (r.added || 0) + " tin mới",
              (r.updated || 0) + " cập nhật",
              (r.recalled || 0) + " thu hồi",
              ...issues,
            ].join(" · "),
      );
      await reload();
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="za-data">
      <div className="za-summary">
        <ShieldCheck />
        <div>
          <b>
            {status
              ? status.count + " tin nhắn · " + status.files + " tệp"
              : "Chưa kết nối"}
          </b>
          <p>Kho riêng trên máy · 3 tháng gần nhất</p>
        </div>
      </div>
      {status && (
        <>
          <WebSync
            key={"web-" + String(status.paired)}
            status={status}
            reload={reload}
          />
          <ReceivedFilesSync
            key={"dir-" + (status.files_dir || "")}
            status={status}
            reload={reload}
          />
        </>
      )}
      <dl>
        {[
          ["Tin mới nhất", status?.latest],
          ["Mốc dữ liệu", status?.watermark],
          ["Lần nhập thành công", status?.seen],
        ].map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{dateTime(v)}</dd>
          </div>
        ))}
      </dl>
      {status && (
        <>
          <h3>Thư mục nhận bản xuất</h3>
          <code>{status.inbox}</code>
          <p>
            {status.interval
              ? "Tự kiểm tra " + formatInterval(status.interval) + "."
              : "Chỉ quét khi bạn bấm Quét lại."}{" "}
            Đặt bản hội thoại JSON, JSONL hoặc CSV vào đây. Đặt tệp đi kèm trong
            thư mục <b>attachments</b> cạnh bản xuất.
          </p>
          <p>
            Chỉ đọc được bản xuất có cấu trúc phù hợp. Tấm bỏ qua tệp thiếu ngày
            gửi. Khi dùng bản xuất thủ công, tin mới chỉ có mặt sau lần nhập kế
            tiếp.
          </p>
          <div className="za-actions">
            <button disabled={busy} onClick={() => run()}>
              <RefreshCw />
              Quét lại
            </button>
            <label className="za-upload">
              <Upload />
              Nhập hội thoại
              <input
                type="file"
                disabled={busy}
                accept=".json,.csv,.jsonl"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) void run(file);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
          <div role="status">
            {busy
              ? "Đang kiểm tra…"
              : note ||
                (status.report.failed_inputs || status.report.unavailable
                  ? "Có nguồn chưa đọc được. Kiểm tra lại thư mục và định dạng."
                  : status.report.undated
                    ? status.report.undated + " mục thiếu ngày gửi."
                    : "")}
          </div>
          <details>
            <summary>Định dạng hỗ trợ</summary>
            <p>
              Mỗi tin cần mã hội thoại, mã tin và ngày gửi. Nút nhập chỉ đọc nội
              dung bản xuất, không truy cập các tệp khác trên máy. Giới hạn 64
              MB.
            </p>
            <code>
              {JSON.stringify(
                [
                  {
                    conversation_id: "nhom-1",
                    conversation: "Nhóm đồ án",
                    id: "tin-01",
                    sender_id: "nguoi-01",
                    sender: "Minh",
                    sent_at: new Date(Date.now() - 600000).toISOString(),
                    text: "Nộp bài trước 17h thứ Sáu.",
                  },
                ],
                null,
                2,
              )}
            </code>
          </details>
        </>
      )}
      <Link href="/memory">
        <FolderOpen />
        Mở Giỏ ký ức riêng
      </Link>
    </div>
  );
}
