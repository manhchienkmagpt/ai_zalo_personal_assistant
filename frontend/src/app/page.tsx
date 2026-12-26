"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowUp,
  BookOpen,
  Check,
  ChevronRight,
  Database,
  Gamepad2,
  History,
  LogOut,
  MessagesSquare,
  Orbit,
  Pencil,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AuthGate";
import {
  dateTime,
  zalo,
  zaloStream,
  type Thread,
  type Turn,
  type Status,
} from "@/lib/zalo";
import { DataPanel, Sources } from "@/components/ZaloSources";
import { ZaloGraph } from "@/components/ZaloGraph";
import { RichText } from "@/components/RichText";
import "./zalo.css";

type Panel =
  | "Nhật ký trò chuyện"
  | "Lịch sử trò chuyện"
  | "Dữ liệu Zalo"
  | "Đồ thị tri thức Zalo";
function Transcript({
  log,
  waiting,
  streamQuestion,
  streamText,
}: {
  log: Turn[];
  waiting: boolean;
  streamQuestion?: string;
  streamText?: string;
}) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [log.length, waiting, streamText]);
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
              <RichText text={t.answer} />
              {t.private && <p className="za-sensitive">{t.private}</p>}
              <Sources turn={t} />
            </div>
          </div>
        </div>
      ))}
      {waiting && (
        <div>
          {streamQuestion && <div className="za-user">{streamQuestion}</div>}
          {streamText ? (
            <div className="za-reply">
              <div className="za-avatar" />
              <div>
                <b>Tấm</b>
                <small>Đang trả lời…</small>
                <RichText text={streamText} streaming />
              </div>
            </div>
          ) : (
            <div role="status">Tấm đang tìm trong các nguồn trên máy…</div>
          )}
        </div>
      )}
      <div ref={end} />
    </div>
  );
}

