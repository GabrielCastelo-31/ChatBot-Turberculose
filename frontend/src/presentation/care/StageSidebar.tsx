import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Circle,
  ClipboardCheck,
  ClipboardPlus,
  FileCheck2,
  History,
  Info,
  Pencil,
  Pill,
  Tablets,
  UserRound,
} from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { EtapaMeta, Step, Visit } from "@/domain/models";

export function stageIconFor(code: string) {
  switch (code) {
    case "abertura":
      return ClipboardPlus;
    case "dados":
      return UserRound;
    case "diagnostico":
      return Activity;
    case "documentos":
      return FileCheck2;
    case "prescricao":
      return Pill;
    case "concomitantes":
      return Tablets;
    case "revisao":
      return ClipboardCheck;
    default:
      return Circle;
  }
}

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
  const ActiveStageIcon = stageIconFor(mode === "opening" ? "abertura" : activeStep);

  return (
    <aside className="sticky top-0 z-10 lg:top-4" aria-label="Menu de etapas do atendimento">
      <Card className="gap-0 py-0 shadow-sm lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto">
        <div className="flex items-center justify-between gap-3 px-4 py-3 lg:hidden">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
              <ActiveStageIcon className="size-4" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <p className="m-0 text-xs text-muted-foreground tabular-nums">
                {mode === "opening"
                  ? "Novo atendimento"
                  : `Etapa ${Math.max(activeIndex + 1, 1)} de ${steps.length}`}
              </p>
              <p className="m-0 truncate text-sm font-semibold text-foreground">
                {correction ? `Corrigindo · ${activeTitle}` : activeTitle}
              </p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            aria-expanded={mobileOpen}
            aria-controls="stage-sidebar-panel"
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? "Fechar" : `Etapas (${steps.length})`}
            {mobileOpen ? <ChevronUp data-icon="inline-end" /> : <ChevronDown data-icon="inline-end" />}
          </Button>
        </div>

        <div
          id="stage-sidebar-panel"
          className={`${mobileOpen ? "flex" : "hidden"} max-h-[70vh] flex-col gap-4 overflow-y-auto border-t p-4 lg:flex lg:max-h-none lg:border-t-0`}
        >
          <div className="flex flex-col gap-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="w-full justify-start"
              onClick={() => {
                setMobileOpen(false);
                onBackToList();
              }}
            >
              <ArrowLeft data-icon="inline-start" />
              Voltar aos atendimentos
            </Button>

            {visit ? (
              <div className="space-y-1.5">
                <p className="m-0 text-sm font-semibold leading-snug text-foreground">
                  {labelMap[visit.tipo] ?? visit.tipo}
                </p>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant="secondary">{labelMap[visit.situacao] ?? visit.situacao}</Badge>
                  {visit.esquema && <Badge variant="outline">{visit.esquema}</Badge>}
                </div>
                <p className="m-0 text-xs text-muted-foreground tabular-nums" title={visit.id}>
                  Registro {visit.id.slice(0, 8)}
                </p>
              </div>
            ) : (
              <div className="space-y-0.5">
                <p className="m-0 text-sm font-semibold text-foreground">Novo atendimento</p>
                <p className="m-0 text-xs text-muted-foreground">
                  Defina o percurso inicial para abrir as etapas
                </p>
              </div>
            )}
          </div>

          <Separator />

          {hasUnsavedChanges && (
            <Alert className="border-warning-border bg-warning-bg text-warning-fg">
              <AlertTriangle />
              <AlertDescription className="text-xs font-medium text-warning-fg">
                Alterações não salvas
              </AlertDescription>
            </Alert>
          )}

          {visit && correction && (
            <div className="flex flex-col gap-2 rounded-lg border bg-accent/60 p-3">
              <p className="m-0 text-xs font-medium text-muted-foreground">Revisando etapa anterior</p>
              <Button
                type="button"
                size="sm"
                className="w-full"
                onClick={() => handleSelect(visit.etapa)}
              >
                <ArrowLeft data-icon="inline-start" />
                Voltar para {labelMap[visit.etapa] ?? visit.etapa}
              </Button>
            </div>
          )}

          <nav aria-label="Etapas do atendimento" className="space-y-2">
            <p className="m-0 text-xs font-semibold text-muted-foreground">Etapas da conversa</p>
            <ol className="m-0 flex list-none flex-col gap-2 p-0">
              {mode === "opening" && (
                <li>
                  <Button
                    type="button"
                    className="h-auto min-h-12 w-full justify-start gap-3 px-3.5 py-2.5 text-left"
                    aria-current="step"
                    disabled
                  >
                    <ClipboardPlus className="size-4 shrink-0" aria-hidden="true" />
                    <span className="flex min-w-0 flex-1 flex-col items-start">
                      <span className="text-sm font-semibold leading-tight">
                        {labelMap.abertura ?? "Abertura"}
                      </span>
                      <span className="text-xs opacity-90">Atual</span>
                    </span>
                  </Button>
                </li>
              )}

              {etapas.map((etapa, index) => {
                const isCurrent = visit?.etapa === etapa.codigo;
                const isActive = mode === "visit" && activeStep === etapa.codigo;
                const isVisited = mode === "visit" && currentIndex > index;
                const isCorrectingThis = isActive && Boolean(correction);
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

                const Icon = stageIconFor(etapa.codigo);
                const variant = isCorrectingThis || isActive ? "default" : isVisited ? "outline" : "ghost";

                return (
                  <li key={etapa.codigo}>
                    <Button
                      type="button"
                      variant={variant}
                      className={`h-auto min-h-12 w-full justify-start gap-3 px-3.5 py-2.5 text-left whitespace-normal ${
                        isCorrectingThis
                          ? "bg-warning-fg text-white hover:bg-warning-fg/90"
                          : !isActive && !isVisited
                            ? "border border-border/60 bg-muted/40 hover:bg-accent"
                            : ""
                      }`}
                      aria-current={isActive ? "step" : undefined}
                      disabled={mode === "opening"}
                      onClick={() => handleSelect(etapa.codigo)}
                    >
                      <Icon className="size-4 shrink-0" aria-hidden="true" />
                      <span className="flex min-w-0 flex-1 flex-col items-start">
                        <span className="text-sm font-medium leading-tight tabular-nums">
                          {index + 1}. {etapa.rotulo}
                        </span>
                        <span
                          className={`text-xs ${
                            isActive || isCorrectingThis ? "opacity-90" : "text-muted-foreground"
                          }`}
                        >
                          {stateLabel}
                        </span>
                      </span>
                      {isCorrectingThis ? (
                        <Pencil className="size-3.5 shrink-0 opacity-90" aria-hidden="true" />
                      ) : isVisited ? (
                        <Check className="size-4 shrink-0 text-primary" aria-hidden="true" />
                      ) : mode === "visit" && !isActive ? (
                        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                      ) : null}
                    </Button>
                  </li>
                );
              })}
            </ol>
          </nav>

          {visit && (
            <>
              <Separator />
              <div className="flex flex-col gap-2">
                <p className="m-0 text-xs font-semibold text-muted-foreground">Situação da revisão</p>
                <div className="flex flex-col gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className={`w-full justify-start tabular-nums ${
                      visit.revisao.pendencias.length
                        ? "border-warning-border bg-warning-bg text-warning-fg hover:bg-warning-bg/80 hover:text-warning-fg"
                        : "border-success-border bg-success-bg text-success-fg hover:bg-success-bg/80 hover:text-success-fg"
                    }`}
                    onClick={() => reviewStep && handleSelect(reviewStep)}
                  >
                    {visit.revisao.pendencias.length ? (
                      <AlertTriangle data-icon="inline-start" />
                    ) : (
                      <CheckCircle2 data-icon="inline-start" />
                    )}
                    {visit.revisao.pendencias.length} pendência(s)
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="w-full justify-start border-info-border bg-info-bg text-info-fg tabular-nums hover:bg-info-bg/80 hover:text-info-fg"
                    onClick={() => reviewStep && handleSelect(reviewStep)}
                  >
                    <Info data-icon="inline-start" />
                    {visit.revisao.limitacoes.length} limitação(ões)
                  </Button>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="w-full justify-start"
                  onClick={() => {
                    setMobileOpen(false);
                    onOpenHistory();
                  }}
                >
                  <History data-icon="inline-start" />
                  Histórico de correções
                </Button>
              </div>
            </>
          )}
        </div>
      </Card>
    </aside>
  );
}
