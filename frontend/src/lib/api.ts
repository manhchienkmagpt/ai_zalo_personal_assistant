const configuredBase = process.env.NEXT_PUBLIC_API_URL;
export const BASE =
  configuredBase === undefined
    ? "http://127.0.0.1:8000"
    : configuredBase === "same-origin"
      ? ""
      : configuredBase.replace(/\/$/, "");
export const WS = BASE ? BASE.replace(/^http/, "ws") : "";
export function wsUrl(path: string) {
  if (BASE) return BASE.replace(/^http/, "ws") + path;
  if (typeof window !== "undefined") {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}${path}`;
  }
  return "ws://127.0.0.1:8000" + path;
}
export type Memory = {
  id: number;
  content: string;
  memory_type: string;
  source: string;
  occurred_at: string;
  valid_until: string | null;
  superseded_by_id: number | null;
  demo: number;
  access_count: number;
};
export type Reply = {
  text: string;
  answer: string;
  citations: Memory[];
  fallback?: boolean;
  redacted?: boolean;
  channel?: string;
};
export type Stats = {
  memories: number;
  entities: number;
  edges: number;
  earliest: string;
  documents: number;
  demo: number;
  telegram: boolean;
  model: string;
  agy: string;
};
export type State =
  "idle" | "listening" | "thinking" | "recalling" | "speaking" | "happy";
export type Live = Partial<Reply> & {
  event: string;
  count?: number;
  turn?: string;
  state?: State;
  memories?: Memory[];
};
export async function api<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
): Promise<T> {
  const multipart = body instanceof FormData;
  const r = await fetch(BASE + "/api/" + path, {
    method,
    cache: "no-store",
    credentials: "include",
    headers:
      multipart || body === undefined
        ? {}
        : { "Content-Type": "application/json" },
    body: multipart ? body : JSON.stringify(body),
  }).catch(() => {
    throw Error("Chưa kết nối được với máy chủ Tấm.");
  });
  if (r.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new Event("tam-auth-required"));
  }
  if (!r.ok) {
    const detail = (await r.json().catch(() => ({}))).detail;
    throw Error(
      typeof detail === "string"
        ? detail
        : r.status === 413
          ? "Tệp quá lớn."
          : "Không thể thực hiện yêu cầu.",
    );
  }
  return r.json();
}
export const dateLabel = (date: string) =>
  new Date(date).toLocaleDateString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
export const types: Record<string, string> = {
  episodic: "Sự kiện",
  semantic: "Kiến thức",
  decision: "Quyết định",
  preference: "Sở thích",
  goal: "Mục tiêu",
};
export function listen(callback: (event: Live) => void) {
  const fn = (e: Event) => callback((e as CustomEvent).detail);
  window.addEventListener("tam", fn);
  return () => window.removeEventListener("tam", fn);
}
