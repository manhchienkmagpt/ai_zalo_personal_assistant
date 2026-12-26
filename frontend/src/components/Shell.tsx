"use client";
import { createContext, useContext, useState, useEffect } from "react";
import {
  Orbit,
  History,
  FolderOpen,
  PanelLeft,
  Send,
  Database,
  Settings2,
  X,
  Menu,
  ArrowUpRight,
  MessageCircle,
  LogOut,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api, wsUrl, Live, Stats } from "@/lib/api";
import AuthGate, { useAuth } from "@/components/AuthGate";
const nav = [
  ["/", "Tấm · Zalo", MessageCircle],
  ["/memory", "Giỏ ký ức", History],
  ["/graph", "Đồ thị ký ức", Orbit],
  ["/timeline", "Dòng thời gian", History],
  ["/vault", "Kho tri thức", FolderOpen],
] as const;
const Context = createContext<{
  stats?: Stats;
  version: number;
  toast: (s: string) => void;
  online: boolean;
}>({ version: 0, toast: () => {}, online: false });
export const useBrain = () => useContext(Context);
export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  return (
    <AuthGate>
      {path === "/" ? <>{children}</> : <MemoryShell>{children}</MemoryShell>}
    </AuthGate>
  );
}
function MemoryShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const auth = useAuth();
  const [stats, setStats] = useState<Stats>(),
    [online, setOnline] = useState(false),
    [version, refresh] = useState(0),
    [collapsed, collapse] = useState(false),
    [mobile, open] = useState(false),
    [settings, show] = useState(false),
    [notice, toast] = useState("");
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => toast(""), 4400);
      return () => clearTimeout(t);
    }
  }, [notice]);
  useEffect(() => {
    let active = true;
    api<Stats>("status")
      .then((s) => {
        if (active) setStats(s);
      })
      .catch(() => setOnline(false));
    return () => {
      active = false;
    };
  }, [version]);
  useEffect(() => {
    let ws: WebSocket,
      retry: ReturnType<typeof setTimeout>,
      alive = true;
    function connect() {
      ws = new WebSocket(wsUrl("/ws/events"));
      ws.onopen = () => {
        setOnline(true);
        refresh((n) => n + 1);
      };
      ws.onclose = () => {
        if (alive) {
          setOnline(false);
          retry = setTimeout(connect, 2800);
        }
      };
      ws.onmessage = (e) => {
        const d: Live = JSON.parse(e.data);
        if (
          ["memory_created", "changed", "telegram_message"].includes(d.event) ||
          d.state === "idle"
        )
          refresh((n) => n + 1);
        if (d.event === "memory_created" && d.count)
          toast("Tấm vừa ghi nhớ " + d.count + " điều mới.");
        if (d.event === "error" || d.event === "reminder_fired")
          toast(d.text || "");
        window.dispatchEvent(new CustomEvent("tam", { detail: d }));
      };
    }
    connect();
    return () => {
      alive = false;
      clearTimeout(retry);
      ws.close();
    };
  }, []);
  return (
    <Context.Provider value={{ stats, version, toast, online }}>
      <div
        className={
          "shell " + (collapsed ? "small " : "") + (mobile ? "mobile" : "")
        }
      >
        {mobile && (
          <button
            aria-label="Đóng menu"
            className="shade"
            onClick={() => open(false)}
          />
        )}
        <aside>
          <div className="brand">
            <Link href="/" onClick={() => open(false)}>
              <svg
                viewBox="0 0 40 40"
                width="38"
                height="38"
                aria-hidden="true"
              >
                <defs>
                  <linearGradient id="logo" x2="1" y2="1">
                    <stop stopColor="#91e6fe" />
                    <stop offset=".55" stopColor="#b59bff" />
                    <stop offset="1" stopColor="#f6b8fe" />
                  </linearGradient>
                </defs>
                <path
                  fill="url(#logo)"
                  d="M18 2 Q20 17 35 20 Q20 22 18 38 Q16 22 1 20 Q16 17 18 2M32 0Q33 6 39 7Q33 8 32 14Q31 8 25 7Q31 6 32 0"
                />
              </svg>
              <b>Tấm</b>
            </Link>
            <button
              className="icon fold"
              aria-label="Thu gọn"
              onClick={() => collapse(!collapsed)}
            >
              <PanelLeft size={18} />
            </button>
            <button className="icon unfold" onClick={() => open(false)}>
              <X />
            </button>
          </div>
          <nav>
            {nav.map(([href, label, Icon]) => (
              <Link
                key={href}
                title={label}
                className={path === href ? "current" : ""}
                href={href}
                onClick={() => open(false)}
              >
                <Icon size={19} />
                <span>{label}</span>
              </Link>
            ))}
          </nav>
          <div className="sideBottom">
            <Link
              href="/timeline"
              className="capacity"
              onClick={() => open(false)}
            >
              <div>
                <Database size={16} />
                Bộ nhớ <ArrowUpRight size={15} />
              </div>
              <strong>{stats?.memories ?? "–"}</strong> ký ức{" "}
              <p>
                {stats?.entities ?? "–"} thực thể · {stats?.edges ?? "–"} liên
                kết
              </p>
              <svg
                className="threads"
                width="100%"
                height="42"
                preserveAspectRatio="none"
                viewBox="0 0 180 42"
                aria-hidden="true"
              >
                {Array.from({ length: 14 }, (_, i) => (
                  <path
                    key={i}
                    d={
                      "M-4 " +
                      (18 + i * 2) +
                      " Q42 " +
                      (-7 + i * 4) +
                      " 90 " +
                      (20 + i) +
                      " T184 " +
                      (6 + i * 2)
                    }
                    stroke="currentColor"
                    fill="none"
                    opacity={0.66 - i * 0.035}
                    strokeWidth=".65"
                  />
                ))}
              </svg>
            </Link>
            <button
              onClick={() => show(true)}
              title="Kết nối"
              className="connection"
            >
              <span className={"dot " + (online ? "green" : "")} />
              <span>{online ? "Đã kết nối" : "Đang kết nối"}</span>
              <Settings2 size={18} />
            </button>
          </div>
        </aside>
        <main>
          <header>
            <button
              className="icon unfold"
              onClick={() => open(true)}
              aria-label="Menu"
            >
              <Menu />
            </button>
            <h1>{nav.find((n) => n[0] === path)?.[1]}</h1>
            <div className="spacer" />
            <button
              className="sync"
              title="Thông tin kết nối"
              onClick={() => show(true)}
            >
              <Send size={15} />
              <span>Telegram</span>
              <i className={"dot " + (stats?.telegram ? "green" : "")} />
            </button>
            <div id="actions" />
          </header>
          {children}
        </main>
      </div>
      {notice && (
        <button className="notice" onClick={() => toast("")}>
          {notice}
          <X size={16} />
        </button>
      )}
      {settings && (
        <div className="overlay" onClick={() => show(false)}>
          <div
            className="panel dialog"
            role="dialog"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="row">
              <h2>Kết nối của Tấm</h2>
              <button className="icon" onClick={() => show(false)}>
                <X />
              </button>
            </div>
            <p>Máy chủ · {online ? "Đang hoạt động" : "Chưa kết nối"}</p>
            <p>
              Gemini Hydrogen ·{" "}
              {(
                {
                  connected: "Đã kết nối",
                  error: "Đang dùng tìm kiếm cục bộ",
                  offline: "Đã tắt",
                  ready: "Chờ truy vấn",
                } as Record<string, string>
              )[stats?.agy || ""] || "Chưa xác định"}
            </p>
            <p>
              Telegram · {stats?.telegram ? "Đang đồng bộ" : "Chưa cấu hình"}
            </p>
            <small>
              Thiết lập model, giọng đọc và Telegram trong tệp .env rồi khởi
              động lại backend. Nội dung liên quan có thể được gửi đến Gemini
              khi bật agy.
            </small>
            {auth.enabled && (
              <button
                className="auth-logout"
                onClick={() => {
                  show(false);
                  void auth.logout();
                }}
              >
                <LogOut size={15} />
                Đăng xuất
              </button>
            )}
          </div>
        </div>
      )}
    </Context.Provider>
  );
}
