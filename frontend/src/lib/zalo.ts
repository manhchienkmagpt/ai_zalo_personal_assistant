import { BASE } from "./api";
export type Source = {
  group: string;
  file: string;
  sent: string;
  text: string;
  sender: string;
  watermark?: string;
};
export type Turn = {
  id: number;
  question: string;
  answer: string;
  created: string;
  engine?: string;
  private?: string;
  maskedAnswer?: string;
  sources: Source[];
};
export type Thread = { id: string; title: string; updated: string };
export type Report = Record<string, number>;
export type Status = {
  paired: boolean;
  extension_path: string;
  web_seen?: string;
  count: number;
  files: number;
  graph_nodes?: number;
  graph_edges?: number;
  seen?: string;
  latest?: string;
  watermark?: string;
  epoch: number;
  interval: number;
  inbox: string;
  files_dir?: string;
  suggested_files_dir?: string;
  report: Report;
  ai: boolean;
};

export function dateTime(value?: string) {
  return value
    ? new Date(value).toLocaleString("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "Asia/Ho_Chi_Minh",
      })
    : "Chưa có";
}
export async function zalo<T>(
  path: string,
  body?: FormData | object,
): Promise<T> {
  let session = localStorage.getItem("tam.z.session");
  if (!session) {
    session = Array.from(crypto.getRandomValues(new Uint8Array(32)), (v) =>
      v.toString(16).padStart(2, "0"),
    ).join("");
    localStorage.setItem("tam.z.session", session);
  }
  const upload = body instanceof FormData;
  const r = await fetch(BASE + "/api/zalo/" + path, {
    method: body ? "POST" : "GET",
    cache: "no-store",
    credentials: "include",
    headers: {
      "X-Tam-Session": session,
      ...(!upload && body ? { "Content-Type": "application/json" } : {}),
    },
    body: upload ? body : body ? JSON.stringify(body) : undefined,
  }).catch(() => {
    throw Error("Chưa kết nối được máy chủ Tấm.");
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
          : "Không hoàn thành được yêu cầu này.",
    );
  }
  return r.json();
}
