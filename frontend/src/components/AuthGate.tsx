"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type FormEvent,
} from "react";
import { Lock } from "lucide-react";
import { BASE } from "@/lib/api";

type AuthContextValue = {
  enabled: boolean;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue>({
  enabled: false,
  logout: async () => {},
});

export const useAuth = () => useContext(AuthContext);

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<"checking" | "open" | "locked">(
    "checking",
  );
  const [enabled, setEnabled] = useState(false);
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const checkStatus = useCallback(async () => {
    try {
      const res = await fetch(BASE + "/api/auth/status", {
        cache: "no-store",
        credentials: "include",
      });
      if (!res.ok) {
        setState("open");
        return;
      }
      const data = (await res.json()) as {
        enabled?: boolean;
        authenticated?: boolean;
      };
      const isEnabled = Boolean(data.enabled);
      setEnabled(isEnabled);
      setState(!isEnabled || data.authenticated ? "open" : "locked");
    } catch {
      // Allow the app UI to render its own offline/connection status if backend is down.
      setState("open");
    }
  }, []);

  useEffect(() => {
    void checkStatus();
    const onRequired = () => {
      setEnabled(true);
      setState("locked");
      setError("Phiên đăng nhập đã hết hạn. Vui lòng nhập lại mật khẩu.");
    };
    window.addEventListener("tam-auth-required", onRequired);
    return () => window.removeEventListener("tam-auth-required", onRequired);
  }, [checkStatus]);

  const logout = useCallback(async () => {
    try {
      await fetch(BASE + "/api/auth/logout", {
        method: "POST",
        credentials: "include",
      });
    } finally {
      setPassword("");
      setError("");
      setState("locked");
    }
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!password.trim() || submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const res = await fetch(BASE + "/api/auth/login", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => ({}))) as {
          detail?: string;
        };
        setError(body.detail || "Mật khẩu không đúng.");
        return;
      }
      setPassword("");
      setState("open");
    } catch {
      setError("Chưa kết nối được với máy chủ Tấm.");
    } finally {
      setSubmitting(false);
    }
  }

  if (state === "checking") {
    return (
      <div className="auth-gate" aria-busy="true">
        <div className="auth-card auth-loading">
          <img src="/tam-student.png" alt="Tấm" className="auth-avatar" />
          <p>Đang kiểm tra kết nối…</p>
        </div>
      </div>
    );
  }

  if (state === "locked") {
    return (
      <div className="auth-gate">
        <div className="auth-card" role="dialog" aria-labelledby="auth-title">
          <img src="/tam-student.png" alt="Tấm" className="auth-avatar" />
          <h1 id="auth-title">Tấm · Không gian riêng tư</h1>
          <p className="auth-sub">
            Nhập mật khẩu cá nhân để mở kho ký ức và trợ lý Zalo của bạn.
          </p>
          <form className="auth-form" onSubmit={onSubmit}>
            <label className="auth-field">
              <Lock size={16} />
              <input
                type="password"
                autoFocus
                autoComplete="current-password"
                placeholder="Mật khẩu truy cập"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={submitting}
              />
            </label>
            {error && (
              <div className="auth-error" role="alert">
                {error}
              </div>
            )}
            <button
              type="submit"
              className="auth-submit"
              disabled={submitting || !password.trim()}
            >
              {submitting ? "Đang xác thực…" : "Mở khóa Tấm"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <AuthContext.Provider value={{ enabled, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
