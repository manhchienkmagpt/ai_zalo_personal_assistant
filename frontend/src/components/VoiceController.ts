"use client";
import { useRef, useState, useEffect } from "react";
import { api, wsUrl, Reply, State } from "@/lib/api";

export function useVoice(
  input: (s: string) => void,
  add: (m: Reply) => void,
  mode: (s: State) => void,
  toast: (s: string) => void,
) {
  const meter = useRef<AnalyserNode | null>(null),
    [live, setLive] = useState(false),
    [holding, setHolding] = useState(false);
  const ctrl = useRef<{ stop: () => void; release: () => void } | null>(null);
  const [caption, setCaption] = useState("");
  useEffect(() => () => ctrl.current?.stop(), []);
  async function start(call: boolean) {
    if (ctrl.current) return;
    let context: AudioContext | undefined,
      stream: MediaStream | undefined,
      ws: WebSocket | undefined;
    let mic: AnalyserNode | null = null,
      recognition: any,
      recorder: MediaRecorder | undefined;
    let closed = false,
      released = false,
      active = false,
      turn = 0,
      final = "",
      partial = "",
      audio: HTMLAudioElement | undefined;
    let timer: ReturnType<typeof setTimeout>,
      frame = 0;
    let queue: { audio?: string; text: string }[] = [],
      playing = false,
      finished = false;
    const interrupt = () => {
      if (active && ws?.readyState === 1)
        ws.send(JSON.stringify({ event: "interrupt", turn }));
      turn++;
      queue = [];
      active = playing = finished = false;
      if (audio) {
        audio.onended = null;
        audio.onerror = null;
        audio.pause();
      }
      window.speechSynthesis?.cancel();
      meter.current = mic;
      mode("listening");
    };
    const stop = () => {
      if (closed) return;
      closed = true;
      clearTimeout(timer);
      cancelAnimationFrame(frame);
      interrupt();
      ws?.close();
      recognition?.abort();
      if (recorder?.state === "recording") recorder.stop();
      stream?.getTracks().forEach((t) => t.stop());
      context?.close();
      meter.current = null;
      mode("idle");
      setLive(false);
      setHolding(false);
      setCaption("");
      ctrl.current = null;
    };
    const fail = (msg: string) => {
      if (!closed) {
        stop();
        toast(msg);
      }
    };
    function play() {
      if (playing || closed) return;
      const item = queue.shift();
      if (!item) {
        if (finished) {
          active = false;
          meter.current = mic;
          mode("listening");
        }
        return;
      }
      const current = turn;
      playing = true;
      mode("speaking");
      const next = () => {
        if (current !== turn || closed) return;
        playing = false;
        play();
      };
      const fallback = () => {
        if (current !== turn || closed) return;
        if (!window.speechSynthesis) return next();
        const u = new SpeechSynthesisUtterance(item.text);
        u.lang = "vi-VN";
        u.onend = next;
        u.onerror = next;
        speechSynthesis.speak(u);
      };
      if (item.audio && context) {
        audio = new Audio("data:audio/mpeg;base64," + item.audio);
        const output = context.createAnalyser();
        output.fftSize = 256;
        context.createMediaElementSource(audio).connect(output);
        output.connect(context.destination);
        meter.current = output;
        audio.onended = next;
        audio.play().catch(fallback);
      } else fallback();
    }
    function submit(text: string) {
      if (closed) return;
      final = partial = "";
      setCaption("");
      if (!text.trim()) {
        if (!call) stop();
        return;
      }
      if (!call) {
        input(text);
        stop();
        return;
      }
      if (ws?.readyState !== 1) return fail("Chưa kết nối cuộc gọi.");
      if (active) interrupt();
      active = true;
      finished = false;
      mode("thinking");
      turn++;
      ws.send(JSON.stringify({ event: "transcript", text, turn }));
      setCaption(text);
    }
    function release() {
      if (call || closed) return;
      released = true;
      if (recognition) {
        recognition.stop();
        clearTimeout(timer);
        timer = setTimeout(() => submit(final + partial), 900);
      } else if (recorder?.state === "recording") recorder.stop();
      else stop();
    }
    ctrl.current = { stop, release };
    setLive(call);
    setHolding(!call);
    try {
      context = new AudioContext();
      await context.resume();
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      if (closed) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      mic = context.createAnalyser();
      mic.fftSize = 256;
      meter.current = mic;
      context.createMediaStreamSource(stream).connect(mic);
      mode("listening");
      if (call) {
        ws = new WebSocket(wsUrl("/ws/voice"));
        ws.onclose = () => fail("Cuộc gọi đã ngắt.");
        ws.onmessage = (e) => {
          const d = JSON.parse(e.data);
          if (d.turn !== turn || closed) return;
          if (d.event === "sentence") setCaption(d.text);
          if (d.event === "audio") {
            queue.push(d);
            play();
          }
          if (d.event === "reply") {
            add(d);
            setCaption("");
          }
          if (d.event === "done") {
            finished = true;
            play();
          }
          if (d.event === "error") fail(d.text);
        };
      }
      const browser = window as any;
      const Recognizer =
        browser.SpeechRecognition || browser.webkitSpeechRecognition;
      if (Recognizer) {
        recognition = new Recognizer();
        recognition.lang = "vi-VN";
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.onspeechstart = () => {
          if (active) interrupt();
          clearTimeout(timer);
        };
        recognition.onresult = (e: any) => {
          if (closed) return;
          if (active) interrupt();
          partial = "";
          for (let i = e.resultIndex; i < e.results.length; i++) {
            const r = e.results[i];
            if (r.isFinal) final += r[0].transcript + " ";
            else partial += r[0].transcript;
          }
          setCaption(final + partial);
          clearTimeout(timer);
          if (call || released)
            timer = setTimeout(
              () => submit((final + partial).trim()),
              call ? 1200 : 180,
            );
        };
        recognition.onend = () => {
          if (closed) return;
          if (released) submit((final + partial).trim());
          else
            try {
              recognition.start();
            } catch {
              fail("Không thể tiếp tục nghe.");
            }
        };
        recognition.onerror = (e: any) => {
          if (!closed && e.error !== "no-speech" && e.error !== "aborted")
            fail("Nhận dạng giọng nói gặp lỗi · " + e.error);
        };
        recognition.start();
      } else {
        const data = new Uint8Array(128);
        let last = 0;
        const begin = () => {
          recorder = new MediaRecorder(stream!);
          recorder.ondataavailable = async (e) => {
            if (closed || !e.data.size) return;
            const form = new FormData();
            form.append("file", e.data, "mic.webm");
            try {
              const r = await api<{ text: string }>("voice/stt", form);
              submit(r.text);
            } catch {
              fail("Không phiên âm được. Kiểm tra Whisper.");
            }
          };
          recorder.start();
        };
        if (!call) begin();
        else {
          function vad() {
            if (closed) return;
            mic!.getByteTimeDomainData(data);
            const loud = data.some((n) => Math.abs(n - 128) > 22);
            if (loud) {
              if (active) interrupt();
              last = performance.now();
              if (recorder?.state !== "recording") begin();
            }
            if (
              recorder?.state === "recording" &&
              performance.now() - last > 1200
            )
              recorder.stop();
            frame = requestAnimationFrame(vad);
          }
          vad();
        }
      }
    } catch {
      fail("Hãy cấp quyền micro và mở Tấm qua HTTPS hoặc localhost.");
    }
  }
  return {
    live,
    holding,
    caption,
    meter,
    start,
    stop: () => ctrl.current?.stop(),
    release: () => ctrl.current?.release(),
  };
}
