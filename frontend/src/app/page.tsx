"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowUp,
  BookOpen,
  ChevronRight,
  Database,
  Gamepad2,
  History,
  MessagesSquare,
  Orbit,
  Plus,
  X,
} from "lucide-react";
import {
  dateTime,
  zalo,
  type Thread,
  type Turn,
  type Status,
} from "@/lib/zalo";
import { DataPanel, Sources } from "@/components/ZaloSources";
import { ZaloGraph } from "@/components/ZaloGraph";
import "./zalo.css";

function pages(text: string) {
  const lines: string[] = [];
  for (const paragraph of text.split(/\n+/)) {
    let part = "";
    for (const s of paragraph.split(/(?<=[.!?…])\s+/)) {
      for (const word of s.split(/\s+/)) {
        if (part.length + word.length > 155 && part) {
          lines.push(part);
          part = "";
        }
        part += (part ? " " : "") + word;
      }
      if (part.length > 102) {
        lines.push(part);
        part = "";
      }
    }
    if (part) lines.push(part);
  }
  return lines.length ? lines : [""];
}

type Panel =
  | "Nhật ký trò chuyện"
  | "Lịch sử trò chuyện"
  | "Dữ liệu Zalo"
  | "Đồ thị tri thức Zalo";
function Transcript({ log, waiting }: { log: Turn[]; waiting: boolean }) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [log.length, waiting]);
  return (
    <div className="za-feed">
      {!log.length && !waiting && (
        <div className="za-empty">
          Chưa có lượt hỏi đáp. Cậu muốn tìm gì trong Zalo?
        </div>
      )}
      {log.map((t) => (
        <div key={t.id}>
          {t.question && <div className="za-user">{t.question}</div>}
          <div className="za-reply">
            <div className="za-avatar" />
            <div>
              <b>Tấm</b>
              <small>{dateTime(t.created)}</small>
              <p>{t.answer}</p>
              {t.private && <p className="za-sensitive">{t.private}</p>}
              <Sources turn={t} />
            </div>
          </div>
        </div>
      ))}
      {waiting && (
        <div role="status">Tấm đang tìm trong các nguồn trên máy…</div>
      )}
      <div ref={end} />
    </div>
  );
}

