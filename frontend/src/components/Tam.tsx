"use client";
import { useEffect, useRef, useState, type RefObject } from "react";
import type { State } from "@/lib/api";

const frames: Record<State, number> = {
  idle: 0,
  listening: 2,
  thinking: 3,
  recalling: 3,
  speaking: 4,
  happy: 5,
};

export default function Tam({
  state,
  meter,
}: {
  state: State;
  meter: RefObject<AnalyserNode | null>;
}) {
  const sprite = useRef<HTMLSpanElement>(null);
  const bars = useRef<HTMLDivElement>(null);
  const [greeting, greet] = useState(false);
  const pose = state === "idle" && greeting ? "happy" : state;
  const sound = pose === "speaking" || pose === "listening";

  useEffect(() => {
    if (!greeting) return;
    const timer = setTimeout(() => greet(false), 1600);
    return () => clearTimeout(timer);
  }, [greeting]);

  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const bins = new Uint8Array(128);
    let id = 0,
      last = -1;
    const start = performance.now();
    function draw(ms: number) {
      const elapsed = ms - start;
      const analyser = meter.current;
      if (sound && analyser) analyser.getByteFrequencyData(bins);
      let frame = frames[pose];
      if (!motion.matches) {
        if (pose === "idle") {
          const cycle = elapsed % 11300;
          if (cycle < 1650) frame = 2;
          else if (
            (cycle > 3970 && cycle < 4140) ||
            (cycle > 8540 && cycle < 8710)
          )
            frame = 1;
        }
        if (
          pose === "speaking" &&
          (analyser ? bins[4] < 18 : Math.sin(ms * 0.012) < -0.45)
        )
          frame = 0;
      }
      if (last !== frame && sprite.current) {
        sprite.current.dataset.frame = String(frame);
        last = frame;
      }
      if (sound && bars.current) {
        Array.from(bars.current.children).forEach((bar, i) => {
          const amplitude = analyser
            ? bins[Math.abs(8 - i) * 3] / 255
            : 0.34 + 0.29 * Math.sin(ms * 0.008 + i);
          (bar as HTMLElement).style.height = 3 + amplitude * 21 + "px";
        });
      }
      if (!motion.matches && (sound || pose === "idle"))
        id = requestAnimationFrame(draw);
    }
    function refresh() {
      cancelAnimationFrame(id);
      draw(performance.now());
    }
    motion.addEventListener("change", refresh);
    refresh();
    return () => {
      motion.removeEventListener("change", refresh);
      cancelAnimationFrame(id);
    };
  }, [pose, meter, sound]);
  return (
    <div className="companion" data-state={pose}>
      <div className="halo" aria-hidden="true" />
      <div className="orbit" aria-hidden="true" />
      <div className="stardust" aria-hidden="true">
        {Array.from({ length: 48 }, (_, i) => {
          const angle = 2.4 * i,
            r = 30 + ((i * 7) % 19);
          return (
            <i
              key={i}
              style={{
                left: 50 + Math.cos(angle) * r + "%",
                top: 50 + Math.sin(angle) * r + "%",
                animationDelay: -i * 0.37 + "s",
              }}
            />
          );
        })}
      </div>
      <button
        type="button"
        className="tam"
        onClick={() => greet(true)}
        disabled={state !== "idle"}
        aria-label="Chào Tấm"
      >
        <span ref={sprite} className="tam-sprite" data-frame={frames[pose]} />
      </button>
      <svg
        className="pixel-heart"
        viewBox="0 0 11 10"
        shapeRendering="crispEdges"
        aria-hidden="true"
      >
        <path
          fill="#b3476d"
          d="M1 0H5V1H6V0H10V1H11V5H10V6H9V7H8V8H7V9H6V10H5V9H4V8H3V7H2V6H1V5H0V1H1Z"
        />
        <path
          fill="#ff8b9b"
          d="M1 1H5V2H6V1H10V5H9V6H8V7H7V8H6V9H5V8H4V7H3V6H2V5H1Z"
        />
        <path fill="#fff5cf" d="M2 2H4V3H2Z" />
      </svg>
      {sound && (
        <div className="wave" ref={bars} aria-hidden="true">
          {Array.from({ length: 17 }, (_, i) => (
            <i key={i} />
          ))}
        </div>
      )}
    </div>
  );
}
