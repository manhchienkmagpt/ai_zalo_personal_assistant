"use client";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { motion } from "framer-motion";
import {
  Mic,
  ArrowUp,
  Plus,
  Phone,
  PhoneOff,
  PanelRight,
  History,
  House,
  MessagesSquare,
  Lightbulb,
  CalendarDays,
  X,
  Volume2,
  Square,
  AudioLines,
  LoaderCircle,
} from "lucide-react";
import { api, BASE, Reply, State, listen, Memory, dateLabel } from "@/lib/api";
import Tam from "@/components/Tam";
import { useVoice } from "@/components/VoiceController";
import { useBrain } from "@/components/Shell";
import Link from "next/link";
const labels: Record<State, string> = {
  idle: "Tấm ở đây",
  thinking: "Tấm đang nghĩ…",
  recalling: "Để Tấm nhớ lại nhé…",
  speaking: "Tấm đang nói",
  happy: "Tấm nhớ rồi!",
  listening: "Tấm đang nghe đây",
};
const examples = [
  [History, "Ôn lại tuần qua", "Tuần qua mình đã làm những gì?"],
  [Lightbulb, "Nhớ giúp mình", "Nhớ giúp mình "],
  [CalendarDays, "Nhìn lại mục tiêu", "Gần đây mình đã đặt những mục tiêu gì?"],
] as const;
function Evidence({ items }: { items: Memory[] }) {
  return (
    <div className="evidence">
      {items.map((m) => (
        <Link href={"/timeline#memory-" + m.id} key={m.id} title={m.content}>
          <History size={13} /> {dateLabel(m.occurred_at)} · {m.source}
        </Link>
      ))}
    </div>
  );
}
export default function MemoryStudio() {
  const { toast, online } = useBrain();
  const [state, mode] = useState<State>("idle"),
    [text, input] = useState(""),
    [chat, set] = useState<Reply[]>([]),
    [home, welcome] = useState(false),
    [busy, wait] = useState(false),
    [panel, show] = useState(false),
    [memories, recall] = useState<Memory[]>([]),
    [target, mount] = useState<HTMLElement | null>(null),
    [playing, play] = useState(-1);
  const editor = useRef<HTMLTextAreaElement>(null),
    bottom = useRef<HTMLDivElement>(null),
    speaker = useRef<HTMLAudioElement | null>(null),
    file = useRef<HTMLInputElement>(null);
  function add(m: Reply) {
    welcome(false);
    set((prev) => [...prev, m]);
    if (m.redacted) toast("Đã che dữ liệu nhạy cảm.");
  }
  const voice = useVoice(input, add, mode, toast);
  const turn = useRef(""),
    [pending, showPending] = useState(""),
    [partial, stream] = useState("");
  useEffect(() => {
    mount(document.getElementById("actions"));
    let active = true;
    api<Reply[]>("messages")
      .then((ms) => {
        if (active) set((prev) => (prev.length ? prev : ms));
      })
      .catch(() => {});
    return () => {
      active = false;
      speaker.current?.pause();
    };
  }, [online]);
  useEffect(() => {
    let t: ReturnType<typeof setTimeout>;
    const off = listen((d) => {
      if (d.event === "chat_delta" && d.turn === turn.current)
        stream((prev) => prev + (d.text || ""));
      if (d.event === "telegram_message")
        add({ ...d, channel: "telegram" } as Reply);
      if (d.memories) recall(d.memories);
      if (!voice.live && !voice.holding && playing < 0) {
        if (d.state) mode(d.state);
        if (d.event === "memory_created" && d.count) {
          mode("happy");
          clearTimeout(t);
          t = setTimeout(() => mode((s) => (s === "happy" ? "idle" : s)), 2500);
        }
      }
    });
    return () => {
      off();
      clearTimeout(t);
    };
  }, [voice.live, voice.holding, playing]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [chat, busy, partial, home]);
  async function send() {
    const value = text.trim();
    if (!value || busy) return;
    welcome(false);
    showPending(value);
    wait(true);
    input("");
    mode("thinking");
    turn.current = crypto.randomUUID();
    try {
      add(await api<Reply>("chat?turn=" + turn.current, { text: value }));
    } catch (e) {
      toast((e as Error).message);
      input(value);
    } finally {
      turn.current = "";
      showPending("");
      stream("");
      wait(false);
      mode("idle");
      editor.current?.focus();
    }
  }
  async function upload(f?: File) {
    if (!f) return;
    const data = new FormData();
    data.append("file", f);
    wait(true);
    try {
      const r = await api<{ count: number }>("ingest/file", data);
      if (!r.count) toast("Tài liệu đã có trong kho.");
    } catch (e) {
      toast((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function read(i: number, s: string) {
    speaker.current?.pause();
    if (i === playing) {
      play(-1);
      mode("idle");
      return;
    }
    play(i);
    try {
      const r = await fetch(BASE + "/api/voice/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: s }),
      });
      if (!r.ok) throw Error();
      const url = URL.createObjectURL(await r.blob());
      const a = (speaker.current = new Audio(url));
      a.onended = () => {
        URL.revokeObjectURL(url);
        play(-1);
        mode("idle");
      };
      await a.play();
      mode("speaking");
    } catch {
      play(-1);
      toast("Không thể phát giọng đọc.");
    }
  }
  const compact = !!(chat.length || busy) && !voice.live && !home;
  return (
    <div className="studio">
      {target &&
        createPortal(
          <>
            {chat.length > 0 && !voice.live && (
              <button
                className="icon"
                disabled={busy || playing >= 0}
                aria-label={home ? "Mở hội thoại" : "Về sân nhà"}
                title={home ? "Mở hội thoại" : "Về sân nhà"}
                onClick={() => welcome(!home)}
              >
                {home ? <MessagesSquare size={18} /> : <House size={18} />}
              </button>
            )}
            <button
              className={"icon " + (panel ? "active" : "")}
              aria-label="Ký ức liên quan"
              title="Ký ức liên quan"
              onClick={() => show(!panel)}
            >
              <PanelRight size={18} />
            </button>
            <button
              className={voice.live ? "danger call" : "primary call"}
              disabled={busy || voice.holding}
              onClick={() => (voice.live ? voice.stop() : voice.start(true))}
            >
              {voice.live ? <PhoneOff size={17} /> : <Phone size={17} />}
              {voice.live ? "Kết thúc" : "Gọi Tấm"}
            </button>
          </>,
          target,
        )}
      <div
        className={
          "conversation " +
          (compact ? "compact" : voice.live || voice.holding ? "live" : "")
        }
      >
        <div className="hero">
          <Tam state={state} meter={voice.meter} />
          {!compact && (
            <motion.h2
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
            >
              {voice.live ? (
                "Đang gọi Tấm"
              ) : (
                <>
                  Chào bạn, mình là <span>Tấm</span>
                </>
              )}
            </motion.h2>
          )}
          {!compact && !voice.live && state === "idle" ? (
            <p>Hôm nay bạn muốn kể Tấm nghe chuyện gì?</p>
          ) : (
            <p className="state">
              <AudioLines size={16} />
              {labels[state]}
            </p>
          )}
          {voice.live && (
            <>
              <p className="caption">
                {voice.caption || "Bạn có thể nói bất cứ lúc nào."}
              </p>
              <button className="danger" onClick={voice.stop}>
                <PhoneOff size={18} /> Kết thúc cuộc gọi
              </button>
            </>
          )}
        </div>
        {compact && (
          <section className="messages">
            {chat.map((m, i) => (
              <div className="turn" key={i}>
                <div className="bubble">
                  {m.channel === "telegram" ? "Telegram · " : ""}
                  {m.text}
                </div>
                <div className="reply">
                  <div className="mini face" aria-label="Tấm" />
                  <div>
                    {m.answer}
                    <Evidence items={m.citations || []} />
                    <button
                      className="listen"
                      onClick={() => read(i, m.answer)}
                    >
                      {playing === i ? (
                        <Square size={14} />
                      ) : (
                        <Volume2 size={15} />
                      )}{" "}
                      {m.fallback ? "Tra cứu cục bộ" : ""}
                    </button>
                  </div>
                </div>
              </div>
            ))}
            {pending && (
              <div className="turn">
                <div className="bubble">{pending}</div>
              </div>
            )}
            {partial ? (
              <div className="reply">{partial}</div>
            ) : (
              busy && (
                <p className="state">
                  <LoaderCircle className="spin" size={16} /> Đang xử lý…
                </p>
              )
            )}
            <div ref={bottom} />
          </section>
        )}
        {!voice.live && (
          <div className="composer">
            {!compact && (
              <div className="suggest">
                {examples.map(([Icon, label, prompt]) => (
                  <button
                    key={label}
                    onClick={() => {
                      input(prompt);
                      editor.current?.focus();
                    }}
                  >
                    <Icon size={16} />
                    {label}
                  </button>
                ))}
              </div>
            )}
            <div className="inputBox">
              <input
                type="file"
                hidden
                ref={file}
                onChange={(e) => {
                  upload(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              <button
                className="icon"
                disabled={busy}
                title="Nạp tài liệu"
                aria-label="Nạp tài liệu"
                onClick={() => file.current?.click()}
              >
                <Plus size={21} />
              </button>
              <textarea
                ref={editor}
                maxLength={6000}
                rows={1}
                placeholder="Nhắn tin cho Tấm…"
                value={voice.caption || text}
                onChange={(e) => input(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    send();
                  }
                }}
              />
              <button
                className={"icon mic " + (voice.holding ? "active" : "")}
                disabled={busy}
                aria-label="Giữ để nói"
                title="Giữ để nói"
                onPointerDown={(e) => {
                  e.currentTarget.setPointerCapture(e.pointerId);
                  voice.start(false);
                }}
                onPointerUp={voice.release}
                onPointerCancel={voice.stop}
                onKeyDown={(e) => {
                  if (e.key === " " && !e.repeat) voice.start(false);
                }}
                onKeyUp={voice.release}
              >
                <Mic size={20} />
              </button>
              <button
                className="send"
                disabled={!text.trim() || busy}
                onClick={send}
                aria-label="Gửi"
              >
                <ArrowUp size={21} strokeWidth={2.4} />
              </button>
            </div>
            <small>
              Enter để gửi <b>·</b> Shift + Enter để xuống dòng <b>·</b> Giữ mic
              để nói
            </small>
          </div>
        )}
      </div>
      {panel && (
        <section className="drawer">
          <div className="row">
            <h3>Ký ức liên quan</h3>
            <button className="icon" onClick={() => show(false)}>
              <X size={18} />
            </button>
          </div>
          {memories.length ? (
            memories.map((m) => (
              <Link
                className="excerpt"
                key={m.id}
                href={"/timeline#memory-" + m.id}
              >
                <small>
                  {dateLabel(m.occurred_at)} · {m.source}
                </small>
                <p>{m.content}</p>
              </Link>
            ))
          ) : (
            <p>Khi bạn đặt câu hỏi, các ký ức Tấm tìm thấy sẽ hiện ở đây.</p>
          )}
        </section>
      )}
    </div>
  );
}