export default function Home() {
  const [mode, setMode] = useState<"game" | "chat">("game"),
    [panel, setPanel] = useState<Panel | null>(null);
  const [tid, setId] = useState(""),
    [threads, setThreads] = useState<Thread[]>([]),
    [log, setLog] = useState<Turn[]>([]);
  const [status, setStatus] = useState<Status>(),
    [text, setText] = useState(""),
    [pending, setPending] = useState(""),
    [error, setError] = useState("");
  const [page, setPage] = useState(0),
    [count, setCount] = useState(0),
    [active, setActive] = useState(false);
  const [latest, setLatest] = useState<number>(),
    [loading, setLoading] = useState(false);
  const current = useRef(""),
    drafts = useRef<Record<string, string>>({}),
    positions = useRef<Record<string, [number, number]>>({});
  const modal = useRef<HTMLDialogElement>(null),
    input = useRef<HTMLTextAreaElement>(null),
    generation = useRef(0);
  const turn = log.at(-1),
    waiting = pending !== "" && pending === (tid || "new");
  const game = mode === "game";
  const intro = status?.count
    ? "A, cuối cùng cũng gặp cậu ở thư viện rồi!\nCậu muốn tìm lại tin nhắn hay tài liệu Zalo nào?"
    : "A, cuối cùng cũng gặp cậu ở thư viện rồi!\nKết nối Zalo để mình giúp cậu tìm tin nhắn và tài liệu nhé.";
  const content = waiting
    ? "Để mình xem lại tin nhắn nhé…"
    : loading
      ? "Đang mở cuộc trò chuyện…"
      : turn?.answer || intro;
  const parts = turn ? pages(content) : [content],
    idx = Math.min(page, parts.length - 1),
    line = parts[idx];
  const chars = Array.from(line.normalize("NFC")),
    typing = count < chars.length && game && !waiting && !loading,
    more = idx + 1 < parts.length;
  const face = waiting
    ? "think"
    : (!turn && typing && count > 12) || (active && /Tấm đây!/i.test(content))
      ? "wave"
      : active && /chúc mừng|tuyệt quá|giỏi quá|vui quá/i.test(content)
        ? "happy"
        : typing && turn
          ? "speak"
          : "idle";
  const title =
    threads.find((t) => t.id === tid)?.title || "Trò chuyện với Tấm";
  const historyPanel = "Lịch sử trò chuyện",
    journalPanel = "Nhật ký trò chuyện";
  async function refresh() {
    const [s, ts] = await Promise.all([
      zalo<Status>("status"),
      zalo<Thread[]>("threads"),
    ]);
    setStatus(s);
    setThreads(ts);
    return { s, ts };
  }
  async function openThread(id: string) {
    const seq = ++generation.current;
    if (current.current !== id)
      positions.current[current.current] = [page, count];
    current.current = id;
    setId(id);
    setLog([]);
    setPanel(null);
    setText(drafts.current[id] || "");
    setLatest(undefined);
    setError("");
    setLoading(!!id);
    setPage(0);
    setCount(0);
    localStorage.setItem("tam.z.current", id);
    if (!id) return;
    try {
      const turns = await zalo<Turn[]>("threads/" + id);
      if (seq !== generation.current) return;
      setLog(turns);
      setPage(positions.current[id]?.[0] || 0);
      setCount(positions.current[id]?.[1] ?? Infinity);
    } catch (e) {
      if (seq === generation.current) setError((e as Error).message);
    } finally {
      if (seq === generation.current) setLoading(false);
    }
  }
  useEffect(() => {
    let alive = true;
    if (localStorage.getItem("tam.z.view") === "chat") setMode("chat");
    refresh()
      .then(({ ts }) => {
        if (!alive || generation.current) return;
        const id = localStorage.getItem("tam.z.current");
        if (id && ts.some((t) => t.id === id)) void openThread(id);
      })
      .catch((e) => {
        if (alive) setError(e.message);
      });
    return () => {
      alive = false;
    };
  }, []);
  useEffect(() => {
    const timer = setInterval(async () => {
      try {
        const s = await zalo<Status>("status");
        setStatus(s);
        if (!pending && !loading && (!status || s.epoch !== status.epoch)) {
          const id = current.current,
            seq = generation.current;
          const updated = await zalo<Thread[]>("threads");
          setThreads(updated);
          if (
            id &&
            !updated.some((t) => t.id === id) &&
            current.current === id &&
            seq === generation.current
          ) {
            await openThread("");
            return;
          }
          if (id) {
            const turns = await zalo<Turn[]>("threads/" + id);
            if (seq === generation.current && current.current === id) {
              setLog(turns);
              setLatest(undefined);
            }
          }
        }
      } catch {
        setStatus(undefined);
      }
    }, 12000);
    return () => clearInterval(timer);
  }, [pending, loading, status?.epoch]);
  useEffect(() => {
    if (panel) {
      modal.current?.showModal();
    } else modal.current?.close();
  }, [panel]);
  useEffect(() => {
    if (!typing || panel) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setCount(Infinity);
      return;
    }
    const t = setInterval(() => setCount((n) => n + 1), 26);
    return () => clearInterval(t);
  }, [typing, line, panel]);
  useEffect(() => {
    if (!active) return;
    const t = setTimeout(() => setActive(false), 1900);
    return () => clearTimeout(t);
  }, [active]);
  function advance() {
    if (typing) setCount(Infinity);
    else if (more) {
      setPage(idx + 1);
      setCount(0);
    } else if (parts.length > 1) {
      setPage(0);
      setCount(0);
    }
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        !game ||
        panel ||
        waiting ||
        e.code !== "Space" ||
        e.ctrlKey ||
        e.altKey ||
        e.metaKey
      )
        return;
      if (
        (e.target as HTMLElement)?.closest(
          "textarea,input,select,summary,a,button:not(.za-line):not(.za-next),[contenteditable]",
        )
      )
        return;
      e.preventDefault();
      if (
        !e.repeat &&
        (typing || more || (e.target as HTMLElement)?.closest(".za-next"))
      )
        advance();
    }
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  });
  function switchMode() {
    const to = game ? "chat" : "game";
    setMode(to);
    localStorage.setItem("tam.z.view", to);
    hideSensitive();
  }
  function hideSensitive() {
    setLog((l) =>
      l.map((t) => ({
        ...t,
        answer: t.maskedAnswer ?? t.answer,
        private: undefined,
      })),
    );
  }
  function open(p: Panel) {
    hideSensitive();
    setPanel(p);
  }
  async function submit(e?: FormEvent) {
    e?.preventDefault();
    const query = text.trim();
    if (!query || pending || loading) return;
    if (game) input.current?.blur();
    hideSensitive();
    setError("");
    setPending(tid || "new");
    setText("");
    delete drafts.current[tid];
    let id = tid;
    const seq = ++generation.current;
    try {
      if (!id) {
        id = (await zalo<{ id: string }>("threads", {})).id;
        if (seq !== generation.current) return;
        current.current = id;
        setId(id);
        setPending(id);
        localStorage.setItem("tam.z.current", id);
      }
      const answer = await zalo<Turn>("threads/" + id, { text: query });
      if (current.current === id) {
        const safeLog = await zalo<Turn[]>("threads/" + id);
        if (current.current === id) {
          setLog(
            safeLog.map((t) =>
              t.id === answer.id &&
              t.sources.length === answer.sources.length &&
              seq === generation.current &&
              !modal.current?.open
                ? { ...answer, maskedAnswer: t.answer }
                : t,
            ),
          );
          setLatest(answer.id);
          setPage(0);
          setCount(0);
          setActive(true);
        }
      }
      delete positions.current[id];
      await refresh();
    } catch (e) {
      if (current.current === id || !id) {
        setError((e as Error).message);
        setText(query);
      }
    } finally {
      setPending("");
    }
  }
  const unready = loading || !!pending;
  const composer = (
    <form className="za-compose" onSubmit={submit}>
      <textarea
        aria-label="Câu hỏi cho Tấm"
        placeholder={pending ? "Tấm đang trả lời…" : "Nhắn tin cho Tấm…"}
        rows={1}
        ref={input}
        value={text}
        maxLength={3000}
        onChange={(e) => {
          setText(e.target.value);
          drafts.current[tid] = e.target.value;
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void submit();
          }
        }}
      />
      <button disabled={unready || !text.trim()} aria-label="Gửi câu hỏi">
        <ArrowUp size={21} />
      </button>
    </form>
  );
  return (
    <div className="za" data-view={mode}>
      <div className="za-top">
        <div className="za-left">
          <button aria-label={historyPanel} onClick={() => open(historyPanel)}>
            <History />
            <span>Lịch sử</span>
          </button>
          <button
            aria-label="Cuộc trò chuyện mới"
            title="Cuộc trò chuyện mới"
            onClick={() => {
              void openThread("");
              input.current?.focus();
            }}
          >
            <Plus />
          </button>
          {(!game || tid) && <strong>{title}</strong>}
        </div>
        <div className="za-right">
          <button
            aria-label="Đồ thị tri thức Zalo"
            onClick={() => open("Đồ thị tri thức Zalo")}
          >
            <Orbit />
            <span>Đồ thị</span>
          </button>
          <button
            aria-label="Dữ liệu Zalo"
            onClick={() => open("Dữ liệu Zalo")}
          >
            <Database />
            <span>Dữ liệu</span>
            <i data-ready={!!status?.count} />
          </button>
          <button aria-label={journalPanel} onClick={() => open(journalPanel)}>
            <BookOpen />
            <span>Nhật ký</span>
          </button>
          <button className="za-switch" onClick={switchMode}>
            {game ? <MessagesSquare /> : <Gamepad2 />}
            {game ? "Chatbot" : "Kiểu game"}
          </button>
        </div>
      </div>
      <div className="za-main">
        {game ? (
          <>
            <div className="za-stage">
              <div
                aria-label="Tấm"
                role="img"
                className="za-student"
                data-face={face}
              />
            </div>
            <div className="za-box">
              <div className="za-corners" aria-hidden="true">
                <i />
                <i />
                <i />
                <i />
              </div>
              <div className="za-badge">
                <span className="za-bracket" aria-hidden="true">
                  [
                </span>
                Tấm <span>· NỮ SINH KMA</span>
                <span className="za-kaomoji" aria-hidden="true">
                  {face === "think"
                    ? "(・_・?)"
                    : face === "speak"
                      ? "(・▽・)"
                      : "(≧▽≦)"}
                </span>
                <span className="za-bracket" aria-hidden="true">
                  ]
                </span>
              </div>
              <button
                type="button"
                aria-label={line}
                className="za-line"
                onClick={() => {
                  if (typing || more) advance();
                }}
              >
                <span key={line} aria-live="polite" className="za-sr">
                  {line}
                </span>
                <span aria-hidden="true">
                  {typing ? chars.slice(0, count).join("") : line}
                  {typing && <i />}
                </span>
              </button>
              {!waiting && turn?.private && latest === turn.id && (
                <p className="za-sensitive">
                  {turn.private} · Chỉ hiện trên máy này
                </p>
              )}
              <div className="za-foot">
                {!waiting && turn ? (
                  <Sources key={turn.id} turn={turn} />
                ) : (
                  !waiting &&
                  !loading && (
                    <button
                      className="za-start"
                      onClick={() => open("Dữ liệu Zalo")}
                    >
                      <Database />
                      {status?.count
                        ? status.count + " tin nhắn · " + status.files + " tệp"
                        : "Kết nối Zalo"}
                      <ChevronRight />
                    </button>
                  )
                )}
                {(typing || parts.length > 1) && (
                  <div className="za-controls">
                    {parts.length > 1 && (
                      <span>
                        {idx + 1} / {parts.length}
                      </span>
                    )}
                    <button type="button" className="za-next" onClick={advance}>
                      {typing ? "Hiện hết" : more ? "Tiếp" : "Đọc lại"}
                      <span className="za-tri" aria-hidden="true" />
                    </button>
                  </div>
                )}
              </div>
              {error && <p role="alert">{error}</p>}
              {composer}
            </div>
          </>
        ) : (
          <div className="za-chat">
            <Transcript log={log} waiting={waiting} />
            {error && <p role="alert">{error}</p>}
            {composer}
          </div>
        )}
      </div>
      <dialog
        ref={modal}
        data-wide={panel === "Đồ thị tri thức Zalo" ? "true" : undefined}
        aria-label={panel || "Tấm"}
        onCancel={() => setPanel(null)}
        onClick={(e) => {
          if (e.target === e.currentTarget) setPanel(null);
        }}
      >
        <div className="za-panel">
          <div className="za-heading">
            <h2>{panel}</h2>
            <button aria-label="Đóng" onClick={() => setPanel(null)}>
              <X />
            </button>
          </div>
          {panel === historyPanel ? (
            <div className="za-list">
              <button onClick={() => openThread("")}>
                <Plus />
                Cuộc trò chuyện mới
              </button>
              {threads.map((t) => (
                <button
                  key={t.id}
                  aria-current={t.id === tid}
                  onClick={() => openThread(t.id)}
                >
                  <span>{t.title}</span>
                  <small>{dateTime(t.updated)}</small>
                </button>
              ))}
            </div>
          ) : panel === journalPanel ? (
            <Transcript
              log={log.map((t) => ({
                ...t,
                answer: t.maskedAnswer ?? t.answer,
                private: undefined,
              }))}
              waiting={waiting}
            />
          ) : panel === "Đồ thị tri thức Zalo" ? (
            <ZaloGraph
              epoch={status?.epoch}
              onOpenData={() => setPanel("Dữ liệu Zalo")}
              onAsk={(q) => {
                setPanel(null);
                setText(q);
                drafts.current[tid] = q;
                setTimeout(() => input.current?.focus(), 60);
              }}
            />
          ) : (
            panel && (
              <DataPanel
                status={status}
                reload={async () => {
                  await refresh();
                  if (tid) {
                    setLog(await zalo<Turn[]>("threads/" + tid));
                    setPage(0);
                    setCount(Infinity);
                  }
                }}
              />
            )
          )}
        </div>
      </dialog>
    </div>
  );
}
