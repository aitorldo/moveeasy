import { Icon } from "@/components/ui/icons";
import { messageFor } from "@/lib/api/errors";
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
  if (quota.limit === 0) {
    // Límite efectivo 0 (modo emergencia o bloqueo individual): no es una cuota agotada
    return (
      <section aria-labelledby="cuota-titulo" className="space-y-2 rounded-[18px] border border-slate-200 bg-white p-5 shadow-sm">
        <h2 id="cuota-titulo" className="font-semibold">
          Cuota diaria de análisis
        </h2>
        <p>{messageFor("ANALYSIS_NOT_ENABLED")}.</p>
      </section>
    );
  }
  return (
    <section aria-labelledby="cuota-titulo" className="space-y-2 rounded-[18px] border border-slate-200 bg-white p-5 shadow-sm">
      <h2 id="cuota-titulo" className="flex items-center gap-2 font-extrabold text-blue-950">
        <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-100 text-blue-900">
          <Icon name="camera" className="h-[18px] w-[18px]" />
        </span>
        Cuota diaria de análisis
      </h2>
      <p>
        <strong>
          {quota.used} de {quota.limit}
        </strong>{" "}
        análisis usados hoy. {left > 0 ? `Quedan ${left}.` : "Has agotado la cuota de hoy."}
      </p>
      {/* <progress> nativo: sin estilos en línea (la CSP de pro no los admite) */}
      <progress
        aria-label="Análisis usados hoy"
        max={Math.max(1, quota.limit)}
        value={Math.min(quota.used, quota.limit)}
        className={`h-2 w-full ${left > 0 ? "accent-blue-800" : "accent-red-800"}`}
      />
      <p className="text-sm text-slate-700">Se renueva el {formatReset(quota.resets_at)}.</p>
    </section>
  );
}
