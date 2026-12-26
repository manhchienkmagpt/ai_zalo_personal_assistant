"use client";
import { useState, useEffect, useRef } from "react";
import { Pause, Play, Maximize, Orbit, X } from "lucide-react";
import Link from "next/link";
import type { Core } from "cytoscape";
import { useBrain } from "@/components/Shell";
import { Memory, api, dateLabel } from "@/lib/api";
type Node = { id: number; name: string; kind: string; memories: number[] };
type Edge = {
  source: number;
  target: number;
  relation: string;
  memory_id: number;
};
type Graph = { nodes: Node[]; edges: Edge[]; evolution: Edge[] };
const colors: Record<string, string> = {
  person: "#71d9ee",
  project: "#bd9aff",
  org: "#90a5ff",
  topic: "#879cf9",
  place: "#86ddb6",
  goal: "#ffd496",
  preference: "#e89acf",
  decision: "#fa98ab",
};
const names: Record<string, string> = {
  person: "Người",
  project: "Dự án",
  topic: "Chủ đề",
  goal: "Mục tiêu",
  decision: "Quyết định",
};
function day(n: number) {
  return new Date(n * 86400000).toISOString().slice(0, 10);
}
export default function GraphView() {
  const { stats, version, toast } = useBrain(),
    ref = useRef<HTMLDivElement>(null),
    core = useRef<Core | null>(null);
  const today = Math.floor((Date.now() + 7 * 3600000) / 86400000);
  const [t, choose] = useState(today),
    [playing, play] = useState(false),
    [selected, pick] = useState<{ name: string; ids: number[] }>(),
    [items, set] = useState<Memory[]>([]),
    [data, load] = useState<Graph>();
  const min = stats?.earliest
    ? Math.min(today, Date.parse(stats.earliest.slice(0, 10)) / 86400000)
    : today;
  useEffect(() => {
    api<Memory[]>("memories/timeline")
      .then(set)
      .catch((e) => toast(e.message));
  }, [version, toast]);
  useEffect(() => {
    let live = true;
    api<Graph>("graph?as_of=" + day(t))
      .then((g) => {
        if (live) {
          load(g);
          pick(undefined);
        }
      })
      .catch((e) => toast(e.message));
    return () => {
      live = false;
    };
  }, [version, t, toast]);
  useEffect(() => {
    if (!data) return;
    let alive = true;
    import("cytoscape").then(({ default: cytoscape }) => {
      if (!alive || !ref.current) return;
      const previous = core.current,
        positions = new Map<string, { x: number; y: number }>();
      previous?.nodes().forEach((n) => {
        positions.set(n.id(), { ...n.position() });
      });
      previous?.destroy();
      const cy = (core.current = cytoscape({
        container: ref.current,
        elements: [
          ...data.nodes.map((n) => ({
            data: {
              id: String(n.id),
              label: n.name.length > 19 ? n.name.slice(0, 17) + "…" : n.name,
              name: n.name,
              color: colors[n.kind],
              ids: n.memories,
              size: 15 + Math.sqrt(n.memories.length) * 6,
            },
            position: positions.get(String(n.id)),
          })),
          ...data.edges.map((e, i) => ({
            data: {
              id: "e" + i,
              source: String(e.source),
              target: String(e.target),
              ids: [e.memory_id],
              label: e.relation,
            },
          })),
        ],
        style: [
          {
            selector: "node",
            style: {
              label: "data(label)",
              color: "#dfe1ff",
              "font-size": 13,
              "text-outline-color": "#0c0d17",
              "text-outline-width": 2,
              "text-margin-y": -7,
              "background-color": "data(color)",
              width: "data(size)",
              height: "data(size)",
              "border-width": 5,
              "border-color": "data(color)",
              "border-opacity": 0.18,
            },
          },
          {
            selector: "edge",
            style: {
              width: 1.4,
              "line-color": "#645e97",
              "target-arrow-color": "#8881ad",
              "target-arrow-shape": "triangle",
              "curve-style": "bezier",
              opacity: 0.61,
            },
          },
          {
            selector: ":selected",
            style: {
              "border-color": "#ffffff",
              "border-opacity": 1,
              "line-color": "#ffffff",
              opacity: 1,
            },
          },
        ],
        layout: {
          name: "cose",
          animate: false,
          randomize: positions.size === 0,
          idealEdgeLength: 110,
          nodeRepulsion: () => 16000,
          padding: 46,
        },
        wheelSensitivity: 0.25,
      }));
      // COSE positions the circles. Resolve label collisions before fitting the viewport.
      const points = cy.nodes().map((n) => ({
        node: n,
        ...n.position(),
        w: Math.max(n.width() + 16, n.data("label").length * 7 + 18),
        h: n.height() + 35,
      }));
      if (points.length < 400) {
        for (let k = 0; k < 40; k++) {
          let overlap = false;
          for (let i = 0; i < points.length; i++)
            for (let j = i + 1; j < points.length; j++) {
              const a = points[i],
                b = points[j],
                dx = a.x - b.x,
                dy = a.y - b.y;
              const x = (a.w + b.w) / 2 - Math.abs(dx),
                y = (a.h + b.h) / 2 - Math.abs(dy);
              if (x <= 0 || y <= 0) continue;
              overlap = true;
              if (x < y) {
                const offset = ((dx >= 0 ? 1 : -1) * (x + 0.5)) / 2;
                a.x += offset;
                b.x -= offset;
              } else {
                const offset = ((dy >= 0 ? 1 : -1) * (y + 0.5)) / 2;
                a.y += offset;
                b.y -= offset;
              }
            }
          if (!overlap) break;
        }
        cy.batch(() =>
          points.forEach(({ node, x, y }) => node.position({ x, y })),
        );
      }
      cy.fit(undefined, 32);
      if (cy.zoom() > 1.5) {
        cy.zoom(1.5);
        cy.center();
      }
      cy.on("tap", "node,edge", (e) =>
        pick({
          name: e.target.data("name") || e.target.data("label"),
          ids: e.target.data("ids"),
        }),
      );
      cy.on("tap", (e) => {
        if (e.target === cy) pick(undefined);
      });
    });
    return () => {
      alive = false;
    };
  }, [data]);
  useEffect(() => () => core.current?.destroy(), []);
  useEffect(() => {
    if (!playing) return;
    const i = setTimeout(() => {
      if (t >= today) play(false);
      else
        choose(Math.min(today, t + Math.max(1, Math.ceil((today - min) / 38))));
    }, 470);
    return () => clearTimeout(i);
  }, [playing, t, min, today]);
  const evidence = new Set(selected?.ids);
  for (const m of items)
    if (m.superseded_by_id && evidence.has(m.superseded_by_id))
      evidence.add(m.id);
  return (
    <div className="graph">
      <div className="legend">
        {Object.entries(names).map(([k, v]) => (
          <span key={k}>
            <i style={{ background: colors[k] }} />
            {v}
          </span>
        ))}
      </div>
      <div className="network" ref={ref} />
      {!data?.nodes.length && (
        <div className="empty">
          <Orbit />
          Chưa có liên kết ở mốc này.<Link href="/vault">Nạp dữ liệu mẫu</Link>
        </div>
      )}
      {selected && (
        <div className="panel inspector">
          <div className="row">
            <h3>{selected.name}</h3>
            <button className="icon" onClick={() => pick(undefined)}>
              <X size={18} />
            </button>
          </div>
          {items
            .filter((m) => evidence.has(m.id))
            .map((m) => (
              <Link
                className="excerpt"
                href={"/timeline#memory-" + m.id}
                key={m.id}
              >
                <small>
                  {dateLabel(m.occurred_at)}{" "}
                  {m.valid_until ? "· Đã thay thế" : ""}
                </small>
                <p>{m.content}</p>
              </Link>
            ))}
        </div>
      )}
      <div className="slider panel">
        <button
          aria-label="Phát lịch sử"
          disabled={today === min}
          className="primary"
          onClick={() => {
            if (!playing && t >= today) choose(min);
            play(!playing);
          }}
        >
          {playing ? <Pause size={17} /> : <Play size={17} />}
        </button>
        <input
          aria-label="Thời gian"
          type="range"
          min={min}
          max={today}
          value={t}
          onChange={(e) => {
            play(false);
            choose(+e.target.value);
          }}
        />
        <time>{dateLabel(day(t))}</time>
        <button
          className="icon"
          aria-label="Vừa màn hình"
          onClick={() => core.current?.fit(undefined, 48)}
        >
          <Maximize size={17} />
        </button>
      </div>
    </div>
  );
}
