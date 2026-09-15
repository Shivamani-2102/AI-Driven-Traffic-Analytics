"use client";

import { useEffect, useState } from "react";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import { FileDown, FilePlus2 } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";

export default function Reports() {
  const { can } = useAuth();

  const [reports, setReports] = useState<any[]>([]);
  const [type, setType] = useState("Traffic Report");

  const [from, setFrom] = useState(
    new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10)
  );

  const [to, setTo] = useState(
    new Date().toISOString().slice(0, 10)
  );

  const [msg, setMsg] = useState("");
  const [downloading, setDownloading] = useState<number | null>(null);

  // ---------------------------------------------------------
  // LOAD REPORTS
  // ---------------------------------------------------------

  const load = async () => {
    if (!can("reports")) return;

    try {
      const response = await api.get("/api/reports");
      setReports(response.data);
    } catch (error: any) {
      console.error("Failed to load reports:", error);

      setMsg(
        error.response?.data?.detail ||
          "Failed to load reports."
      );
    }
  };

  useEffect(() => {
    load();
  }, []);

  // ---------------------------------------------------------
  // GENERATE REPORT
  // ---------------------------------------------------------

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
        `Report generated successfully: ${data.file}`
      );

      await load();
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

  // ---------------------------------------------------------
  // AUTHENTICATED CSV DOWNLOAD
  // ---------------------------------------------------------

  const downloadReport = async (reportId: number) => {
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

      let errorMessage =
        "Failed to download report.";

      try {
        if (
          error.response?.data instanceof Blob
        ) {
          const text =
            await error.response.data.text();

          try {
            const json =
              JSON.parse(text);

            errorMessage =
              json.detail ||
              errorMessage;
          } catch {
            if (text) {
              errorMessage = text;
            }
          }
        } else {
          errorMessage =
            error.response?.data?.detail ||
            errorMessage;
        }
      } catch {
        // Keep default error message
      }

      setMsg(errorMessage);
    } finally {
      setDownloading(null);
    }
  };

  // ---------------------------------------------------------
  // UI
  // ---------------------------------------------------------

  return (
    <Shell>

      <h1 className="text-lg font-bold mb-4">
        Reports
      </h1>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">

        {/* ================================================= */}
        {/* GENERATE REPORT */}
        {/* ================================================= */}

        <section className="glass p-4 space-y-3">

          <h2 className="text-sm font-semibold text-cyan-300">
            Generate Report
          </h2>

          <select
            value={type}
            onChange={(e) =>
              setType(e.target.value)
            }
            className="w-full glass bg-transparent p-2 text-sm rounded-lg"
          >
            <option>
              Traffic Report
            </option>

            <option>
              Violation Report
            </option>
          </select>

          {/* DATE RANGE */}

          <div className="grid grid-cols-2 gap-2 text-xs">

            <label>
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

            <label>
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

          </div>

          {/* GENERATE */}

          <button
            onClick={generate}
            className="flex items-center gap-2 w-full justify-center py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-sm font-semibold"
          >
            <FilePlus2 size={15} />

            Generate CSV
          </button>

          {/* MESSAGE */}

          {msg && (
            <p className="text-xs text-amber-400 break-all">
              {msg}
            </p>
          )}

          <p className="text-[11px] text-slate-500">
            Requires ADMIN or ANALYST role.
          </p>

        </section>


        {/* ================================================= */}
        {/* GENERATED REPORTS */}
        {/* ================================================= */}

        <section className="glass p-4 lg:col-span-2">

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

                  <th>
                    Period
                  </th>

                  <th>
                    Generated By
                  </th>

                  <th>
                    Download
                  </th>

                </tr>

              </thead>

              <tbody>

                {reports.map((r) => (

                  <tr
                    key={r.id}
                    className="border-t border-white/10"
                  >

                    <td className="p-2">
                      {r.type}
                    </td>

                    <td>
                      {String(r.from).slice(0, 10)}
                      {" → "}
                      {String(r.to).slice(0, 10)}
                    </td>

                    <td className="text-slate-400">
                      {r.by}
                    </td>

                    <td>

                      <button
                        onClick={() =>
                          downloadReport(r.id)
                        }
                        disabled={
                          downloading === r.id
                        }
                        className="text-cyan-400 hover:text-cyan-300 hover:underline flex items-center gap-1 disabled:opacity-50"
                      >

                        <FileDown size={13} />

                        {downloading === r.id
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
                      className="p-4 text-slate-500 text-center"
                    >
                      No reports yet.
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