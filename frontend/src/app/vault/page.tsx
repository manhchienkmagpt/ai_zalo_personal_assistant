"use client";
import { useState, useEffect, useRef } from "react";
import {
  CloudUpload,
  FileText,
  Link2,
  ArrowRight,
  Sparkles,
  LoaderCircle,
  Trash2,
} from "lucide-react";
import { api, dateLabel } from "@/lib/api";
import { useBrain } from "@/components/Shell";
type Doc = {
  id: number;
  title: string;
  source_type: string;
  created_at: string;
  count: number;
  summary: string;
  demo: number;
};
export default function Vault() {
  const { version, stats, toast } = useBrain(),
    picker = useRef<HTMLInputElement>(null);
  const [docs, set] = useState<Doc[]>([]),
    [url, update] = useState(""),
    [busy, wait] = useState(""),
    [hover, drag] = useState(false),
    [tick, reload] = useState(0);
  useEffect(() => {
    api<Doc[]>("documents")
      .then(set)
      .catch((e) => toast(e.message));
  }, [version, tick, toast]);
  async function run(action: string, payload: unknown, label: string) {
    wait(label);
    try {
      const r = await api<{
        count: number;
        duplicate?: boolean;
        redacted?: boolean;
      }>(action, payload);
      toast(
        r.duplicate
          ? "Dữ liệu đã có trong kho."
          : (action.endsWith("reset") ? "Đã gỡ " : "Đã nạp ") +
              r.count +
              " ký ức." +
              (r.redacted ? " Đã che dữ liệu nhạy cảm." : ""),
      );
      if (action.endsWith("url")) update("");
      reload((n) => n + 1);
    } catch (e) {
      toast((e as Error).message);
    } finally {
      wait("");
    }
  }
  async function files(items: FileList | null) {
    if (!items || busy) return;
    const list = Array.from(items);
    for (const [i, f] of list.entries()) {
      const form = new FormData();
      form.append("file", f);
      await run(
        "ingest/file",
        form,
        i + 1 + "/" + list.length + " · " + f.name,
      );
    }
  }
  return (
    <section className="page">
      <div className="row wrap">
        <h2>Nạp tri thức</h2>
        <button
          disabled={!!busy}
          className="secondary"
          onClick={() =>
            stats?.demo
              ? confirm("Gỡ các ký ức và tài liệu mẫu?") &&
                run("demo/reset", {}, "Gỡ dữ liệu mẫu")
              : run("demo/seed", {}, "Nạp ba tháng ký ức")
          }
        >
          {stats?.demo ? (
            <>
              <Trash2 size={16} />
              Gỡ dữ liệu mẫu
            </>
          ) : (
            <>
              <Sparkles size={16} />
              Nạp demo 3 tháng
            </>
          )}
        </button>
      </div>
      <input
        type="file"
        multiple
        hidden
        ref={picker}
        onChange={(e) => {
          files(e.target.files);
          e.target.value = "";
        }}
      />
      <button
        className={"drop " + (hover ? "over" : "")}
        disabled={!!busy}
        onClick={() => picker.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          drag(true);
        }}
        onDragLeave={() => drag(false)}
        onDrop={(e) => {
          e.preventDefault();
          drag(false);
          files(e.dataTransfer.files);
        }}
      >
        {busy ? (
          <LoaderCircle size={34} className="spin" />
        ) : (
          <CloudUpload size={38} />
        )}
        <h3>{busy || "Kéo thả hoặc chọn tệp"}</h3>
        <small>
          PDF, DOCX, MD, TXT, JSON, CSV, XLSX, ảnh và âm thanh · Tối đa 10
          MB/tệp
        </small>
        {busy && <progress />}
      </button>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          run("ingest/url", { text: url }, "Đang đọc bài viết");
        }}
        className="tools"
      >
        <label className="search">
          <Link2 size={18} />
          <input
            type="url"
            placeholder="Dán đường dẫn bài viết…"
            value={url}
            onChange={(e) => update(e.target.value)}
            required
          />
        </label>
        <button disabled={!!busy || !url} className="primary">
          Nạp URL <ArrowRight size={16} />
        </button>
      </form>
      <h3>Tài liệu đã nạp · {docs.length}</h3>
      {!docs.length && (
        <p className="muted">
          Tài liệu và số ký ức trích xuất sẽ xuất hiện ở đây.
        </p>
      )}
      {docs.map((d) => (
        <details key={d.id} className="panel doc">
          <summary>
            <FileText size={20} />
            <div>
              {d.title}
              <small>
                {d.demo ? "Demo · " : ""}
                {dateLabel(d.created_at)} · {d.source_type.toUpperCase()}
              </small>
            </div>
            <span>{d.count} ký ức</span>
          </summary>
          <p>{d.summary}</p>
        </details>
      ))}
    </section>
  );
}
