"use client";
import { useEffect, useState } from "react";
import {
  MoonStar,
  Search,
  Trash2,
  Pencil,
  ArrowDownRight,
  Clock3,
} from "lucide-react";
import { api, Memory, types, dateLabel } from "@/lib/api";
import { useBrain } from "@/components/Shell";
import Link from "next/link";
export default function Timeline() {
  const { version, toast } = useBrain();
  const [rows, set] = useState<Memory[]>([]),
    [q, query] = useState(""),
    [kind, type] = useState(""),
    [status, filter] = useState(""),
    [date, onDate] = useState(""),
    [summary, reflect] = useState(""),
    [busy, wait] = useState(false),
    [edit, choose] = useState(0),
    [focus, highlight] = useState(""),
    [text, change] = useState(""),
    [all, list] = useState<Memory[]>([]);
  useEffect(() => {
    let alive = true;
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({
          q,
          kind,
          status,
          ...(date ? { start: date, end: date } : {}),
        });
        const items = await api<Memory[]>("memories/timeline?" + params);
        if (alive) {
          set(items);
          list(
            q || kind || status || date
              ? await api<Memory[]>("memories/timeline")
              : items,
          );
        }
      } catch (e) {
        toast((e as Error).message);
      }
    }, 180);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [version, q, kind, status, date, toast]);
  useEffect(() => {
    function jump() {
      const id = location.hash.slice(1);
      highlight(id);
      if (id) document.getElementById(id)?.scrollIntoView({ block: "center" });
    }
    jump();
    window.addEventListener("hashchange", jump);
    return () => window.removeEventListener("hashchange", jump);
  }, [rows]);
  async function save(id: number, remove = false) {
    if (remove && !confirm("Xóa ký ức này?")) return;
    try {
      await api(
        "memories/" + id,
        remove ? undefined : { text },
        remove ? "DELETE" : "PATCH",
      );
      choose(0);
      toast(remove ? "Đã xóa ký ức." : "Đã lưu thay đổi.");
    } catch (e) {
      toast((e as Error).message);
    }
  }
  async function consolidate() {
    wait(true);
    try {
      reflect((await api<{ text: string }>("memories/consolidate", {})).text);
    } catch (e) {
      toast((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="page">
      <div className="row wrap">
        <h2>{rows.length} ký ức</h2>
        <button className="primary" disabled={busy} onClick={consolidate}>
          <MoonStar size={17} />
          {busy ? "Đang tổng hợp…" : "Tổng hợp tuần"}
        </button>
      </div>
      {summary && <div className="panel summary">{summary}</div>}
      <div className="tools">
        <label className="search">
          <Search size={17} />
          <input
            placeholder="Tìm trong ký ức"
            value={q}
            onChange={(e) => query(e.target.value)}
          />
        </label>
        <select
          aria-label="Loại"
          value={kind}
          onChange={(e) => type(e.target.value)}
        >
          <option value="">Mọi loại</option>
          {Object.entries(types).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select
          aria-label="Trạng thái"
          value={status}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">Mọi trạng thái</option>
          <option value="active">Còn hiệu lực</option>
          <option value="superseded">Đã thay thế</option>
        </select>
        <input
          aria-label="Ngày"
          type="date"
          value={date}
          onChange={(e) => onDate(e.target.value)}
        />
      </div>
      <div className="timeline">
        {rows.map((m) => (
          <article
            className="panel moment"
            data-focus={focus === "memory-" + m.id}
            key={m.id}
            id={"memory-" + m.id}
          >
            <div className="row wrap">
              <div className="tags">
                <time>{dateLabel(m.occurred_at)}</time>
                <span>{types[m.memory_type]}</span>
                <span className={m.valid_until ? "old" : "valid"}>
                  {m.valid_until ? "Đã thay thế" : "Còn hiệu lực"}
                </span>
              </div>
              <div className="actions">
                <button
                  className="icon"
                  aria-label="Chỉnh sửa"
                  onClick={() => {
                    choose(m.id);
                    change(m.content);
                  }}
                >
                  <Pencil size={15} />
                </button>
                <button
                  className="icon"
                  aria-label="Xóa"
                  onClick={() => save(m.id, true)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </div>
            {edit === m.id ? (
              <>
                <textarea
                  rows={4}
                  value={text}
                  onChange={(e) => change(e.target.value)}
                />
                <div className="actions">
                  <button className="primary" onClick={() => save(m.id)}>
                    Lưu
                  </button>
                  <button onClick={() => choose(0)}>Hủy</button>
                </div>
              </>
            ) : (
              <p>{m.content}</p>
            )}
            {m.superseded_by_id && (
              <a
                className="replacement"
                href={"#memory-" + m.superseded_by_id}
                onClick={() => {
                  query("");
                  type("");
                  filter("");
                  onDate("");
                }}
              >
                <ArrowDownRight size={17} />
                {all.find((n) => n.id === m.superseded_by_id)?.content ||
                  "Xem quyết định mới"}
              </a>
            )}
            <small>
              {m.demo && m.source !== "demo" ? "Demo · " : ""}
              {m.source} · {m.access_count} lượt nhớ lại
            </small>
          </article>
        ))}
      </div>
      {!rows.length && (
        <div className="empty">
          <Clock3 />
          Chưa có ký ức phù hợp.<Link href="/vault">Mở kho tri thức</Link>
        </div>
      )}
    </section>
  );
}
