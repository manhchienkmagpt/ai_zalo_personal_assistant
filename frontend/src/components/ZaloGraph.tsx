"use client";
import { useEffect, useRef, useState } from "react";
import type { Core } from "cytoscape";
import {
  Database,
  Maximize,
  MessageSquare,
  Orbit,
  Pause,
  Play,
  X,
} from "lucide-react";
import { dateTime, zalo } from "@/lib/zalo";

type GraphSource = {
  id: string;
  group: string;
  sent: string;
  file: string;
  text: string;
};
type GraphNode = {
  id: string;
  kind: string;
  label: string;
  count: number;
  sources: GraphSource[];
};
type GraphEdge = {
  source: string;
  target: string;
  relation: string;
  sent: string;
  count: number;
  sources: GraphSource[];
};
type GraphData = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  earliest?: string;
  latest?: string;
  stats: { nodes: number; edges: number; evidence: number };
};

const COLORS: Record<string, string> = {
  person: "#72d6e8",
  group: "#f7c56e",
  file: "#79dda8",
  topic: "#c7a6ff",
  deadline: "#ff9c8a",
};
const KIND_LABELS: Record<string, string> = {
  person: "Người",
  group: "Nhóm",
  file: "Tài liệu",
  topic: "Chủ đề",
  deadline: "Mốc hạn",
};
const REL_LABELS: Record<string, string> = {
  SENT_IN: "nhắn trong",
  SHARED_FILE: "gửi tệp",
  HAS_FILE: "có tệp",
  DISCUSSED: "trao đổi về",
  ABOUT: "liên quan",
  DEADLINE: "hạn / lịch",
};

function dayIso(n: number) {
  return new Date(n * 86400000).toISOString().slice(0, 10);
}
function dayVn(iso: string) {
  const [y, m, d] = iso.split("-");
  return d && m && y ? `${d}/${m}/${y}` : iso;
}

