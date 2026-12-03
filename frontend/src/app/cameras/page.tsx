"use client";

import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import {
  Play,
  Square,
  Pause,
  ShieldCheck,
  Video,
  AlertTriangle,
  Car,
  Gauge,
  Navigation,
  Ban,
} from "lucide-react";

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

type TrafficStats = {
  status?: string;
  fps?: number;

  vehicles?: number;
  vehicle_count?: number;
  person_count?: number;

  avg_speed?: number;
  max_speed?: number;

  congestion?: string;
  density?: number;
  flow_rate?: number;

  wrong_way?: number;
  overspeed?: number;
  illegal_parking?: number;

  no_helmet?: number;
  no_seatbelt?: number;

  emergency_vehicle?: number;
  accident?: number;

  class_counts?: Record<string, number>;

  directions?: Record<string, number>;

  tracked_objects?: any[];

  signal_recommendation?: string;

  model_status?: Record<string, string>;

  privacy?: {
    mode?: boolean;
    faces?: number;
    plates?: number;
    status?: string;
  };

  error?: string;

  frame?: string;
};

export default function Cameras() {
  const [cams, setCams] = useState<Camera[]>([]);
  const [sel, setSel] = useState<number | null>(null);

  const [live, setLive] = useState<TrafficStats>({});

  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);

  const [privacy, setPrivacy] = useState(true);
  const [conf, setConf] = useState(0.35);

  const [file, setFile] = useState<File | null>(null);
  const [rtspUrl, setRtspUrl] = useState("");

  const [msg, setMsg] = useState("");

  const wsRef = useRef<WebSocket | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // ==========================================================
  // LOAD CAMERAS
  // ==========================================================

  const load = async () => {
    try {
      const response = await api.get("/api/cameras");

      const data = response.data || [];

      setCams(data);

      if (sel === null && data.length > 0) {
        setSel(data[0].id);
      }
    } catch (error: any) {
      setMsg(
        "Failed to load cameras: " +
          (error.response?.data?.detail || error.message)
      );
    }
  };

  useEffect(() => {
    load();

    return () => {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, []);

  // ==========================================================
  // LIVE POLLING
  // ==========================================================

  useEffect(() => {
    if (sel === null) return;

    const loadLive = async () => {
      try {
        const response = await api.get(
          `/api/cameras/${sel}/live`
        );

        setLive(response.data || {});
      } catch (error) {
        console.warn(
          "Failed to load live statistics",
          error
        );
      }
    };

    loadLive();

    const timer = setInterval(
      loadLive,
      2000
    );

    return () => {
      clearInterval(timer);
    };
  }, [sel]);

  // ==========================================================
  // WEBSOCKET
  // ==========================================================

  const connectWebSocket = (
    cameraId: number
  ) => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    const protocol =
      window.location.protocol === "https:"
        ? "wss"
        : "ws";

    const configuredHost =
      process.env.NEXT_PUBLIC_API_URL
        ?.replace(/^https?:\/\//, "")
        .replace(/\/$/, "");

    const host =
      configuredHost ||
      `${window.location.hostname}:8000`;

    const wsUrl =
      `${protocol}://${host}/ws/traffic/${cameraId}`;

    console.log(
      "Connecting traffic WebSocket:",
      wsUrl
    );

    const ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      console.log(
        "Traffic WebSocket connected."
      );

      setMsg(
        "Live AI tracking connected."
      );
    };

    ws.onmessage = (event) => {
      try {
        const data: TrafficStats =
          JSON.parse(event.data);

        setLive(data || {});

        // ====================================================
        // DRAW BACKEND ANNOTATED FRAME
        // ====================================================

        if (
          data.frame &&
          canvasRef.current
        ) {
          const canvas =
            canvasRef.current;

          const context =
            canvas.getContext("2d");

          if (!context) return;

          const image =
            new Image();

          image.onload = () => {
            canvas.width =
              image.width;

            canvas.height =
              image.height;

            context.drawImage(
              image,
              0,
              0,
              canvas.width,
              canvas.height
            );
          };

          image.onerror = () => {
            console.warn(
              "Unable to decode AI frame."
            );
          };

          image.src =
            `data:image/jpeg;base64,${data.frame}`;
        }
      } catch (error) {
        console.warn(
          "Invalid WebSocket message:",
          error
        );
      }
    };

    ws.onerror = (error) => {
      console.warn(
        "Traffic WebSocket error:",
        error
      );

      setMsg(
        "WebSocket connection error."
      );
    };

    ws.onclose = () => {
      console.log(
        "Traffic WebSocket disconnected."
      );
    };

    wsRef.current = ws;
  };

  // ==========================================================
  // FILE SELECTION
  // ==========================================================

  const selectFile = (
    selectedFile: File | null
  ) => {
    setFile(selectedFile);
    setMsg("");

    if (selectedFile) {
      setMsg(
        `Selected video: ${selectedFile.name}`
      );
    }
  };

  // ==========================================================
  // START ANALYSIS
  // ==========================================================

  const start = async (
    sourceType: string
  ) => {
    // ==========================================================
    // SOURCE DIAGNOSTICS
    // ==========================================================
    console.log("========== START ANALYSIS ==========");
    console.log("SOURCE TYPE:", sourceType);
    console.log("RTSP URL:", rtspUrl);
    console.log("SELECTED CAMERA:", sel);
    console.log("SELECTED FILE:", file?.name || "none");

    if (sel === null) {
      setMsg(
        "Select a camera first."
      );
      return;
    }

    const selectedCamera =
      cams.find(
        (camera) =>
          camera.id === sel
      );

    if (!selectedCamera) {
      setMsg(
        "Selected camera could not be found."
      );
      return;
    }

    setMsg("");

    let source = "";

    try {
      // ======================================================
      // UPLOAD
      // ======================================================

      if (
        sourceType === "UPLOAD"
      ) {
        if (!file) {
          setMsg(
            "Select a video file first."
          );
          return;
        }

        setMsg(
          "Uploading video..."
        );

        const formData =
          new FormData();

        formData.append(
          "file",
          file
        );

        const uploadResponse =
          await api.post(
            "/api/cameras/upload",
            formData
          );

        source =
          uploadResponse.data?.path;

        if (!source) {
          throw new Error(
            "Upload succeeded but no video path was returned."
          );
        }
      }

      // ======================================================
      // WEBCAM
      // ======================================================

      else if (
        sourceType === "WEBCAM"
      ) {
        source = "0";
      }

      // ======================================================
      // RTSP
      // ======================================================

      else if (
        sourceType === "RTSP"
      ) {
        // RTSP does NOT require an uploaded video file.
        const enteredRtsp = rtspUrl.trim();
        const configuredRtsp =
          selectedCamera.stream_url?.trim() || "";

        source = enteredRtsp || configuredRtsp;

        console.log("RTSP SOURCE:", source);

        if (!source) {
          setMsg(
            "Enter an RTSP URL or configure one for this camera."
          );
          return;
        }
      }

      // ======================================================
      // VALIDATE
      // ======================================================

      if (!source) {
        setMsg(
          "No video source is available."
        );
        return;
      }

      setMsg(
        "Starting AI traffic analysis..."
      );

      // ======================================================
      // START BACKEND
      // ======================================================

      console.log("SENDING START REQUEST:", {
        cameraId: sel,
        sourceType,
        source,
        privacy,
        conf,
        iou: 0.45,
      });

      const response =
        await api.post(
          `/api/cameras/${sel}/start`,
          {
            source_type: sourceType,
            source,
            privacy,
            conf,
            iou: 0.45,
            preprocess: {},
          }
        );

      console.log(
        "Analysis started:",
        response.data
      );

      setRunning(true);
      setPaused(false);

      // Connect after backend accepts
      // the analysis request.

      connectWebSocket(sel);

      setMsg(
        "AI traffic analysis is running."
      );
    } catch (error: any) {
      console.error(
        "Analysis start failed:",
        error
      );

      setRunning(false);
      setPaused(false);

      const detail =
        error.response?.data?.detail ||
        error.message ||
        "Failed to start analysis.";

      setMsg(
        `${sourceType} failed: ${detail}`
      );
    }
  };

  // ==========================================================
  // STOP
  // ==========================================================

  const stop = async () => {
    if (sel === null) return;

    try {
      await api.post(
        `/api/cameras/${sel}/stop`
      );

      setRunning(false);
      setPaused(false);

      setMsg(
        "Analysis stopped."
      );

      if (wsRef.current) {
        wsRef.current.close();

        wsRef.current = null;
      }

      setLive({});

      // Clear canvas.

      if (canvasRef.current) {
        const canvas =
          canvasRef.current;

        const context =
          canvas.getContext("2d");

        if (context) {
          context.clearRect(
            0,
            0,
            canvas.width,
            canvas.height
          );
        }
      }

      await load();
    } catch (error: any) {
      setMsg(
        error.response?.data?.detail ||
          "Failed to stop analysis."
      );
    }
  };

  // ==========================================================
  // PAUSE
  // ==========================================================

  const togglePause = async () => {
    if (
      sel === null ||
      !running
    ) {
      return;
    }

    const nextPaused =
      !paused;

    try {
      await api.post(
        `/api/cameras/${sel}/pause`,
        {
          paused: nextPaused,
        }
      );

      setPaused(
        nextPaused
      );

      setMsg(
        nextPaused
          ? "AI analysis paused."
          : "AI analysis resumed."
      );
    } catch (error: any) {
      setMsg(
        error.response?.data?.detail ||
          "Failed to change pause state."
      );
    }
  };

  // ==========================================================
  // SELECTED CAMERA
  // ==========================================================

  const selected =
    cams.find(
      (camera) =>
        camera.id === sel
    );

  const stats =
    live || {};

  // ==========================================================
  // NORMALIZE COUNTERS
  // ==========================================================

  const vehicles =
    stats.vehicles ??
    stats.vehicle_count ??
    0;

  const wrongWay =
    stats.wrong_way ?? 0;

  const overspeed =
    stats.overspeed ?? 0;

  const noParking =
    stats.illegal_parking ?? 0;

  const people =
    stats.person_count ?? 0;

  // ==========================================================
  // CONGESTION
  // ==========================================================

  const congestionColor: Record<
    string,
    string
  > = {
    LOW: "#22c55e",
    MODERATE: "#eab308",
    HIGH: "#f97316",
    CRITICAL: "#ef4444",
  };

  // ==========================================================
  // RENDER
  // ==========================================================

  return (
    <Shell>
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">

        {/* ====================================================
            LEFT CONTROL PANEL
        ==================================================== */}

        <aside className="glass p-4 space-y-3">

          <h2 className="text-sm font-semibold text-cyan-300">
            Traffic Cameras
          </h2>

          {cams.length === 0 && (
            <p className="text-xs text-slate-500">
              No cameras available.
            </p>
          )}

          {cams.map(
            (camera) => (
              <button
                key={camera.id}
                onClick={() => {
                  if (
                    running &&
                    camera.id !== sel
                  ) {
                    setMsg(
                      "Stop the current analysis before changing cameras."
                    );

                    return;
                  }

                  setSel(
                    camera.id
                  );

                  setLive({});

                  setMsg("");
                }}
                className={`
                  w-full text-left
                  p-3 rounded-lg
                  text-sm border
                  transition
                  ${
                    sel === camera.id
                      ? "border-cyan-500 bg-cyan-500/10"
                      : "border-white/10 hover:border-cyan-500/40"
                  }
                `}
              >

                <div className="flex items-center justify-between">

                  <span className="font-medium">
                    {camera.camera_name}
                  </span>

                  <span
                    className={
                      camera.status ===
                      "ONLINE"
                        ? "text-green-400 text-[10px]"
                        : "text-slate-500 text-[10px]"
                    }
                  >
                    {camera.status ||
                      "OFFLINE"}
                  </span>

                </div>

                <span className="text-xs text-slate-500">
                  {camera.camera_code}
                </span>

                {camera.location_name && (
                  <div className="text-[10px] text-slate-600 mt-1">
                    {camera.location_name}
                  </div>
                )}

              </button>
            )
          )}

          {/* ==================================================
              SETTINGS
          ================================================== */}

          <div className="pt-3 border-t border-white/10 space-y-3 text-xs">

            <label className="flex items-center gap-2">

              <ShieldCheck
                size={14}
                className="text-green-400"
              />

              <input
                type="checkbox"
                checked={privacy}
                onChange={(event) =>
                  setPrivacy(
                    event.target.checked
                  )
                }
              />

              <span>
                Privacy Mode
              </span>

            </label>

            {/* CONFIDENCE */}

            <label className="block">

              <div className="flex justify-between mb-1">

                <span>
                  Detection Confidence
                </span>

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
                onChange={(event) =>
                  setConf(
                    Number(
                      event.target.value
                    )
                  )
                }
                className="w-full accent-cyan-500"
              />

            </label>

            {/* VIDEO */}

            <label className="block text-slate-400">

              Upload traffic video

              <input
                type="file"
                accept="video/*"
                onChange={(event) =>
                  selectFile(
                    event.target.files?.[0] ||
                      null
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

            {/* RTSP */}

            <label className="block text-slate-400">

              RTSP URL

              <input
                type="text"
                value={rtspUrl}
                onChange={(event) =>
                  setRtspUrl(
                    event.target.value
                  )
                }
                placeholder="rtsp://camera-address/stream"
                className="
                  mt-1 w-full
                  rounded-md
                  bg-black/30
                  border border-white/10
                  px-2 py-1.5
                  text-[10px]
                  text-white
                  outline-none
                  focus:border-cyan-500/50
                "
              />

            </label>

          </div>

        </aside>

        {/* ====================================================
            MAIN AREA
        ==================================================== */}

        <section className="lg:col-span-3 space-y-4">

          <div className="glass p-3">

            {/* ==================================================
                CONTROLS
            ================================================== */}

            <div className="flex flex-wrap gap-2 mb-3">

              <button
                onClick={() =>
                  start("UPLOAD")
                }
                disabled={running}
                className="
                  flex items-center gap-1
                  px-3 py-1.5
                  rounded-lg
                  bg-cyan-500/20
                  text-cyan-300
                  text-sm
                  disabled:opacity-50
                "
              >
                <Play size={14} />
                Analyze Upload
              </button>

              <button
                onClick={() =>
                  start("WEBCAM")
                }
                disabled={running}
                className="
                  flex items-center gap-1
                  px-3 py-1.5
                  rounded-lg
                  bg-blue-500/20
                  text-blue-300
                  text-sm
                  disabled:opacity-50
                "
              >
                <Video size={14} />
                Webcam
              </button>

              <button
                onClick={() =>
                  start("RTSP")
                }
                disabled={running}
                className="
                  flex items-center gap-1
                  px-3 py-1.5
                  rounded-lg
                  bg-purple-500/20
                  text-purple-300
                  text-sm
                  disabled:opacity-50
                "
              >
                <Play size={14} />
                RTSP
              </button>

              <button
                onClick={
                  togglePause
                }
                disabled={!running}
                className="
                  flex items-center gap-1
                  px-3 py-1.5
                  rounded-lg
                  bg-white/10
                  text-sm
                  disabled:opacity-50
                "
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
                className="
                  flex items-center gap-1
                  px-3 py-1.5
                  rounded-lg
                  bg-red-500/20
                  text-red-300
                  text-sm
                  disabled:opacity-50
                "
              >
                <Square size={14} />
                Stop
              </button>

              {running && (
                <span className="flex items-center gap-1 text-xs text-green-400 ml-2">
                  <span className="live-dot" />

                  {paused
                    ? "PAUSED"
                    : "LIVE AI TRACKING"}
                </span>
              )}

            </div>

            {/* ==================================================
                MESSAGE
            ================================================== */}

            {msg && (
              <p
                className={`
                  text-xs mb-2
                  ${
                    msg.includes(
                      "failed"
                    ) ||
                    msg.includes(
                      "Failed"
                    ) ||
                    msg.includes(
                      "error"
                    ) ||
                    msg.includes(
                      "Error"
                    )
                      ? "text-red-400"
                      : "text-amber-400"
                  }
                `}
              >
                {msg}
              </p>
            )}

            {/* ==================================================
                AI VIDEO DISPLAY
            ================================================== */}

            <div
              className="
                relative
                bg-black
                rounded-xl
                overflow-hidden
                aspect-video
                border border-cyan-500/20
              "
            >

              {/* ==============================================
                  CANVAS = ACTUAL AI LIVE VIDEO
              ============================================== */}

              <canvas
                ref={canvasRef}
                id="trafficCanvas"
                className="
                  absolute
                  inset-0
                  w-full
                  h-full
                  object-contain
                "
              />

              {/* ==============================================
                  WAITING SCREEN
              ============================================== */}

              {!running && (
                <div
                  className="
                    absolute
                    inset-0
                    flex
                    items-center
                    justify-center
                    text-slate-600
                    text-sm
                    text-center
                    px-4
                  "
                >
                  <div>

                    <Video
                      size={38}
                      className="
                        mx-auto
                        mb-3
                        opacity-40
                      "
                    />

                    <p>
                      No active AI analysis
                    </p>

                    <p className="text-xs mt-1">
                      Select a video,
                      webcam or RTSP
                      source to start
                    </p>

                  </div>
                </div>
              )}

              {/* ==============================================
                  PAUSED
              ============================================== */}

              {running &&
                paused && (
                  <div
                    className="
                      absolute
                      top-12
                      left-1/2
                      -translate-x-1/2
                      bg-black/70
                      border border-yellow-500/30
                      px-4 py-2
                      rounded-lg
                      text-yellow-300
                      text-xs
                    "
                  >
                    AI ANALYSIS PAUSED
                  </div>
                )}

              {/* ==============================================
                  TOP HUD
              ============================================== */}

              <div
                className="
                  absolute
                  inset-0
                  pointer-events-none
                "
              >

                <div
                  className="
                    absolute
                    top-2
                    left-3
                    flex
                    items-center
                    gap-3
                    text-[11px]
                    font-mono
                    text-cyan-300
                  "
                >

                  {running && (
                    <>
                      <span className="live-dot" />

                      <span>
                        LIVE AI
                      </span>
                    </>
                  )}

                  <span>
                    {selected?.camera_code ||
                      "—"}
                  </span>

                  <span>
                    FPS:{" "}
                    {typeof stats.fps ===
                    "number"
                      ? stats.fps.toFixed(
                          1
                        )
                      : "0.0"}
                  </span>

                </div>

                <div
                  className="
                    absolute
                    top-2
                    right-3
                    text-[11px]
                    font-mono
                    text-slate-200
                  "
                >
                  PRIVACY:{" "}
                  {privacy
                    ? "ON"
                    : "OFF"}
                </div>

                {/* ==========================================
                    BOTTOM HUD
                ========================================== */}

                <div
                  className="
                    absolute
                    bottom-2
                    left-3
                    right-3
                    grid
                    grid-cols-2
                    md:grid-cols-6
                    gap-2
                    text-[10px]
                    font-mono
                  "
                >

                  <span className="bg-black/60 rounded px-2 py-1 text-white">
                    VEHICLES:{" "}
                    {vehicles}
                  </span>

                  <span className="bg-black/60 rounded px-2 py-1 text-white">
                    PEOPLE:{" "}
                    {people}
                  </span>

                  <span className="bg-black/60 rounded px-2 py-1 text-yellow-300">
                    OVERSPEED:{" "}
                    {overspeed}
                  </span>

                  <span className="bg-black/60 rounded px-2 py-1 text-red-300">
                    WRONG WAY:{" "}
                    {wrongWay}
                  </span>

                  <span className="bg-black/60 rounded px-2 py-1 text-orange-300">
                    NO PARKING:{" "}
                    {noParking}
                  </span>

                  <span
                    className="bg-black/60 rounded px-2 py-1"
                    style={{
                      color:
                        congestionColor[
                          stats.congestion ||
                            ""
                        ] ||
                        "#94a3b8",
                    }}
                  >
                    {stats.congestion ||
                      "—"}
                  </span>

                </div>

              </div>

            </div>

          </div>

          {/* ==================================================
              LIVE VIOLATION SUMMARY
          ================================================== */}

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">

            <div className="glass p-3">

              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Car
                  size={15}
                  className="text-cyan-400"
                />

                Vehicles
              </div>

              <div className="text-2xl font-bold text-white mt-1">
                {vehicles}
              </div>

            </div>

            <div className="glass p-3">

              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Gauge
                  size={15}
                  className="text-yellow-400"
                />

                Overspeed
              </div>

              <div className="text-2xl font-bold text-yellow-300 mt-1">
                {overspeed}
              </div>

            </div>

            <div className="glass p-3">

              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Navigation
                  size={15}
                  className="text-red-400"
                />

                Wrong Way
              </div>

              <div className="text-2xl font-bold text-red-300 mt-1">
                {wrongWay}
              </div>

            </div>

            <div className="glass p-3">

              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Ban
                  size={15}
                  className="text-orange-400"
                />

                No Parking
              </div>

              <div className="text-2xl font-bold text-orange-300 mt-1">
                {noParking}
              </div>

            </div>

          </div>

          {/* ==================================================
              TRACKED VEHICLES
          ================================================== */}

          <div className="glass p-4">

            <div className="flex items-center justify-between mb-3">

              <h3 className="text-sm font-semibold text-cyan-300">
                Live Vehicle Tracking
              </h3>

              <span className="text-[10px] text-slate-500">
                {Array.isArray(
                  stats.tracked_objects
                )
                  ? stats.tracked_objects.length
                  : 0}{" "}
                tracked
              </span>

            </div>

            {Array.isArray(
              stats.tracked_objects
            ) &&
            stats.tracked_objects.length >
              0 ? (

              <div className="overflow-x-auto">

                <table className="w-full text-xs">

                  <thead>

                    <tr className="border-b border-white/10 text-slate-500">

                      <th className="text-left p-2">
                        ID
                      </th>

                      <th className="text-left p-2">
                        Vehicle
                      </th>

                      <th className="text-left p-2">
                        Direction
                      </th>

                      <th className="text-left p-2">
                        Speed
                      </th>

                      <th className="text-left p-2">
                        Status
                      </th>

                    </tr>

                  </thead>

                  <tbody>

                    {stats.tracked_objects
                      .slice(0, 20)
                      .map(
                        (
                          object: any,
                          index: number
                        ) => {

                          const wrong =
                            Boolean(
                              object.wrong_way
                            );

                          const fast =
                            Boolean(
                              object.overspeed
                            );

                          const parked =
                            Boolean(
                              object.illegal_parking
                            );

                          const vehicle =
                            object.vehicle_type ||
                            object.class ||
                            "UNKNOWN";

                          const speed =
                            Number(
                              object.speed ||
                                object.speed_kmh ||
                                0
                            );

                          return (
                            <tr
                              key={`${object.track_id || index}-${index}`}
                              className="border-b border-white/5"
                            >

                              <td className="p-2 text-cyan-300 font-mono">
                                #
                                {object.track_id ??
                                  object.id ??
                                  index + 1}
                              </td>

                              <td className="p-2 text-white">
                                {String(
                                  vehicle
                                ).toUpperCase() ===
                                "MOTORCYCLE"
                                  ? "BIKE"
                                  : String(
                                      vehicle
                                    ).toUpperCase()}
                              </td>

                              <td className="p-2 text-slate-300">
                                {object.direction ||
                                  "UNKNOWN"}
                              </td>

                              <td className="p-2 text-slate-300">
                                {speed.toFixed(
                                  1
                                )}{" "}
                                km/h
                              </td>

                              <td className="p-2">

                                {wrong && (
                                  <span className="text-red-400 mr-2">
                                    WRONG WAY
                                  </span>
                                )}

                                {fast && (
                                  <span className="text-yellow-400 mr-2">
                                    OVERSPEED
                                  </span>
                                )}

                                {parked && (
                                  <span className="text-orange-400">
                                    NO PARKING
                                  </span>
                                )}

                                {!wrong &&
                                  !fast &&
                                  !parked && (
                                    <span className="text-green-400">
                                      NORMAL
                                    </span>
                                  )}

                              </td>

                            </tr>
                          );
                        }
                      )}

                  </tbody>

                </table>

              </div>

            ) : (

              <div className="py-8 text-center text-xs text-slate-600">
                Start AI analysis to see
                tracked vehicles.
              </div>

            )}

          </div>

          {/* ==================================================
              AI MODEL STATUS
          ================================================== */}

          <div className="glass p-4">

            <h3 className="text-sm font-semibold text-cyan-300 mb-3">
              AI Model Status
            </h3>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">

              {Object.entries(
                stats.model_status || {
                  yolov8: running
                    ? "Loading..."
                    : "Ready",

                  tracker:
                    running
                      ? "ByteTrack"
                      : "Ready",

                  helmet:
                    "Model Required",

                  seatbelt:
                    "Model Required",
                }
              ).map(
                ([key, value]) => (

                  <div
                    key={key}
                    className="
                      border
                      border-white/10
                      rounded-lg
                      p-2
                    "
                  >

                    <div className="text-slate-500 uppercase">
                      {key.replace(
                        /_/g,
                        " "
                      )}
                    </div>

                    <div
                      className={
                        String(
                          value
                        ).includes(
                          "Required"
                        )
                          ? "text-amber-400"
                          : String(
                              value
                            ).includes(
                              "Not"
                            )
                          ? "text-amber-400"
                          : "text-green-400"
                      }
                    >
                      {String(value)}
                    </div>

                  </div>

                )
              )}

            </div>

            {stats.privacy && (
              <p className="text-xs text-slate-400 mt-3">
                Faces anonymized:{" "}
                {stats.privacy.faces ??
                  0}

                {" · "}

                Plates anonymized:{" "}
                {stats.privacy.plates ??
                  0}
              </p>
            )}

            {stats.signal_recommendation && (
              <p className="text-xs text-cyan-300 mt-2">
                Signal recommendation:{" "}
                {stats.signal_recommendation}
              </p>
            )}

            {stats.error && (
              <p className="text-xs text-red-400 mt-2">
                Pipeline error:{" "}
                {stats.error}
              </p>
            )}

            {running && (
              <p className="text-[10px] text-slate-500 mt-3">
                Camera:{" "}
                {selected?.camera_name ||
                  "—"}

                {" · "}

                Direction:{" "}
                {selected?.allowed_direction ||
                  "—"}

                {" · "}

                Speed limit:{" "}
                {selected?.speed_limit_kmh ||
                  0}{" "}
                km/h
              </p>
            )}

          </div>

        </section>

      </div>
    </Shell>
  );
}