export default function Home() {
  const auth = useAuth();
  const [mode, setMode] = useState<"game" | "chat">("game"),
    [panel, setPanel] = useState<Panel | null>(null);
  const [tid, setId] = useState(""),
    [threads, setThreads] = useState<Thread[]>([]),
    [log, setLog] = useState<Turn[]>([]);
  const [status, setStatus] = useState<Status>(),
    [text, setText] = useState(""),
    [pending, setPending] = useState(""),
    [error, setError] = useState("");
  const [streamQuestion, setStreamQuestion] = useState(""),
    [streamShown, setStreamShown] = useState("");
  const [editingId, setEditingId] = useState(""),
    [editingTitle, setEditingTitle] = useState(""),
    [confirmDeleteId, setConfirmDeleteId] = useState(""),
    [resetKey, setResetKey] = useState(0);
  const [active, setActive] = useState(false);
  const [latest, setLatest] = useState<number>(),
    [loading, setLoading] = useState(false);
  const current = useRef(""),
    drafts = useRef<Record<string, string>>({}),
    streamTarget = useRef(""),
    streamLen = useRef(0),
    streamFrame = useRef(0),
    streamAbort = useRef<AbortController | null>(null),
    stickyScroll = useRef(true);
  const modal = useRef<HTMLDialogElement>(null),
    input = useRef<HTMLTextAreaElement>(null),
    answerBox = useRef<HTMLDivElement>(null),
    generation = useRef(0);
  const turn = log.at(-1),
    waiting = pending !== "" && pending === (tid || "new"),
    streaming = waiting && streamShown.length > 0;
  const game = mode === "game";
  const intro = status?.count
    ? "Tớ là Tấm. Cậu muốn tìm lại tin nhắn hay tài liệu Zalo nào?"
    : "Kết nối với Zalo để tớ có thể hỗ trợ cậu nhá";
  const content = waiting
    ? streamShown || "Để mình xem lại tin nhắn nhé…"
    : loading
      ? "Đang mở cuộc trò chuyện…"
      : turn?.answer || intro;
  const face = waiting && !streaming
    ? "think"
    : streaming
      ? "speak"
      : active && /Tấm đây!/i.test(content)
        ? "wave"
        : active && /chúc mừng|tuyệt quá|giỏi quá|vui quá/i.test(content)
          ? "happy"
          : active && turn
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
    streamAbort.current?.abort();
    streamAbort.current = null;
    cancelAnimationFrame(streamFrame.current);
    streamFrame.current = 0;
    streamTarget.current = "";
    streamLen.current = 0;
    stickyScroll.current = true;
    current.current = id;
    setPending("");
    setStreamShown("");
    setStreamQuestion("");
    setActive(false);
    setEditingId("");
    setConfirmDeleteId("");
    setId(id);
    setLog([]);
    setPanel(null);
    modal.current?.close();
    setText(drafts.current[id] || "");
    setLatest(undefined);
    setError("");
    setLoading(!!id);
    if (!id) setResetKey((k) => k + 1);
    if (answerBox.current) answerBox.current.scrollTop = 0;
    if (id) localStorage.setItem("tam.z.current", id);
    else localStorage.removeItem("tam.z.current");
    if (!id) return;
    try {
      const turns = await zalo<Turn[]>("threads/" + id);
      if (seq !== generation.current) return;
      setLog(turns);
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
    if (answerBox.current && !streaming) answerBox.current.scrollTop = 0;
  }, [turn?.id, loading]);
  useEffect(() => {
    const el = answerBox.current;
    if (el && streaming && stickyScroll.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [streamShown, streaming]);
  useEffect(() => {
    return () => cancelAnimationFrame(streamFrame.current);
  }, []);
  useEffect(() => {
    if (!active) return;
    const t = setTimeout(() => setActive(false), 1900);
    return () => clearTimeout(t);
  }, [active]);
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
    setEditingId("");
    setConfirmDeleteId("");
    setPanel(p);
    if (p === historyPanel) void refresh();
  }
  async function saveRename(id: string) {
    const next = editingTitle.trim();
    try {
      const res = await zalo<{ id: string; title: string }>(
        "threads/" + id,
        { title: next },
        "PATCH",
      );
      setThreads((list) =>
        list.map((t) =>
          t.id === id ? { ...t, title: res.title || t.title } : t,
        ),
      );
      setEditingId("");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function removeThread(id: string) {
    try {
      await zalo<{ id: string; deleted: boolean }>(
        "threads/" + id,
        undefined,
        "DELETE",
      );
      setConfirmDeleteId("");
      setEditingId("");
      setThreads((list) => list.filter((t) => t.id !== id));
      if (current.current === id) {
        await openThread("");
      }
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function submit(e?: FormEvent) {
    e?.preventDefault();
    const query = text.trim();
    if (!query || pending || loading) return;
    if (game) input.current?.blur();
    hideSensitive();
    setError("");
    setPending(tid || "new");
    setStreamQuestion(query);
    setStreamShown("");
    streamAbort.current?.abort();
    const controller = new AbortController();
    streamAbort.current = controller;
    streamTarget.current = "";
    streamLen.current = 0;
    stickyScroll.current = true;
    cancelAnimationFrame(streamFrame.current);
    streamFrame.current = 0;
    setText("");
    delete drafts.current[tid];
    let id = tid;
    const seq = ++generation.current;
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const pump = () => {
      if (seq !== generation.current) return;
      const target = streamTarget.current;
      if (streamLen.current < target.length) {
        const remaining = target.length - streamLen.current;
        const step = reducedMotion
          ? remaining
          : Math.max(2, Math.min(10, Math.ceil(remaining / 12)));
        streamLen.current = Math.min(target.length, streamLen.current + step);
        setStreamShown(target.slice(0, streamLen.current));
        streamFrame.current = requestAnimationFrame(pump);
      } else {
        streamFrame.current = 0;
      }
    };
    const kickPump = () => {
      if (!streamFrame.current) {
        streamFrame.current = requestAnimationFrame(pump);
      }
    };
    try {
      if (!id) {
        id = (await zalo<{ id: string }>("threads", {})).id;
        if (seq !== generation.current) return;
        current.current = id;
        setId(id);
        setPending(id);
        localStorage.setItem("tam.z.current", id);
      }
      const answer = await zaloStream(
        `threads/${id}/stream`,
        { text: query },
        (chunk) => {
          if (seq !== generation.current) return;
          streamTarget.current += chunk;
          kickPump();
        },
        controller.signal,
      );
      if (seq !== generation.current) return;
      if (answer.answer && streamTarget.current !== answer.answer) {
        streamTarget.current = answer.answer;
        kickPump();
      }
      // Let smooth word-by-word reveal finish gracefully before locking final turn
      if (!reducedMotion && streamLen.current < streamTarget.current.length) {
        await new Promise<void>((resolve) => {
          const finish = () => {
            if (seq !== generation.current) return resolve();
            const target = streamTarget.current;
            if (streamLen.current >= target.length) return resolve();
            const remaining = target.length - streamLen.current;
            const step = Math.max(4, Math.min(18, Math.ceil(remaining / 6)));
            streamLen.current = Math.min(
              target.length,
              streamLen.current + step,
            );
            setStreamShown(target.slice(0, streamLen.current));
            streamFrame.current = requestAnimationFrame(finish);
          };
          cancelAnimationFrame(streamFrame.current);
          streamFrame.current = requestAnimationFrame(finish);
        });
      }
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
          setActive(true);
        }
      }
      await refresh();
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      if (seq === generation.current && (current.current === id || !id)) {
        setError((e as Error).message);
        setText(query);
      }
    } finally {
      if (seq === generation.current) {
        if (streamAbort.current === controller) streamAbort.current = null;
        cancelAnimationFrame(streamFrame.current);
        streamFrame.current = 0;
        setStreamShown("");
        setStreamQuestion("");
        setPending("");
      }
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
            type="button"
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
          {auth.enabled && (
            <button
              aria-label="Đăng xuất"
              title="Đăng xuất"
              onClick={() => void auth.logout()}
            >
              <LogOut />
              <span>Khóa</span>
            </button>
          )}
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
              <div className="za-badge">Tấm</div>
              <div
                className="za-answer"
                ref={answerBox}
                aria-live="polite"
                onScroll={(e) => {
                  const el = e.currentTarget;
                  stickyScroll.current =
                    el.scrollHeight - el.scrollTop - el.clientHeight < 72;
                }}
              >
                <div
                  key={
                    waiting
                      ? "body-stream"
                      : turn
                        ? `body-${turn.id}`
                        : `body-intro-${resetKey}`
                  }
                  className="za-answer-body"
                >
                  <RichText text={content} streaming={streaming} />
                </div>
                {!waiting && turn?.private && latest === turn.id && (
                  <p className="za-sensitive">
                    {turn.private} · Chỉ hiện trên máy này
                  </p>
                )}
                {!waiting && turn ? (
                  <Sources key={`src-${turn.id}`} turn={turn} />
                ) : (
                  !waiting &&
                  !loading && (
                    <div className="za-foot">
                      <button
                        className="za-start"
                        onClick={() => open("Dữ liệu Zalo")}
                      >
                        <Database />
                        {status?.count
                          ? status.count +
                            " tin nhắn · " +
                            status.files +
                            " tệp"
                          : "Kết nối Zalo"}
                        <ChevronRight />
                      </button>
                    </div>
                  )
                )}
              </div>
              {error && <p role="alert">{error}</p>}
              {composer}
            </div>
          </>
        ) : (
          <div className="za-chat">
            <Transcript
              log={log}
              waiting={waiting}
              streamQuestion={streamQuestion}
              streamText={streamShown}
            />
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
              <button
                type="button"
                className="za-new-thread"
                onClick={() => void openThread("")}
              >
                <Plus />
                Cuộc trò chuyện mới
              </button>
              {threads.map((t) =>
                editingId === t.id ? (
                  <form
                    key={t.id}
                    className="za-thread-edit"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void saveRename(t.id);
                    }}
                  >
                    <input
                      type="text"
                      autoFocus
                      maxLength={100}
                      value={editingTitle}
                      placeholder="Nhập tên cuộc trò chuyện…"
                      onChange={(e) => setEditingTitle(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") setEditingId("");
                      }}
                    />
                    <button
                      type="submit"
                      aria-label="Lưu tên"
                      title="Lưu tên"
                      className="za-icon-btn"
                    >
                      <Check size={16} />
                    </button>
                    <button
                      type="button"
                      aria-label="Hủy sửa tên"
                      title="Hủy"
                      className="za-icon-btn"
                      onClick={() => setEditingId("")}
                    >
                      <X size={16} />
                    </button>
                  </form>
                ) : (
                  <div
                    key={t.id}
                    className="za-thread-row"
                    data-current={t.id === tid ? "true" : undefined}
                  >
                    <button
                      type="button"
                      className="za-thread-main"
                      aria-current={t.id === tid}
                      onClick={() => void openThread(t.id)}
                    >
                      <span>{t.title}</span>
                      <small>{dateTime(t.updated)}</small>
                    </button>
                    <div className="za-thread-actions">
                      {confirmDeleteId === t.id ? (
                        <>
                          <button
                            type="button"
                            className="za-thread-confirm"
                            onClick={() => void removeThread(t.id)}
                          >
                            Xóa?
                          </button>
                          <button
                            type="button"
                            className="za-icon-btn"
                            aria-label="Hủy xóa"
                            title="Hủy"
                            onClick={() => setConfirmDeleteId("")}
                          >
                            <X size={15} />
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            className="za-icon-btn"
                            aria-label="Đổi tên cuộc trò chuyện"
                            title="Đổi tên"
                            onClick={() => {
                              setConfirmDeleteId("");
                              setEditingId(t.id);
                              setEditingTitle(t.title);
                            }}
                          >
                            <Pencil size={15} />
                          </button>
                          <button
                            type="button"
                            className="za-icon-btn za-icon-danger"
                            aria-label="Xóa cuộc trò chuyện"
                            title="Xóa"
                            onClick={() => {
                              setEditingId("");
                              setConfirmDeleteId(t.id);
                            }}
                          >
                            <Trash2 size={15} />
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ),
              )}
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
