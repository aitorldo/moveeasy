import type { components } from "@/lib/api/schema";

type Quota = components["schemas"]["AnalysisQuotaResponse"];

const pad = (n: number) => String(n).padStart(2, "0");

/** "4 de octubre de 2026, 2:00 (hora local) · 00:00 UTC": la cuota se reinicia a medianoche UTC. */
export function formatReset(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "medianoche UTC";
  const local = new Intl.DateTimeFormat("es-ES", { dateStyle: "long", timeStyle: "short" }).format(date);
  return `${local} (hora local) · ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())} UTC`;
}

export function QuotaPanel({ quota }: { quota: Quota }) {
  const left = Math.max(0, quota.limit - quota.used);
  return (
    <section aria-labelledby="cuota-titulo" className="space-y-2 rounded border border-slate-300 bg-white p-4">
      <h2 id="cuota-titulo" className="font-semibold">
        Cuota diaria de análisis
      </h2>
      <p>
        <strong>
          {quota.used} de {quota.limit}
        </strong>{" "}
        análisis usados hoy. {left > 0 ? `Quedan ${left}.` : "Has agotado la cuota de hoy."}
      </p>
      <div
        role="progressbar"
        aria-label="Análisis usados hoy"
        aria-valuemin={0}
        aria-valuemax={quota.limit}
        aria-valuenow={Math.min(quota.used, quota.limit)}
        className="h-2 w-full overflow-hidden rounded bg-slate-200"
      >
        <div
          className={left > 0 ? "h-full bg-blue-800" : "h-full bg-red-800"}
          style={{ width: `${Math.min(100, (quota.used / Math.max(1, quota.limit)) * 100)}%` }}
        />
      </div>
      <p className="text-sm text-slate-700">Se renueva el {formatReset(quota.resets_at)}.</p>
    </section>
  );
}
