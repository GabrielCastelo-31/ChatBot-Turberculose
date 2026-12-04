import React, { useEffect, useState } from "react";
import { EtapaMeta, Step, Visit } from "./types";
import { btnCompact, btnPrimary } from "./ui";

type SidebarProps = {
  mode: "opening" | "visit";
  visit: Visit | null;
  etapas: EtapaMeta[];
  activeStep: Step;
  correction: Step | undefined;
  hasUnsavedChanges: boolean;
  labelMap: Record<string, string>;
  onSelectStep: (target: Step) => void;
  onBackToList: () => void;
  onOpenHistory: () => void;
};

export function StageSidebar({
  mode,
  visit,
  etapas,
  activeStep,
  correction,
  hasUnsavedChanges,
  labelMap,
  onSelectStep,
  onBackToList,
  onOpenHistory,
}: SidebarProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const steps = etapas.map((e) => e.codigo);
  const currentIndex = visit ? steps.indexOf(visit.etapa) : -1;
  const activeIndex = mode === "opening" ? 0 : steps.indexOf(activeStep);
  const reviewStep = steps[steps.length - 1];

  useEffect(() => {
    if (!mobileOpen) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setMobileOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  function handleSelect(target: Step) {
    setMobileOpen(false);
    onSelectStep(target);
  }

  const activeTitle =
    mode === "opening"
      ? (labelMap.abertura ?? "Abertura")
      : (labelMap[activeStep] ?? activeStep);

  return (
    <aside
      className="sticky top-0 z-10 rounded-xl border border-border bg-surface shadow-[0_8px_24px_rgba(23,56,74,0.04)] lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto lg:rounded-2xl"
      aria-label="Menu de etapas do atendimento"
    >
      <div className="flex items-center justify-between gap-3 px-3.5 py-2.5 lg:hidden">
        <div className="min-w-0">
          <small className="block text-xs text-muted-foreground">
            {mode === "opening"
              ? "Novo atendimento"
              : `Etapa ${Math.max(activeIndex + 1, 1)} de ${steps.length}`}
          </small>
          <strong className="block break-words text-sm">
            {correction ? `Corrigindo · ${activeTitle}` : activeTitle}
          </strong>
        </div>
        <button
          type="button"
          className={`${btnCompact} shrink-0`}
          aria-expanded={mobileOpen}
          aria-controls="stage-sidebar-panel"
          onClick={() => setMobileOpen((prev) => !prev)}
        >
          {mobileOpen ? "Fechar etapas" : `Etapas (${steps.length})`}
        </button>
      </div>

      <div
        id="stage-sidebar-panel"
        className={`${mobileOpen ? "flex" : "hidden"} max-h-[70vh] flex-col gap-3.5 overflow-y-auto border-t border-[#e4ebed] p-4 lg:flex lg:max-h-none lg:border-t-0`}
      >
        <div className="flex flex-col gap-2.5 border-b border-[#e4ebed] pb-3">
          <button
            type="button"
            className={`${btnCompact} self-start`}
            onClick={() => {
              setMobileOpen(false);
              onBackToList();
            }}
          >
            ← Atendimentos
          </button>
          {visit ? (
            <div>
              <strong className="block text-sm">
                {labelMap[visit.tipo] ?? visit.tipo} · {labelMap[visit.situacao] ?? visit.situacao}
              </strong>
              {visit.esquema && (
                <span className="mt-1 inline-block rounded-full bg-primary-soft px-2 py-0.5 text-xs font-bold text-primary">
                  {visit.esquema}
                </span>
              )}
              <small className="mt-1 block text-xs text-muted-foreground" title={visit.id}>
                Registro {visit.id.slice(0, 8)}…
              </small>
            </div>
          ) : (
            <div>
              <strong className="block text-sm">Novo atendimento</strong>
              <small className="mt-0.5 block text-xs text-muted-foreground">
                Defina o percurso inicial para abrir as etapas
              </small>
            </div>
          )}
        </div>

        {hasUnsavedChanges && (
          <div
            className="rounded-lg border border-[#e7c28e] bg-warning-bg px-2.5 py-2 text-xs font-bold text-warning-fg"
            role="status"
          >
            ● Alterações não salvas
          </div>
        )}

        {visit && correction && (
          <div className="flex flex-col gap-2 rounded-xl border border-[#b8d5d7] bg-[#edf6f6] p-2.5">
            <small className="font-bold text-muted-foreground">Revisando etapa anterior</small>
            <button
              type="button"
              className={`${btnPrimary} min-h-[2.3rem] w-full text-sm`}
              onClick={() => handleSelect(visit.etapa)}
            >
              Voltar para {labelMap[visit.etapa] ?? visit.etapa}
            </button>
          </div>
        )}

        <nav aria-label="Etapas do atendimento">
          <p className="m-0 mb-2 text-xs font-extrabold uppercase tracking-wider text-muted-foreground">
            Etapas da conversa
          </p>
          <ol className="m-0 flex list-none flex-col gap-1.5 p-0">
            {mode === "opening" && (
              <li>
                <button
                  type="button"
                  className="flex min-h-[2.8rem] w-full items-start gap-2.5 rounded-[0.65rem] border border-primary bg-primary px-3 py-2 text-left font-semibold text-white disabled:opacity-90"
                  aria-current="step"
                  disabled
                >
                  <span className="w-5 shrink-0 text-center text-sm leading-5" aria-hidden="true">
                    ●
                  </span>
                  <span className="flex min-w-0 flex-col">
                    <strong className="text-sm leading-tight">{labelMap.abertura ?? "Abertura"}</strong>
                    <small className="text-xs font-semibold text-[#e6f5f5]">Atual</small>
                  </span>
                </button>
              </li>
            )}
            {etapas.map((etapa, index) => {
              const isCurrent = visit?.etapa === etapa.codigo;
              const isActive = mode === "visit" && activeStep === etapa.codigo;
              const isVisited = mode === "visit" && currentIndex > index;
              const isCorrectingThis = isActive && Boolean(correction);
              const icon = isCorrectingThis ? "✎" : isCurrent ? "●" : isVisited ? "✓" : "○";
              const stateLabel =
                mode === "opening"
                  ? "Aguardando abertura"
                  : isCorrectingThis
                    ? "Corrigindo"
                    : isCurrent
                      ? "Etapa atual"
                      : isVisited
                        ? "Visitada · voltar"
                        : "Avançar";

              const itemStateCls = isCorrectingThis
                ? "border-[#8c4d08] bg-[#8c4d08] text-white"
                : isActive
                  ? "border-primary bg-primary text-white"
                  : isVisited
                    ? "border-[#c2dad8] bg-surface text-foreground hover:enabled:border-primary hover:enabled:bg-[#e9f3f4]"
                    : "border-[#dce7e9] bg-surface-soft text-foreground hover:enabled:border-primary hover:enabled:bg-[#e9f3f4]";

              const subTextCls = isActive || isCorrectingThis ? "text-[#e6f5f5]" : "text-muted-foreground";

              return (
                <li key={etapa.codigo}>
                  <button
                    type="button"
                    className={`flex min-h-[2.8rem] w-full cursor-pointer items-start gap-2.5 rounded-[0.65rem] border px-3 py-2 text-left font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${itemStateCls}`}
                    aria-current={isActive ? "step" : undefined}
                    disabled={mode === "opening"}
                    onClick={() => handleSelect(etapa.codigo)}
                  >
                    <span className="w-5 shrink-0 text-center text-sm leading-5" aria-hidden="true">
                      {icon}
                    </span>
                    <span className="flex min-w-0 flex-col">
                      <strong className="text-sm leading-tight">
                        {index + 1}. {etapa.rotulo}
                      </strong>
                      <small className={`text-xs font-semibold ${subTextCls}`}>{stateLabel}</small>
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>

        {visit && (
          <div className="flex flex-col gap-2 border-t border-[#e4ebed] pt-3">
            <p className="m-0 text-xs font-extrabold uppercase tracking-wider text-muted-foreground">
              Situação da revisão
            </p>
            <div className="flex flex-col gap-1.5">
              <button
                type="button"
                className={`min-h-[2.3rem] w-full cursor-pointer rounded-lg border px-2.5 py-1.5 text-left text-xs font-bold transition-colors ${
                  visit.revisao.pendencias.length
                    ? "border-[#dfb982] bg-warning-bg text-warning-fg hover:bg-[#fcebd2]"
                    : "border-success-border bg-success-bg text-success-fg hover:bg-[#d8ede0]"
                }`}
                onClick={() => reviewStep && handleSelect(reviewStep)}
              >
                <span>{visit.revisao.pendencias.length ? "!" : "✓"}</span>{" "}
                {visit.revisao.pendencias.length} pendência(s)
              </button>
              <button
                type="button"
                className="min-h-[2.3rem] w-full cursor-pointer rounded-lg border border-[#bfd5e3] bg-[#edf4f8] px-2.5 py-1.5 text-left text-xs font-bold text-[#193b52] transition-colors hover:bg-[#dfecf4]"
                onClick={() => reviewStep && handleSelect(reviewStep)}
              >
                <span>i</span> {visit.revisao.limitacoes.length} limitação(ões)
              </button>
            </div>
            <button
              type="button"
              className={`${btnCompact} w-full`}
              onClick={() => {
                setMobileOpen(false);
                onOpenHistory();
              }}
            >
              Histórico de correções
            </button>
          </div>
        )}
      </div>
    </aside>
  );
}
