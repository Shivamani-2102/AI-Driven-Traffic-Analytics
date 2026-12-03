"use client";

import { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import {
  Download,
  FileDown,
  FilePlus2,
  RefreshCw,
  Search,
} from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";

type Camera = {
  id: number;
  name?: string;
  location?: string;
  status?: string;
};

type VehicleRow = {
  vehicle_id: string | number;
  vehicle_type: string;
  right_way: boolean | string;
  wrong_way: boolean | string;
  no_parking: boolean | string;
  overspeed: boolean | string;
  helmet_seatbelt: boolean | string;
  speed_kmh?: number;
  direction?: string;
  penalty?: number;
  penalty_status?: string;
  violation?: string;
};

type ReportItem = {
  id: number;
  type?: string;
  from?: string;
  to?: string;
  by?: string;
};

const boolValue = (value: boolean | string | undefined) => {
  if (typeof value === "boolean") return value;

  return String(value ?? "").toLowerCase() === "yes";
};

function YesNo({
  value,
}: {
  value: boolean | string | undefined;
}) {
  const yes = boolValue(value);

  return (
    <span
      className={`inline-flex px-2 py-0.5 rounded-md text-[11px] font-semibold ${
        yes
          ? "bg-red-500/15 text-red-300 border border-red-500/20"
          : "bg-emerald-500/15 text-emerald-300 border border-emerald-500/20"
      }`}
    >
      {yes ? "YES" : "NO"}
    </span>
  );
}

export default function Reports() {
  const { can } = useAuth();

  const [reports, setReports] = useState<ReportItem[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraId, setCameraId] = useState("");

  const [vehicles, setVehicles] = useState<VehicleRow[]>([]);
  const [search, setSearch] = useState("");

  const [loadingVehicles, setLoadingVehicles] = useState(false);
  const [downloadingCamera, setDownloadingCamera] = useState(false);

  const [type, setType] = useState("Traffic Report");

  const [from, setFrom] = useState(
    new Date(Date.now() - 7 * 864e5)
      .toISOString()
      .slice(0, 10)
  );

  const [to, setTo] = useState(
    new Date().toISOString().slice(0, 10)
  );

  const [msg, setMsg] = useState("");
  const [downloading, setDownloading] =
    useState<number | null>(null);

  // =========================================================
  // LOAD HISTORICAL REPORTS
  // =========================================================

  const loadReports = async () => {
    if (!can("reports")) return;

    try {
      const response = await api.get("/api/reports");

      setReports(
        Array.isArray(response.data)
          ? response.data
          : []
      );
    } catch (error: any) {
      console.error(
        "Failed to load reports:",
        error
      );

      setMsg(
        error.response?.data?.detail ||
          "Failed to load generated reports."
      );
    }
  };

  // =========================================================
  // LOAD CAMERAS
  // =========================================================

  const loadCameras = async () => {
    try {
      const response = await api.get("/api/cameras");

      const list = Array.isArray(response.data)
        ? response.data
        : [];

      setCameras(list);

      if (!cameraId && list.length > 0) {
        setCameraId(String(list[0].id));
      }
    } catch (error: any) {
      console.error(
        "Failed to load cameras:",
        error
      );

      setMsg(
        error.response?.data?.detail ||
          "Failed to load cameras."
      );
    }
  };

  // =========================================================
  // LOAD VEHICLE REPORT
  // =========================================================

  const loadVehicleReport = async (
    id = cameraId
  ) => {
    if (!id) {
      setVehicles([]);
      return;
    }

    setLoadingVehicles(true);

    try {
      const response = await api.get(
        `/api/cameras/${id}/report`
      );

      const data = response.data;

      const rows = Array.isArray(data)
        ? data
        : Array.isArray(data?.vehicles)
        ? data.vehicles
        : Array.isArray(data?.rows)
        ? data.rows
        : [];

      setVehicles(rows);
      setMsg("");
    } catch (error: any) {
      console.error(
        "Failed to load vehicle report:",
        error
      );

      setVehicles([]);

      setMsg(
        error.response?.data?.detail ||
          "Vehicle report is not available for this camera."
      );
    } finally {
      setLoadingVehicles(false);
    }
  };

  // =========================================================
  // INITIAL LOAD
  // =========================================================

  useEffect(() => {
    loadReports();
    loadCameras();
  }, []);

  // =========================================================
  // CAMERA CHANGE
  // =========================================================

  useEffect(() => {
    if (cameraId) {
      loadVehicleReport(cameraId);
    }
  }, [cameraId]);

  // =========================================================
  // GENERATE HISTORICAL REPORT
  // =========================================================

  const generate = async () => {
    setMsg("");

    try {
      const { data } = await api.post(
        "/api/reports/generate",
        {
          report_type: type,
          date_from: `${from}T00:00:00`,
          date_to: `${to}T23:59:59`,
        }
      );

      setMsg(
        `Report generated successfully: ${
          data.file || "CSV report"
        }`
      );

      await loadReports();
    } catch (error: any) {
      console.error(
        "Report generation failed:",
        error
      );

      setMsg(
        error.response?.data?.detail ||
          "Failed to generate report. Requires ADMIN or ANALYST role."
      );
    }
  };

  // =========================================================
  // DOWNLOAD HISTORICAL REPORT
  // =========================================================

  const downloadReport = async (
    reportId: number
  ) => {
    setDownloading(reportId);
    setMsg("");

    try {
      const response = await api.get(
        `/api/reports/download/${reportId}`,
        {
          responseType: "blob",
        }
      );

      const blob = new Blob(
        [response.data],
        {
          type: "text/csv;charset=utf-8;",
        }
      );

      const url =
        window.URL.createObjectURL(blob);

      const link =
        document.createElement("a");

      link.href = url;

      link.download =
        `traffic_report_${reportId}.csv`;

      document.body.appendChild(link);

      link.click();

      link.remove();

      window.URL.revokeObjectURL(url);

      setMsg(
        "Report downloaded successfully."
      );
    } catch (error: any) {
      console.error(
        "CSV download failed:",
        error
      );

      setMsg(
        error.response?.data?.detail ||
          "Failed to download generated report."
      );
    } finally {
      setDownloading(null);
    }
  };

  // =========================================================
  // DOWNLOAD VEHICLE REPORT
  // =========================================================

  const downloadVehicleReport = async () => {
    if (!cameraId) return;

    setDownloadingCamera(true);
    setMsg("");

    try {
      const response = await api.get(
        `/api/cameras/${cameraId}/report.csv`,
        {
          responseType: "blob",
        }
      );

      const blob = new Blob(
        [response.data],
        {
          type: "text/csv;charset=utf-8;",
        }
      );

      const url =
        window.URL.createObjectURL(blob);

      const link =
        document.createElement("a");

      link.href = url;

      link.download =
        `camera_${cameraId}_vehicle_report.csv`;

      document.body.appendChild(link);

      link.click();

      link.remove();

      window.URL.revokeObjectURL(url);

      setMsg(
        "Vehicle violation report downloaded successfully."
      );
    } catch (error: any) {
      console.error(
        "Vehicle CSV download failed:",
        error
      );

      setMsg(
        error.response?.data?.detail ||
          "Vehicle CSV report is not available for this camera."
      );
    } finally {
      setDownloadingCamera(false);
    }
  };

  // =========================================================
  // SEARCH
  // =========================================================

  const filteredVehicles = useMemo(() => {
    const q = search
      .trim()
      .toLowerCase();

    if (!q) {
      return vehicles;
    }

    return vehicles.filter((vehicle) =>
      [
        vehicle.vehicle_id,
        vehicle.vehicle_type,
        vehicle.direction,
        vehicle.penalty_status,
        vehicle.violation,
      ]
        .join(" ")
        .toLowerCase()
        .includes(q)
    );
  }, [vehicles, search]);

  // =========================================================
  // SUMMARY
  // =========================================================

  const totalViolations =
    vehicles.filter(
      (vehicle) =>
        boolValue(vehicle.wrong_way) ||
        boolValue(vehicle.no_parking) ||
        boolValue(vehicle.overspeed) ||
        boolValue(
          vehicle.helmet_seatbelt
        )
    ).length;

  const totalPenalty =
    vehicles.reduce(
      (sum, vehicle) =>
        sum + Number(vehicle.penalty || 0),
      0
    );

  const selectedCamera =
    cameras.find(
      (camera) =>
        String(camera.id) === cameraId
    );

  // =========================================================
  // UI
  // =========================================================

  return (
    <Shell>
      <div className="space-y-5">

        {/* ================================================= */}
        {/* HEADER */}
        {/* ================================================= */}

        <div>
          <h1 className="text-lg font-bold">
            Traffic Reports
          </h1>

          <p className="text-xs text-slate-500 mt-1">
            Vehicle-level traffic violations,
            tracking results and penalties.
          </p>
        </div>

        {/* ================================================= */}
        {/* MESSAGE */}
        {/* ================================================= */}

        {msg && (
          <div className="glass p-3 rounded-xl text-xs text-amber-300 break-all">
            {msg}
          </div>
        )}

        {/* ================================================= */}
        {/* TOP SECTION */}
        {/* ================================================= */}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">

          {/* ================================================= */}
          {/* CAMERA REPORT CONTROLS */}
          {/* ================================================= */}

          <section className="glass p-4 space-y-3">

            <h2 className="text-sm font-semibold text-cyan-300">
              Live Vehicle Report
            </h2>

            <label className="text-xs text-slate-400 block">
              Camera

              <select
                value={cameraId}
                onChange={(e) =>
                  setCameraId(e.target.value)
                }
                className="w-full glass bg-transparent p-2 mt-1 rounded-lg text-sm"
              >
                <option value="">
                  Select camera
                </option>

                {cameras.map((camera) => (
                  <option
                    key={camera.id}
                    value={camera.id}
                  >
                    {camera.name ||
                      `Camera ${camera.id}`}

                    {camera.location
                      ? ` — ${camera.location}`
                      : ""}
                  </option>
                ))}
              </select>
            </label>

            {/* SUMMARY CARDS */}

            <div className="grid grid-cols-2 gap-2">

              <div className="rounded-xl border border-white/10 p-3">
                <p className="text-[10px] text-slate-500 uppercase">
                  Vehicles
                </p>

                <p className="text-xl font-bold mt-1">
                  {vehicles.length}
                </p>
              </div>

              <div className="rounded-xl border border-white/10 p-3">
                <p className="text-[10px] text-slate-500 uppercase">
                  Violations
                </p>

                <p className="text-xl font-bold mt-1 text-red-300">
                  {totalViolations}
                </p>
              </div>

              <div className="rounded-xl border border-white/10 p-3">
                <p className="text-[10px] text-slate-500 uppercase">
                  Penalty
                </p>

                <p className="text-xl font-bold mt-1 text-amber-300">
                  ₹
                  {totalPenalty.toLocaleString(
                    "en-IN"
                  )}
                </p>
              </div>

              <div className="rounded-xl border border-white/10 p-3">
                <p className="text-[10px] text-slate-500 uppercase">
                  Camera
                </p>

                <p className="text-sm font-semibold mt-1 truncate">
                  {selectedCamera?.name ||
                    "—"}
                </p>
              </div>

            </div>

            {/* ACTIONS */}

            <div className="grid grid-cols-2 gap-2">

              <button
                onClick={() =>
                  loadVehicleReport()
                }
                disabled={
                  !cameraId ||
                  loadingVehicles
                }
                className="flex items-center justify-center gap-2 py-2 rounded-xl border border-white/10 text-sm disabled:opacity-50"
              >
                <RefreshCw
                  size={14}
                  className={
                    loadingVehicles
                      ? "animate-spin"
                      : ""
                  }
                />

                Refresh
              </button>

              <button
                onClick={
                  downloadVehicleReport
                }
                disabled={
                  !cameraId ||
                  downloadingCamera
                }
                className="flex items-center justify-center gap-2 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-sm font-semibold disabled:opacity-50"
              >
                <Download size={14} />

                {downloadingCamera
                  ? "Downloading..."
                  : "CSV"}
              </button>

            </div>

            <p className="text-[10px] text-slate-500 leading-4">
              Helmet/seatbelt detection requires
              a dedicated trained model. Standard
              YOLOv8 COCO classes do not detect
              helmet or seatbelt violations.
            </p>

          </section>

          {/* ================================================= */}
          {/* VEHICLE TABLE */}
          {/* ================================================= */}

          <section className="glass p-4 lg:col-span-2">

            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-3">

              <div>
                <h2 className="text-sm font-semibold text-cyan-300">
                  Vehicle Violation Table
                </h2>

                <p className="text-[11px] text-slate-500 mt-1">
                  {filteredVehicles.length} of{" "}
                  {vehicles.length} vehicles
                </p>
              </div>

              <div className="relative w-full sm:w-64">

                <Search
                  size={14}
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
                />

                <input
                  value={search}
                  onChange={(e) =>
                    setSearch(e.target.value)
                  }
                  placeholder="Search vehicle..."
                  className="w-full glass bg-transparent pl-9 pr-3 py-2 rounded-lg text-xs outline-none"
                />

              </div>

            </div>

            <div className="overflow-x-auto max-h-[520px]">

              <table className="w-full text-xs min-w-[1050px]">

                <thead className="sticky top-0 bg-slate-950/95 z-10">

                  <tr className="text-slate-500 text-left border-b border-white/10">

                    <th className="p-2">
                      Vehicle ID
                    </th>

                    <th className="p-2">
                      Vehicle Type
                    </th>

                    <th className="p-2">
                      Right Way
                    </th>

                    <th className="p-2">
                      Wrong Way
                    </th>

                    <th className="p-2">
                      No Parking
                    </th>

                    <th className="p-2">
                      Overspeed
                    </th>

                    <th className="p-2">
                      Helmet / Seatbelt
                    </th>

                    <th className="p-2">
                      Speed
                    </th>

                    <th className="p-2">
                      Fine / Penalty
                    </th>

                    <th className="p-2">
                      Status
                    </th>

                  </tr>

                </thead>

                <tbody>

                  {filteredVehicles.map(
                    (vehicle, index) => (
                      <tr
                        key={`${vehicle.vehicle_id}-${index}`}
                        className="border-b border-white/5 hover:bg-white/[0.03]"
                      >

                        <td className="p-2 font-semibold text-cyan-300">
                          #{vehicle.vehicle_id}
                        </td>

                        <td className="p-2 uppercase">
                          {vehicle.vehicle_type ||
                            "UNKNOWN"}
                        </td>

                        <td className="p-2">
                          <YesNo
                            value={
                              vehicle.right_way
                            }
                          />
                        </td>

                        <td className="p-2">
                          <YesNo
                            value={
                              vehicle.wrong_way
                            }
                          />
                        </td>

                        <td className="p-2">
                          <YesNo
                            value={
                              vehicle.no_parking
                            }
                          />
                        </td>

                        <td className="p-2">
                          <YesNo
                            value={
                              vehicle.overspeed
                            }
                          />
                        </td>

                        <td className="p-2">
                          <YesNo
                            value={
                              vehicle.helmet_seatbelt
                            }
                          />
                        </td>

                        <td className="p-2">
                          {vehicle.speed_kmh !=
                          null
                            ? `${Number(
                                vehicle.speed_kmh
                              ).toFixed(1)} km/h`
                            : "—"}
                        </td>

                        <td className="p-2 font-semibold text-amber-300">
                          {vehicle.penalty !=
                          null
                            ? `₹${Number(
                                vehicle.penalty
                              ).toLocaleString(
                                "en-IN"
                              )}`
                            : "—"}
                        </td>

                        <td className="p-2">
                          {vehicle.penalty_status ||
                            vehicle.violation ||
                            "—"}
                        </td>

                      </tr>
                    )
                  )}

                  {!filteredVehicles.length && (
                    <tr>
                      <td
                        colSpan={10}
                        className="p-8 text-center text-slate-500"
                      >
                        {loadingVehicles
                          ? "Loading vehicle report..."
                          : cameraId
                          ? "No tracked vehicles or violations available yet."
                          : "Select a camera to view the vehicle report."}
                      </td>
                    </tr>
                  )}

                </tbody>

              </table>

            </div>

          </section>

        </div>

        {/* ================================================= */}
        {/* HISTORICAL REPORT GENERATION */}
        {/* ================================================= */}

        <section className="glass p-4">

          <div className="mb-3">

            <h2 className="text-sm font-semibold text-cyan-300">
              Generate Historical Report
            </h2>

            <p className="text-[11px] text-slate-500">
              Generate a CSV report for a selected date range.
            </p>

          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">

            <label className="text-xs text-slate-400">

              Report Type

              <select
                value={type}
                onChange={(e) =>
                  setType(e.target.value)
                }
                className="w-full glass bg-transparent p-2 mt-1 rounded-lg text-sm"
              >
                <option>
                  Traffic Report
                </option>

                <option>
                  Violation Report
                </option>
              </select>

            </label>

            <label className="text-xs text-slate-400">

              From

              <input
                type="date"
                value={from}
                onChange={(e) =>
                  setFrom(e.target.value)
                }
                className="w-full glass bg-transparent p-2 mt-1 rounded-lg"
              />

            </label>

            <label className="text-xs text-slate-400">

              To

              <input
                type="date"
                value={to}
                onChange={(e) =>
                  setTo(e.target.value)
                }
                className="w-full glass bg-transparent p-2 mt-1 rounded-lg"
              />

            </label>

            <button
              onClick={generate}
              className="flex items-center gap-2 justify-center py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-sm font-semibold"
            >
              <FilePlus2 size={15} />

              Generate CSV
            </button>

          </div>

          <p className="text-[11px] text-slate-500 mt-2">
            Requires ADMIN or ANALYST role.
          </p>

        </section>

        {/* ================================================= */}
        {/* GENERATED REPORTS */}
        {/* ================================================= */}

        <section className="glass p-4">

          <h2 className="text-sm font-semibold text-cyan-300 mb-3">
            Generated Reports
          </h2>

          <div className="overflow-x-auto">

            <table className="w-full text-xs">

              <thead>

                <tr className="text-slate-500 text-left">

                  <th className="p-2">
                    Type
                  </th>

                  <th className="p-2">
                    Period
                  </th>

                  <th className="p-2">
                    Generated By
                  </th>

                  <th className="p-2">
                    Download
                  </th>

                </tr>

              </thead>

              <tbody>

                {reports.map((report) => (

                  <tr
                    key={report.id}
                    className="border-t border-white/10"
                  >

                    <td className="p-2">
                      {report.type ||
                        "Report"}
                    </td>

                    <td className="p-2">
                      {String(
                        report.from || ""
                      ).slice(0, 10)}

                      {" → "}

                      {String(
                        report.to || ""
                      ).slice(0, 10)}
                    </td>

                    <td className="p-2 text-slate-400">
                      {report.by || "—"}
                    </td>

                    <td className="p-2">

                      <button
                        onClick={() =>
                          downloadReport(
                            report.id
                          )
                        }
                        disabled={
                          downloading ===
                          report.id
                        }
                        className="text-cyan-400 hover:text-cyan-300 hover:underline flex items-center gap-1 disabled:opacity-50"
                      >

                        <FileDown
                          size={13}
                        />

                        {downloading ===
                        report.id
                          ? "Downloading..."
                          : "CSV"}

                      </button>

                    </td>

                  </tr>

                ))}

                {!reports.length && (

                  <tr>

                    <td
                      colSpan={4}
                      className="p-5 text-slate-500 text-center"
                    >
                      No historical reports yet.
                    </td>

                  </tr>

                )}

              </tbody>

            </table>

          </div>

        </section>

      </div>
    </Shell>
  );
}