export function ZaloGraph({
  epoch,
  onAsk,
  onOpenData,
}: {
  epoch?: number;
  onAsk: (question: string) => void;
  onOpenData: () => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const core = useRef<Core | null>(null);
  const today = Math.floor((Date.now() + 7 * 3600000) / 86400000);
  const [asOf, setAsOf] = useState(today);
  const [playing, setPlaying] = useState(false);
  const [data, setData] = useState<GraphData>();
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<{
    title: string;
    subtitle: string;
    askText?: string;
    sources: GraphSource[];
  }>();

  const minDay = data?.earliest
    ? Math.min(today, Math.floor(Date.parse(data.earliest.slice(0, 10)) / 86400000))
    : today;

  useEffect(() => {
    let alive = true;
    setError("");
    const query = asOf < today ? "graph?as_of=" + dayIso(asOf) : "graph";
    zalo<GraphData>(query)
      .then((g) => {
        if (!alive) return;
        setData(g);
        setSelected(undefined);
      })
      .catch((e) => {
        if (alive) setError((e as Error).message);
      });
    return () => {
      alive = false;
    };
  }, [asOf, today, epoch]);

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      if (asOf >= today) setPlaying(false);
      else
        setAsOf(
          Math.min(today, asOf + Math.max(1, Math.ceil((today - minDay) / 28))),
        );
    }, 450);
    return () => clearTimeout(timer);
  }, [playing, asOf, today, minDay]);

  useEffect(() => {
    if (!data || !data.nodes.length) {
      core.current?.destroy();
      core.current = null;
      return;
    }
    let alive = true;
    import("cytoscape").then(({ default: cytoscape }) => {
      if (!alive || !host.current) return;
      const prev = core.current;
      const positions = new Map<string, { x: number; y: number }>();
      prev?.nodes().forEach((n) => {
        positions.set(n.id(), { ...n.position() });
      });
      prev?.destroy();

      const cy = (core.current = cytoscape({
        container: host.current,
        elements: [
          ...data.nodes.map((n) => ({
            data: {
              id: n.id,
              label:
                n.label.length > 22 ? n.label.slice(0, 20) + "…" : n.label,
              full: n.label,
              kind: n.kind,
              color: COLORS[n.kind] || "#e8c48d",
              size: 16 + Math.min(26, Math.sqrt(n.count) * 7),
              sources: n.sources,
            },
            position: positions.get(n.id),
          })),
          ...data.edges.map((e, i) => ({
            data: {
              id: "e" + i,
              source: e.source,
              target: e.target,
              relation: e.relation,
              label: REL_LABELS[e.relation] || e.relation,
              sources: e.sources,
              width: Math.min(3.4, 1.2 + Math.log2(e.count + 1) * 0.6),
            },
          })),
        ],
        style: [
          {
            selector: "node",
            style: {
              label: "data(label)",
              color: "#fff5e4",
              "font-size": 12,
              "text-outline-color": "#1a120d",
              "text-outline-width": 2,
              "text-margin-y": -6,
              "background-color": "data(color)",
              width: "data(size)",
              height: "data(size)",
              "border-width": 4,
              "border-color": "data(color)",
              "border-opacity": 0.24,
            },
          },
          {
            selector: "edge",
            style: {
              width: "data(width)",
              "line-color": "#a8835e",
              "target-arrow-color": "#d4ad7d",
              "target-arrow-shape": "triangle",
              "curve-style": "bezier",
              opacity: 0.68,
            },
          },
          {
            selector: ":selected",
            style: {
              "border-color": "#fff8e8",
              "border-opacity": 1,
              "line-color": "#ffdf9e",
              "target-arrow-color": "#ffdf9e",
              opacity: 1,
            },
          },
        ],
        layout: {
          name: "cose",
          animate: false,
          randomize: positions.size === 0,
          idealEdgeLength: 140,
          nodeRepulsion: () => 32000,
          padding: 48,
        },
        wheelSensitivity: 0.28,
      }));
      // Resolve label collisions before fitting the viewport.
      const points = cy.nodes().map((n) => ({
        node: n,
        ...n.position(),
        w: Math.max(n.width() + 26, n.data("label").length * 7.8 + 26),
        h: n.height() + 40,
      }));
      if (points.length < 300) {
        for (let k = 0; k < 45; k++) {
          let overlap = false;
          for (let i = 0; i < points.length; i++)
            for (let j = i + 1; j < points.length; j++) {
              const a = points[i],
                b = points[j],
                dx = a.x - b.x,
                dy = a.y - b.y;
              const ox = (a.w + b.w) / 2 - Math.abs(dx),
                oy = (a.h + b.h) / 2 - Math.abs(dy);
              if (ox <= 0 || oy <= 0) continue;
              overlap = true;
              if (ox < oy) {
                const shift = ((dx >= 0 ? 1 : -1) * (ox + 1)) / 2;
                a.x += shift;
                b.x -= shift;
              } else {
                const shift = ((dy >= 0 ? 1 : -1) * (oy + 1)) / 2;
                a.y += shift;
                b.y -= shift;
              }
            }
          if (!overlap) break;
        }
        cy.batch(() =>
          points.forEach(({ node, x, y }) => node.position({ x, y })),
        );
      }
      cy.fit(undefined, 42);
      if (cy.zoom() > 1.35) {
        cy.zoom(1.35);
        cy.center();
      }
      cy.on("tap", "node", (ev) => {
        const d = ev.target.data();
        const kindName = KIND_LABELS[d.kind] || d.kind;
        const prompt =
          d.kind === "file"
            ? `Tóm tắt nội dung tệp ${d.full}`
            : d.kind === "person"
              ? `${d.full} gần đây đã gửi những tin nhắn và tài liệu gì?`
              : `Có những tin nhắn và tài liệu nào liên quan đến ${d.full}?`;
        setSelected({
          title: d.full,
          subtitle: kindName,
          askText: prompt,
          sources: d.sources || [],
        });
      });
      cy.on("tap", "edge", (ev) => {
        const d = ev.target.data();
        const src = ev.target.source().data("full");
        const dst = ev.target.target().data("full");
        setSelected({
          title: `${src} → ${dst}`,
          subtitle: d.label,
          askText: `Cho mình xem thông tin giữa ${src} và ${dst}?`,
          sources: d.sources || [],
        });
      });
      cy.on("tap", (ev) => {
        if (ev.target === cy) setSelected(undefined);
      });
    });
    return () => {
      alive = false;
    };
  }, [data]);

  useEffect(() => () => core.current?.destroy(), []);

  return (
    <div className="za-kg">
      <div className="za-kg-bar">
        <div className="za-kg-legend">
          {Object.entries(KIND_LABELS).map(([k, label]) => (
            <span key={k}>
              <i style={{ background: COLORS[k] }} />
              {label}
            </span>
          ))}
        </div>
        <small>
          {data
            ? `${data.stats.nodes} nút · ${data.stats.edges} liên kết · giới hạn 3 tháng`
            : "Đang tải đồ thị…"}
        </small>
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="za-kg-stage">
        <div className="za-kg-canvas" ref={host} />
        {data && !data.nodes.length && (
          <div className="za-kg-empty">
            <Orbit size={30} />
            <p>
              Chưa có liên kết nào trong 3 tháng gần nhất. Hãy đồng bộ Zalo Web
              hoặc thư mục tài liệu để xây đồ thị tự động.
            </p>
            <button type="button" onClick={onOpenData}>
              <Database />
              Mở Dữ liệu Zalo
            </button>
          </div>
        )}
        {selected && (
          <aside className="za-kg-inspector">
            <div className="za-kg-ins-head">
              <div>
                <small>{selected.subtitle}</small>
                <h3>{selected.title}</h3>
              </div>
              <button
                type="button"
                aria-label="Đóng chi tiết nút"
                onClick={() => setSelected(undefined)}
              >
                <X size={16} />
              </button>
            </div>
            {selected.askText && (
              <button
                type="button"
                className="za-kg-ask"
                onClick={() => onAsk(selected.askText!)}
              >
                <MessageSquare size={15} />
                Hỏi Tấm về mục này
              </button>
            )}
            <div className="za-kg-sources">
              {selected.sources.map((s) => (
                <div className="za-kg-card" key={s.id + s.sent}>
                  <b>
                    {s.group}
                    {s.file ? " · " + s.file : ""}
                  </b>
                  <small>{dateTime(s.sent)}</small>
                  <p>{s.text}</p>
                </div>
              ))}
            </div>
          </aside>
        )}
      </div>
      <div className="za-kg-slider">
        <button
          type="button"
          aria-label={playing ? "Tạm dừng dòng thời gian" : "Phát dòng thời gian"}
          disabled={today <= minDay}
          onClick={() => {
            if (!playing && asOf >= today) setAsOf(minDay);
            setPlaying(!playing);
          }}
        >
          {playing ? <Pause size={15} /> : <Play size={15} />}
        </button>
        <input
          type="range"
          aria-label="Mốc thời gian đồ thị Zalo"
          min={minDay}
          max={today}
          value={Math.max(minDay, Math.min(today, asOf))}
          onChange={(e) => {
            setPlaying(false);
            setAsOf(Number(e.target.value));
          }}
        />
        <time>{dayVn(dayIso(asOf))}</time>
        <button
          type="button"
          aria-label="Vừa khung đồ thị"
          onClick={() => core.current?.fit(undefined, 28)}
        >
          <Maximize size={15} />
        </button>
      </div>
    </div>
  );
}
