export const BASE = "http://127.0.0.1:8000";
export const WS = BASE.replace("http", "ws");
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
    headers:
      multipart || body === undefined
        ? {}
        : { "Content-Type": "application/json" },
    body: multipart ? body : JSON.stringify(body),
  }).catch(() => {
    throw Error("Chưa kết nối được với máy chủ Tấm.");
  });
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
