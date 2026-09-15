"use client";

import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import { Play, Square, Pause, ShieldCheck, Video } from "lucide-react";

type Camera = {
  id: number;
  camera_name: string;
  camera_code: string;
  stream_url?: string | null;
  location_name?: string | null;
  speed_limit_kmh?: number;
  allowed_direction?: string;
  status?: string;
};

export default function Cameras() {
  const [cams, setCams] = useState<Camera[]>([]);
  const [sel, setSel] = useState<number | null>(null);
  const [live, setLive] = useState<any>({});
  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [privacy, setPrivacy] = useState(true);
  const [conf, setConf] = useState(0.35);
  const [file, setFile] = useState<File | null>(null);
  const [videoUrl, setVideoUrl] = useState("");
  const [rtspUrl, setRtspUrl] = useState("");
  const [msg, setMsg] = useState("");

  const wsRef = useRef<WebSocket | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);

  const load = async () => {
    try {
      const r = await api.get("/api/cameras");
      const data = r.data || [];
      setCams(data);

      if (sel === null && data.length > 0) {
        setSel(data[0].id);
      }
    } catch (e: any) {
      setMsg(
        "Failed to load cameras: " +
          (e.response?.data?.detail || e.message)
      );
    }
  };

  useEffect(() => {
    load();

    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  useEffect(() => {
    if (sel === null) return;

    const loadLive = async () => {
      try {
        const r = await api.get(`/api/cameras/${sel}/live`);
        setLive(r.data || {});
      } catch (e) {
        console.warn("Failed to load live statistics", e);
      }
    };

    loadLive();

    const timer = setInterval(loadLive, 2000);
    return () => clearInterval(timer);
  }, [sel]);

  useEffect(() => {
    return () => {
      if (videoUrl) {
        URL.revokeObjectURL(videoUrl);
      }
    };
  }, [videoUrl]);

  const selectFile = (selectedFile: File | null) => {
    setFile(selectedFile);
    setMsg("");

    if (videoUrl) {
      URL.revokeObjectURL(videoUrl);
      setVideoUrl("");
    }

    if (selectedFile) {
      const url = URL.createObjectURL(selectedFile);
      setVideoUrl(url);
    }
  };

  const connectWebSocket = (cameraId: number) => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    const protocol =
      window.location.protocol === "https:" ? "wss" : "ws";

    const host =
      process.env.NEXT_PUBLIC_API_URL
        ?.replace(/^https?:\/\//, "")
        .replace(/\/$/, "") ||
      `${window.location.hostname}:8000`;

    const wsUrl = `${protocol}://${host}/ws/traffic/${cameraId}`;

    console.log("Connecting traffic WebSocket:", wsUrl);

    const ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      console.log("Traffic WebSocket connected.");
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        console.log("Traffic update:", data);

        setLive(data || {});

        /*
         * The backend currently sends analytics JSON.
         * If it later sends data.frame as base64 JPEG,
         * display it automatically on the canvas.
         */
        if (data.frame) {
          const canvas = document.getElementById(
            "trafficCanvas"
          ) as HTMLCanvasElement | null;

          if (!canvas) return;

          const ctx = canvas.getContext("2d");
          if (!ctx) return;

          const img = new Image();

          img.onload = () => {
            canvas.width = img.width;
            canvas.height = img.height;
            ctx.drawImage(
              img,
              0,
              0,
              canvas.width,
              canvas.height
            );
          };

          img.src = `data:image/jpeg;base64,${data.frame}`;
        }
      } catch (error) {
        console.warn("Invalid WebSocket message:", error);
      }
    };

    ws.onerror = (error) => {
      console.warn("Traffic WebSocket error:", error);
    };

    ws.onclose = () => {
      console.log("Traffic WebSocket disconnected.");
    };

    wsRef.current = ws;
  };

  const start = async (stype: string) => {
    if (sel === null) {
      setMsg("⚠️ Select a camera first.");
      return;
    }

    const selectedCamera = cams.find((c) => c.id === sel);

    if (!selectedCamera) {
      setMsg("Selected camera could not be found.");
      return;
    }

    setMsg("");
    let source = "";

    try {
      if (stype === "UPLOAD") {
        if (!file) {
          setMsg("Select a video file first.");
          return;
        }

        setMsg("Uploading video...");

        const fd = new FormData();
        fd.append("file", file);

        const up = await api.post(
          "/api/cameras/upload",
          fd
        );

        source = up.data?.path;

        if (!source) {
          throw new Error(
            "Upload succeeded but the server did not return a video path."
          );
        }

        console.log("Uploaded video source:", source);
      } else if (stype === "WEBCAM") {
        source = "0";
      } else if (stype === "RTSP") {
        source = rtspUrl.trim() || selectedCamera.stream_url || "";

        if (!source) {
          setMsg(
            "Enter an RTSP URL or configure one for this camera."
          );
          return;
        }
      }

      if (!source) {
        setMsg("No video source is available.");
        return;
      }

      setMsg("Starting AI analysis...");

      console.log("Starting analysis:", {
        camera_id: sel,
        source_type: stype,
        source,
        privacy,
        conf,
      });

      const response = await api.post(
        `/api/cameras/${sel}/start`,
        {
          source_type: stype,
          source,
          privacy,
          conf,
          iou: 0.45,
          preprocess: {},
        }
      );

      console.log(
        "Analysis start response:",
        response.data
      );

      setRunning(true);
      setPaused(false);
      setMsg("✅ Analysis started.");

      connectWebSocket(sel);

      /*
       * For an uploaded video, show the same selected file
       * in the browser while the backend analyzes its copy.
       * This guarantees a visible video during the demo.
       */
      if (stype === "UPLOAD" && videoRef.current && videoUrl) {
        videoRef.current.currentTime = 0;
        await videoRef.current.play().catch(() => {
          console.warn("Browser video playback needs user interaction.");
        });
      }
    } catch (e: any) {
      console.error("Analysis start failed:", e);

      const detail =
        e.response?.data?.detail ||
        e.message ||
        "Failed to start analysis.";

      setRunning(false);
      setPaused(false);
      setMsg(`${stype} failed: ${detail}`);
    }
  };

  const stop = async () => {
    if (sel === null) return;

    try {
      await api.post(`/api/cameras/${sel}/stop`);

      setRunning(false);
      setPaused(false);
      setMsg("Analysis stopped.");

      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }

      if (videoRef.current) {
        videoRef.current.pause();
      }

      setLive({});
      await load();
    } catch (e: any) {
      setMsg(
        e.response?.data?.detail ||
          "Failed to stop analysis."
      );
    }
  };

  const togglePause = async () => {
    if (sel === null || !running) return;

    const nextPaused = !paused;

    try {
      await api.post(
        `/api/cameras/${sel}/pause`,
        { paused: nextPaused }
      );

      setPaused(nextPaused);
      setMsg(
        nextPaused
          ? "Analysis paused."
          : "Analysis resumed."
      );

      if (videoRef.current) {
        if (nextPaused) {
          videoRef.current.pause();
        } else {
          await videoRef.current.play().catch(() => {});
        }
      }
    } catch (e: any) {
      setMsg(
        e.response?.data?.detail ||
          "Failed to change pause state."
      );
    }
  };

  const selected = cams.find((c) => c.id === sel);
  const stats = live || {};

  const congestionColor: Record<string, string> = {
    LOW: "#22c55e",
    MODERATE: "#eab308",
    HIGH: "#f97316",
    CRITICAL: "#ef4444",
  };

  return (
    <Shell>
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">

        {/* LEFT PANEL */}
        <aside className="glass p-4 space-y-3">
          <h2 className="text-sm font-semibold text-cyan-300">
            Cameras
          </h2>

          {cams.length === 0 && (
            <p className="text-xs text-slate-500">
              No cameras available.
            </p>
          )}

          {cams.map((c) => (
            <button
              key={c.id}
              onClick={() => {
                if (running && c.id !== sel) {
                  setMsg(
                    "Stop the current analysis before changing cameras."
                  );
                  return;
                }

                setSel(c.id);
                setLive({});
                setMsg("");
              }}
              className={`w-full text-left p-3 rounded-lg text-sm border transition ${
                sel === c.id
                  ? "border-cyan-500 bg-cyan-500/10"
                  : "border-white/10 hover:border-cyan-500/40"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-medium">
                  {c.camera_name}
                </span>

                <span
                  className={`text-[10px] ${
                    c.status === "ONLINE"
                      ? "text-green-400"
                      : "text-slate-500"
                  }`}
                >
                  {c.status || "OFFLINE"}
                </span>
              </div>

              <span className="text-xs text-slate-500">
                {c.camera_code}
              </span>

              {c.location_name && (
                <div className="text-[10px] text-slate-600 mt-1">
                  {c.location_name}
                </div>
              )}
            </button>
          ))}

          <div className="pt-3 border-t border-white/10 space-y-3 text-xs">

            <label className="flex items-center gap-2">
              <ShieldCheck
                size={14}
                className="text-green-400"
              />

              <input
                type="checkbox"
                checked={privacy}
                onChange={(e) =>
                  setPrivacy(e.target.checked)
                }
              />

              <span>Privacy Mode</span>
            </label>

            <label className="block">
              <div className="flex justify-between mb-1">
                <span>Confidence</span>
                <span className="text-cyan-300">
                  {conf.toFixed(2)}
                </span>
              </div>

              <input
                type="range"
                min={0.1}
                max={0.9}
                step={0.05}
                value={conf}
                onChange={(e) =>
                  setConf(Number(e.target.value))
                }
                className="w-full accent-cyan-500"
              />
            </label>

            <label className="block text-slate-400">
              Upload video

              <input
                type="file"
                accept="video/*"
                onChange={(e) =>
                  selectFile(
                    e.target.files?.[0] || null
                  )
                }
                className="mt-1 text-[10px] w-full"
              />
            </label>

            {file && (
              <p className="text-[10px] text-green-400 break-all">
                Selected: {file.name}
              </p>
            )}

            <label className="block text-slate-400">
              RTSP URL

              <input
                type="text"
                value={rtspUrl}
                onChange={(e) =>
                  setRtspUrl(e.target.value)
                }
                placeholder="rtsp://camera-address/stream"
                className="mt-1 w-full rounded-md bg-black/30 border border-white/10 px-2 py-1.5 text-[10px] text-white outline-none focus:border-cyan-500/50"
              />
            </label>
          </div>
        </aside>

        {/* MAIN AREA */}
        <section className="lg:col-span-3 space-y-4">

          <div className="glass p-3">

            {/* CONTROLS */}
            <div className="flex flex-wrap gap-2 mb-3">

              <button
                onClick={() => start("UPLOAD")}
                disabled={running}
                className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-cyan-500/20 text-cyan-300 text-sm disabled:opacity-50"
              >
                <Play size={14} />
                Analyze Upload
              </button>

              <button
                onClick={() => start("WEBCAM")}
                disabled={running}
                className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-blue-500/20 text-blue-300 text-sm disabled:opacity-50"
              >
                <Video size={14} />
                Webcam
              </button>

              <button
                onClick={() => start("RTSP")}
                disabled={running}
                className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-purple-500/20 text-purple-300 text-sm disabled:opacity-50"
              >
                <Play size={14} />
                RTSP
              </button>

              <button
                onClick={togglePause}
                disabled={!running}
                className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-white/10 text-sm disabled:opacity-50"
              >
                {paused ? (
                  <>
                    <Play size={14} />
                    Resume
                  </>
                ) : (
                  <>
                    <Pause size={14} />
                    Pause
                  </>
                )}
              </button>

              <button
                onClick={stop}
                disabled={!running}
                className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-red-500/20 text-red-300 text-sm disabled:opacity-50"
              >
                <Square size={14} />
                Stop
              </button>

              {running && (
                <span className="flex items-center gap-1 text-xs text-green-400 ml-2">
                  <span className="live-dot" />
                  {paused ? "PAUSED" : "RUNNING"}
                </span>
              )}
            </div>

            {msg && (
              <p
                className={`text-xs mb-2 ${
                  msg.includes("failed") ||
                  msg.includes("Failed") ||
                  msg.includes("error") ||
                  msg.includes("Error")
                    ? "text-red-400"
                    : "text-amber-400"
                }`}
              >
                {msg}
              </p>
            )}

            {/* VIDEO / CCTV DISPLAY */}
            <div className="relative bg-black rounded-xl overflow-hidden aspect-video border border-cyan-500/20">

              {/* Browser video preview for uploaded demo */}
              {videoUrl && (
                <video
                  ref={videoRef}
                  src={videoUrl}
                  muted
                  playsInline
                  controls={false}
                  className="absolute inset-0 w-full h-full object-contain"
                  onEnded={() => {
                    setMsg(
                      "Video playback finished. AI analysis may have completed."
                    );
                  }}
                />
              )}

              {/* Optional future YOLO frame layer */}
              <canvas
                id="trafficCanvas"
                className="absolute inset-0 w-full h-full object-contain pointer-events-none"
              />

              {!videoUrl && !running && (
                <div className="absolute inset-0 flex items-center justify-center text-slate-600 text-sm text-center px-4">
                  No active analysis. Select a camera and start a source.
                </div>
              )}

              {running && !videoUrl && (
                <div className="absolute inset-0 flex items-center justify-center text-slate-600 text-sm text-center px-4">
                  Processing live source — analytics are being received from the AI pipeline.
                </div>
              )}

              {/* HUD */}
              <div className="absolute inset-0 pointer-events-none">

                <div className="absolute top-2 left-3 flex items-center gap-2 text-[11px] font-mono text-cyan-300">
                  {running && (
                    <>
                      <span className="live-dot" />
                      LIVE
                    </>
                  )}

                  <span>
                    {selected?.camera_code || "—"}
                  </span>

                  <span>
                    FPS:{" "}
                    {typeof stats.fps === "number"
                      ? stats.fps.toFixed(1)
                      : "0"}
                  </span>
                </div>

                <div className="absolute top-2 right-3 text-[11px] font-mono text-slate-200">
                  PRIVACY: {privacy ? "ON" : "OFF"}
                </div>

                <div className="absolute bottom-2 left-3 right-3 flex justify-between text-[11px] font-mono text-white">
                  <span>
                    VEHICLES: {stats.vehicles ?? 0}
                  </span>

                  <span
                    style={{
                      color:
                        congestionColor[
                          stats.congestion
                        ] || "#64748b",
                    }}
                  >
                    STATE: {stats.congestion || "—"}
                  </span>

                  <span>
                    EST. SPEED:{" "}
                    {typeof stats.avg_speed === "number"
                      ? stats.avg_speed.toFixed(0)
                      : "0"}{" "}
                    km/h
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* AI MODEL STATUS */}
          <div className="glass p-4">
            <h3 className="text-sm font-semibold text-cyan-300 mb-2">
              AI Model Status
            </h3>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
              {Object.entries(
                stats.model_status || {
                  yolov8: running
                    ? "Loading..."
                    : "Ready",
                  license_plate:
                    "Not Installed (optional)",
                  emergency_model: "Baseline",
                  accident_model: "Demo",
                }
              ).map(([k, v]) => (
                <div
                  key={k}
                  className="border border-white/10 rounded-lg p-2"
                >
                  <div className="text-slate-500 uppercase">
                    {k.replace("_", " ")}
                  </div>

                  <div
                    className={
                      String(v).includes("Not Installed")
                        ? "text-amber-400"
                        : String(v).includes("Demo")
                        ? "text-amber-300"
                        : "text-green-400"
                    }
                  >
                    {String(v)}
                  </div>
                </div>
              ))}
            </div>

            {stats.privacy && (
              <p className="text-xs text-slate-400 mt-2">
                Faces anonymized:{" "}
                {stats.privacy.faces ?? 0}
                {" · "}
                Plates:{" "}
                {stats.privacy.plates ?? 0}
              </p>
            )}

            {stats.error && (
              <p className="text-xs text-red-400 mt-1">
                {stats.error}
              </p>
            )}

            {running && (
              <p className="text-[10px] text-slate-500 mt-2">
                Camera: {selected?.camera_name} ·
                Direction: {selected?.allowed_direction || "—"} ·
                Speed limit: {selected?.speed_limit_kmh || 0} km/h
              </p>
            )}
          </div>
        </section>
      </div>
    </Shell>
  );
}