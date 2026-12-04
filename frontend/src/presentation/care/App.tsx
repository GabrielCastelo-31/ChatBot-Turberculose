import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  ClipboardCheck,
  ClipboardList,
  History,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Stethoscope,
  Trash2,
  UserRound,
  X,
} from "lucide-react";
import { api, ApiError } from "@/adapters/http/client";
import { dismissErrorToast, notifyError } from "@/adapters/notifications/toast";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  ChecklistItem,
  CorrectionEvent,
  EtapaMeta,
  Kind,
  labels as baseLabels,
  Med,
  medicationLabels,
  RoteiroOpening,
  StageContext,
  Step,
  Summary,
  Visit,
} from "@/domain/models";
import {
  buildLocalDiff,
  DiffRow,
  formatDiffEntries,
  NavigationDestination,
  planStepNavigation,
  summarizeStepAnswer,
} from "@/domain/navigation";
import { ConcomitantForm, ConcomitantReview, DiagnosisForm, diagnosisSummary } from "./ClinicalFields";
import { Field, PrescriptionForm } from "./PrescriptionFields";
import { stageIconFor, StageSidebar } from "./StageSidebar";

const OPENING_PROMPT = "Qual é o tipo de cuidado e a situação informada do tratamento?";
const situations = ["inicio", "curso", "concluido"];

type PendingNavigation =
  | { type: "list" }
  | { type: "step"; target: Step; destination: NavigationDestination };

function DiffTable({ rows }: { rows: DiffRow[] }) {
  if (!rows.length) {
    return <p className="text-sm text-muted-foreground">Nenhuma alteração nos campos desta etapa.</p>;
  }
  return (
    <div className="rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Campo</TableHead>
            <TableHead>Antes</TableHead>
            <TableHead>Depois</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={`${row.campo}-${row.antes}-${row.depois}`}>
              <TableCell className="align-top font-medium whitespace-normal break-words">{row.campo}</TableCell>
              <TableCell className="align-top whitespace-normal break-words bg-destructive/5 text-destructive">
                {row.antes}
              </TableCell>
              <TableCell className="align-top whitespace-normal break-words bg-success-bg text-success-fg">
                {row.depois}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function Review({
  v,
  etapas,
  checklist,
  labelMap,
}: {
  v: Visit;
  etapas: EtapaMeta[];
  checklist: ChecklistItem[];
  labelMap: Record<string, string>;
}) {
  const p = v.prescricao;
  return (
    <div className="space-y-4 text-sm">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{labelMap[v.tipo] ?? v.tipo}</span>
          <Badge variant="secondary">{labelMap[v.situacao] ?? v.situacao}</Badge>
          {v.esquema && <Badge variant="outline">{v.esquema}</Badge>}
        </div>
        <p className="m-0 text-muted-foreground tabular-nums">
          Idade: {v.idade ?? "Não informada"} · Peso (kg): {v.peso ?? "Não informado"}
        </p>
      </div>

      <Separator />

      <div className="space-y-1">
        <h3 className="m-0 text-sm font-semibold">Documentos</h3>
        {checklist.map((item) => (
          <p key={item.codigo} className="m-0 text-foreground">
            <span className="text-muted-foreground">{item.rotulo}:</span>{" "}
            {labelMap[v.documentos[item.codigo]] ?? v.documentos[item.codigo]}
          </p>
        ))}
      </div>

      <Separator />

      <div className="space-y-2">
        <h3 className="m-0 text-sm font-semibold">Prescrição</h3>
        <p className="m-0 text-muted-foreground tabular-nums">
          Prescritor: {p.prescritor || "Não informado"} · Emissão: {p.emissao || "Não informada"} · Vias:{" "}
          {p.vias ?? "Não informadas"} · Validade: {labelMap[p.validade_profissional] ?? p.validade_profissional}
        </p>
        {p.medicamentos.map((m, i) => (
          <details key={i} open className="rounded-lg border bg-muted/30 p-3">
            <summary className="cursor-pointer font-semibold">
              Medicamento {i + 1} — {m.nome || "Nome não informado"}
            </summary>
            <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-[12rem_1fr]">
              {(Object.keys(medicationLabels) as (keyof Med)[]).map((k) => (
                <React.Fragment key={k}>
                  <dt className="font-medium text-muted-foreground">{medicationLabels[k]}</dt>
                  <dd className="m-0 tabular-nums">{m[k] || "Não informado"}</dd>
                </React.Fragment>
              ))}
            </dl>
          </details>
        ))}
      </div>

      {etapas.some((step) => step.campos.includes("diagnostico")) && (
        <>
          <Separator />
          <div className="space-y-1.5">
            <h3 className="m-0 text-sm font-semibold">Diagnóstico e fase</h3>
            <p className="m-0">{diagnosisSummary(v.tipo, v.diagnostico, v.opcoes.diagnostico_meta, labelMap)}</p>
            {v.opcoes.perfil_revisao && (
              <Badge variant="secondary">
                {labelMap[v.opcoes.perfil_revisao] ?? v.opcoes.perfil_revisao}
              </Badge>
            )}
          </div>
        </>
      )}

      {etapas.some((step) => step.campos.includes("concomitantes")) && (
        <>
          <Separator />
          <div className="space-y-1.5">
            <h3 className="m-0 text-sm font-semibold">Concomitantes</h3>
            <ConcomitantReview value={v.concomitantes} labelMap={labelMap} />
          </div>
        </>
      )}

      {(["pendencias", "limitacoes"] as const).map((k) => (
        <React.Fragment key={k}>
          <Separator />
          <section className="space-y-1.5">
            <h3 className="m-0 text-sm font-semibold tabular-nums">
              {k === "pendencias"
                ? `Pendências (${v.revisao.pendencias.length})`
                : `Limitações (${v.revisao.limitacoes.length})`}
            </h3>
            {v.revisao[k].length ? (
              <ul className="m-0 list-disc space-y-1 pl-5">
                {v.revisao[k].map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            ) : (
              <p className="m-0 whitespace-pre-line text-muted-foreground">
                {k === "pendencias" ? "Nenhuma pendência registrada." : "Nenhuma limitação adicional registrada."}
              </p>
            )}
          </section>
        </React.Fragment>
      ))}
    </div>
  );
}

async function loadList() {
  return Promise.all([api<Summary[]>("atendimentos"), api<RoteiroOpening>("roteiro")]);
}

function visitChanges(visit: Visit, saved: Visit, fields: string[]) {
  const payload: Record<string, unknown> = {};
  for (const field of fields as (keyof Visit)[]) {
    if (field === "documentos" || field === "prescricao") {
      const current = visit[field];
      const previous = saved[field];
      const changes = Object.fromEntries(
        Object.entries(current).filter(
          ([key, value]) => JSON.stringify(value) !== JSON.stringify(previous[key as keyof typeof previous]),
        ),
      );
      if (Object.keys(changes).length) payload[field] = changes;
    } else if (JSON.stringify(visit[field]) !== JSON.stringify(saved[field])) {
      if (field === "concomitantes") {
        payload[field] = {
          ...visit.concomitantes,
          itens: visit.concomitantes.itens.map((item) => ({
            categoria: item.categoria,
            entrada_original: item.entrada_original,
            concentracao: item.concentracao,
            quantidade_por_tomada: item.quantidade_por_tomada ?? "",
            unidade_tomada: item.unidade_tomada ?? "",
            horarios: item.horarios,
            frequencia: item.frequencia,
            texto_frequencia: item.texto_frequencia,
            confirmada: item.confirmada,
          })),
        };
      } else {
        payload[field] = visit[field];
      }
    }
  }
  return payload;
}

export function App({ expired }: { expired: () => void }) {
  const [screen, setScreen] = useState<"list" | "opening" | "visit">("list");
  const [records, setRecords] = useState<Summary[]>([]);
  const [roteiro, setRoteiro] = useState<RoteiroOpening | null>(null);
  const [roteiroCache, setRoteiroCache] = useState<Record<string, RoteiroOpening>>({});
  const [kind, setKind] = useState("");
  const [situation, setSituation] = useState("");
  const [regimen, setRegimen] = useState("");
  const [visit, setVisit] = useState<Visit | null>(null);
  const [saved, setSaved] = useState<Visit | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const retry = useRef<() => Promise<void>>(async () => {});
  const [correction, setCorrection] = useState<Step>();
  const [correctionContext, setCorrectionContext] = useState<StageContext | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [history, setHistory] = useState<CorrectionEvent[] | null>(null);
  const [stale, setStale] = useState(false);
  const [pendingNav, setPendingNav] = useState<PendingNavigation | null>(null);

  const expiredRef = useRef(expired);
  useEffect(() => {
    expiredRef.current = expired;
  }, [expired]);

  useEffect(() => {
    let active = true;
    setBusy(true);
    loadList()
      .then(([items, options]) => {
        if (!active) return;
        setRecords(items);
        setRoteiro(options);
        setRoteiroCache((prev) => ({ ...prev, [options.codigo]: options }));
      })
      .catch((failure: Error) => {
        if (!active) return;
        if (failure instanceof ApiError && failure.status === 401) expiredRef.current();
        else notifyError(failure.message);
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const heading = useRef<HTMLHeadingElement>(null);
  const activeStep = screen === "opening" ? "abertura" : (correction ?? visit?.etapa ?? "");

  useEffect(() => {
    heading.current?.focus();
  }, [screen, activeStep]);

  async function run(task: () => Promise<void>) {
    dismissErrorToast();
    setBusy(true);
    retry.current = task;
    try {
      await task();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        expired();
        return;
      }
      const isStale = e instanceof ApiError && e.status === 409;
      setStale(isStale);
      setMessage("");
      const errorMessage = e instanceof Error ? e.message : "Falha ao acessar o atendimento.";
      notifyError(errorMessage, {
        label: isStale ? "Recarregar atendimento" : "Tentar novamente",
        onClick: () =>
          void run(
            isStale && visit
              ? async () => showVisit(await api<Visit>("atendimentos/" + visit.id), "Atendimento recarregado")
              : retry.current,
          ),
      });
    } finally {
      setBusy(false);
    }
  }

  async function ensureRoteiro(code: string) {
    if (roteiroCache[code]) return;
    const loaded = await api<RoteiroOpening>("roteiro/" + encodeURIComponent(code));
    setRoteiroCache((prev) => ({ ...prev, [loaded.codigo]: loaded }));
  }

  async function list() {
    const [items, options] = await loadList();
    setCorrection(undefined);
    setCorrectionContext(null);
    setConfirming(false);
    setHistory(null);
    setPendingNav(null);
    setStale(false);
    setRoteiro(options);
    setRoteiroCache((prev) => ({ ...prev, [options.codigo]: options }));
    setRecords(items);
    setVisit(null);
    setSaved(null);
    setScreen("list");
    setMessage("");
  }

  function show(v: Visit, msg: string) {
    setCorrection(undefined);
    setCorrectionContext(null);
    setConfirming(false);
    setHistory(null);
    setPendingNav(null);
    setStale(false);
    setVisit(v);
    setSaved(v);
    setScreen("visit");
    setMessage(msg);
  }

  async function showVisit(v: Visit, msg: string) {
    await ensureRoteiro(v.roteiro);
    show(v, msg);
  }

  async function openCorrection(target: Step, visitId?: string) {
    const id = visitId ?? visit?.id;
    if (!id) return;
    const ctx = await api<StageContext>(`atendimentos/${id}/etapas/${encodeURIComponent(target)}`);
    setCorrectionContext(ctx);
    setCorrection(target);
    setConfirming(false);
    setPendingNav(null);
    dismissErrorToast();
    setMessage("");
  }

  function edit(value: Partial<Visit>) {
    dismissErrorToast();
    setPendingNav(null);
    if (visit) setVisit({ ...visit, ...value });
    setMessage("Alterações não salvas");
  }

  async function save(target: Step, includeChanges = true) {
    if (!visit || !saved) return;
    const payload = {
      etapa: target,
      revisao_registro: saved.revisao_registro,
      ...(includeChanges ? visitChanges(visit, saved, saved.campos) : {}),
    };
    const updated = await api<Visit>("atendimentos/" + visit.id, "PATCH", payload);
    await showVisit(updated, "Atendimento salvo");
    return updated;
  }

  async function saveCorrection() {
    if (!visit || !saved || !correction) return;
    const answers = visitChanges(visit, saved, activeFields);
    if (!Object.keys(answers).length) {
      show(saved, "Nenhuma alteração para corrigir.");
      return;
    }
    await showVisit(
      await api<Visit>("atendimentos/" + visit.id + "/correcoes", "POST", {
        etapa: correction,
        revisao_registro: saved.revisao_registro,
        respostas: answers,
      }),
      "Correção confirmada. Revisão atualizada.",
    );
  }

  async function openHistory() {
    if (!visit) return;
    await run(async () => {
      setHistory(await api<CorrectionEvent[]>("atendimentos/" + visit.id + "/correcoes"));
    });
  }

  const currentRoteiro = (visit ? roteiroCache[visit.roteiro] : null) ?? roteiro;
  const activeEtapas = currentRoteiro?.etapas ?? (visit ? [visit.etapa_atual] : []);
  const steps = activeEtapas.map((e) => e.codigo);
  const catalog = roteiro?.esquemas ?? {};
  const activeOptions = correction ? (correctionContext?.opcoes ?? {}) : (visit?.opcoes ?? {});
  const activeChecklist = activeOptions.checklist ?? currentRoteiro?.checklist ?? [];
  const activeFields = correction
    ? (correctionContext?.campos ?? activeEtapas.find((e) => e.codigo === correction)?.campos ?? [])
    : (visit?.campos ?? []);
  const checklistLabels = Object.fromEntries(
    (currentRoteiro?.checklist ?? activeChecklist).map((i) => [i.codigo, i.rotulo]),
  );
  const labelMap: Record<string, string> = {
    ...baseLabels,
    ...checklistLabels,
    ...(currentRoteiro?.rotulos ?? {}),
  };

  const promptFor = (code: string) =>
    code === "abertura"
      ? OPENING_PROMPT
      : correction && correctionContext?.etapa === code
        ? correctionContext.etapa_atual.descricao
        : visit?.etapa_atual.codigo === code
          ? visit.etapa_atual.descricao
          : (activeEtapas.find((e) => e.codigo === code)?.descricao ?? "");

  const step = visit?.etapa;
  const stepIndex = step ? steps.indexOf(step) : -1;
  const isLastStep = step !== undefined && stepIndex === steps.length - 1;
  const hasField = (name: string) => activeFields.includes(name);
  const isFlow = screen === "opening" || screen === "visit";
  const hasUnsavedChanges = Boolean(visit && saved && JSON.stringify(visit) !== JSON.stringify(saved));
  const localDiff = visit && saved && correction ? buildLocalDiff(visit, saved, activeFields, labelMap) : [];
  const ActiveStageIcon = stageIconFor(activeStep);

  function handleSelectStep(target: Step) {
    if (!visit || !saved) return;
    const intent = planStepNavigation({
      steps,
      currentStep: saved.etapa,
      activeStep,
      targetStep: target,
      hasUnsavedChanges,
    });
    if (intent.kind === "noop") return;
    if (intent.kind === "prompt-unsaved") {
      setPendingNav({ type: "step", target: intent.target, destination: intent.destination });
      return;
    }
    if (intent.kind === "focus-current") {
      setCorrection(undefined);
      setCorrectionContext(null);
      setConfirming(false);
      setPendingNav(null);
      dismissErrorToast();
      setMessage("");
      return;
    }
    if (intent.kind === "correct") {
      void run(() => openCorrection(intent.target));
      return;
    }
    void run(async () => {
      await save(intent.target, false);
    });
  }

  function handleBackToList() {
    if (hasUnsavedChanges) {
      setPendingNav({ type: "list" });
      return;
    }
    void run(list);
  }

  function discardAndProceed() {
    if (!pendingNav) return;
    const nav = pendingNav;
    setPendingNav(null);
    setConfirming(false);
    dismissErrorToast();
    if (saved) setVisit(saved);
    if (nav.type === "list") {
      void run(list);
      return;
    }
    if (nav.destination === "current") {
      setCorrection(undefined);
      setCorrectionContext(null);
      setMessage("Alterações descartadas.");
    } else if (nav.destination === "correct") {
      void run(async () => {
        await openCorrection(nav.target);
        setMessage("Alterações descartadas.");
      });
    } else {
      void run(async () => {
        await save(nav.target, false);
      });
    }
  }

  function saveAndProceed() {
    if (!pendingNav || !visit) return;
    const nav = pendingNav;
    setPendingNav(null);
    if (correction) {
      setConfirming(true);
      return;
    }
    if (nav.type === "list") {
      void run(async () => {
        await save(visit.etapa, true);
        await list();
      });
      return;
    }
    if (nav.destination === "advance") {
      void run(async () => {
        await save(nav.target, true);
      });
    } else if (nav.destination === "correct") {
      void run(async () => {
        const updated = await save(visit.etapa, true);
        await openCorrection(nav.target, updated?.id);
      });
    }
  }

  return (
    <>
      <header className="border-b bg-card px-4 py-3">
        <div className="mx-auto flex max-w-[1240px] items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span
              className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary text-primary-foreground"
              aria-hidden="true"
            >
              <Stethoscope className="size-5" />
            </span>
            <div>
              <p className="m-0 text-sm font-semibold tracking-tight text-foreground">Assistente farmacêutico</p>
              <p className="m-0 text-xs text-muted-foreground">Apoio ao cuidado em TB e ILTB</p>
            </div>
          </div>
        </div>
      </header>

      <main
        id="main"
        className={`mx-auto px-3 pt-4 pb-12 sm:px-4 ${isFlow ? "max-w-[1240px]" : "max-w-[980px]"}`}
      >
        <Alert className="mb-4 border-warning-border bg-warning-bg text-warning-fg">
          <AlertTriangle />
          <AlertDescription className="text-warning-fg">
            <strong className="font-semibold">Registre apenas as informações necessárias ao cuidado.</strong> A revisão
            clínica e a decisão de dispensação cabem ao farmacêutico.
          </AlertDescription>
        </Alert>

        {screen === "list" && (
          <Card aria-busy={busy || undefined}>
            <CardHeader className="border-b">
              <CardTitle>
                <h1 className="m-0 text-xl font-semibold tracking-tight">Conversa do atendimento</h1>
              </CardTitle>
              <CardDescription>Abra um novo registro ou retome um atendimento da unidade.</CardDescription>
              {(busy || message) && (
                <CardAction>
                  <Badge variant="secondary" role="status">
                    {busy ? "Aguarde…" : message}
                  </Badge>
                </CardAction>
              )}
            </CardHeader>

            <CardContent>
              <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
                <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                  <h2 ref={heading} tabIndex={-1} className="m-0 flex items-center gap-2 text-base font-semibold">
                    <ClipboardList className="size-4 text-primary" aria-hidden="true" />
                    Atendimentos
                  </h2>
                  <div className="flex flex-wrap gap-2">
                    <Button type="button" variant="outline" onClick={() => void run(list)}>
                      <RefreshCw data-icon="inline-start" />
                      Atualizar lista
                    </Button>
                    <Button
                      type="button"
                      onClick={() => {
                        setKind("");
                        setSituation("");
                        setRegimen("");
                        setScreen("opening");
                        dismissErrorToast();
                      }}
                    >
                      <Plus data-icon="inline-start" />
                      Novo atendimento
                    </Button>
                  </div>
                </div>

                <Separator />

                <div className="divide-y">
                  {!records.length && (
                    <p className="py-6 text-center text-sm text-muted-foreground">Nenhum atendimento salvo.</p>
                  )}
                  {records.map((r) => (
                    <div
                      className="flex flex-col items-start justify-between gap-3 py-4 sm:flex-row sm:items-center"
                      key={r.id}
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-foreground">{r.rotulo_percurso}</span>
                          <Badge variant="secondary">{labelMap[r.situacao] ?? r.situacao}</Badge>
                          <Badge variant="outline">{r.rotulo_etapa}</Badge>
                        </div>
                        <p className="m-0 text-xs text-muted-foreground tabular-nums">{r.id}</p>
                      </div>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() =>
                          void run(async () =>
                            showVisit(await api<Visit>("atendimentos/" + r.id), "Atendimento retomado"),
                          )
                        }
                      >
                        <Play data-icon="inline-start" />
                        Retomar
                      </Button>
                    </div>
                  ))}
                </div>
              </fieldset>
            </CardContent>
          </Card>
        )}

        {isFlow && (
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
            <StageSidebar
              mode={screen === "opening" ? "opening" : "visit"}
              visit={visit}
              etapas={activeEtapas}
              activeStep={activeStep}
              correction={correction}
              hasUnsavedChanges={hasUnsavedChanges}
              labelMap={labelMap}
              onSelectStep={handleSelectStep}
              onBackToList={handleBackToList}
              onOpenHistory={() => void openHistory()}
            />

            <Card className="min-w-0 gap-0 py-0" aria-busy={busy || undefined}>
              <CardHeader className="border-b py-4">
                <CardTitle>
                  <h1 className="m-0 text-xl font-semibold tracking-tight">Conversa do atendimento</h1>
                </CardTitle>
                <CardDescription>
                  Navegue pelas etapas no menu lateral para revisar ou corrigir respostas a qualquer momento.
                </CardDescription>
                {(busy || message) && (
                  <CardAction>
                    <Badge variant="secondary" role="status">
                      {busy ? "Aguarde…" : message}
                    </Badge>
                  </CardAction>
                )}
              </CardHeader>

              {pendingNav && (
                <div className="px-4 pt-4 sm:px-6">
                  <Alert
                    className="border-warning-border bg-warning-bg text-warning-fg"
                    role="region"
                    aria-label="Alterações não salvas"
                  >
                    <AlertTriangle />
                    <AlertTitle>Alterações não salvas em {labelMap[activeStep] ?? activeStep}</AlertTitle>
                    <AlertDescription className="space-y-3 text-warning-fg">
                      <p className="m-0">
                        Escolha como prosseguir antes de mudar para{" "}
                        {pendingNav.type === "list"
                          ? "a lista de atendimentos"
                          : (labelMap[pendingNav.target] ?? pendingNav.target)}
                        :
                      </p>
                      <div className="flex flex-wrap justify-end gap-2">
                        <Button type="button" variant="outline" size="sm" onClick={() => setPendingNav(null)}>
                          <X data-icon="inline-start" />
                          Continuar aqui
                        </Button>
                        <Button type="button" variant="outline" size="sm" onClick={discardAndProceed}>
                          <Trash2 data-icon="inline-start" />
                          Descartar e ir
                        </Button>
                        <Button type="button" size="sm" onClick={saveAndProceed}>
                          <Save data-icon="inline-start" />
                          {correction ? "Revisar correção atual" : "Salvar e prosseguir"}
                        </Button>
                      </div>
                    </AlertDescription>
                  </Alert>
                </div>
              )}

              {history !== null && (
                <div className="px-4 pt-4 sm:px-6">
                  <Card size="sm" className="bg-muted/30" aria-label="Histórico de correções">
                    <CardHeader className="border-b">
                      <CardTitle className="flex items-center gap-2 text-sm font-semibold">
                        <History className="size-4 text-primary" aria-hidden="true" />
                        Histórico de correções
                      </CardTitle>
                      <CardAction>
                        <Button type="button" variant="ghost" size="xs" onClick={() => setHistory(null)}>
                          <X data-icon="inline-start" />
                          Fechar
                        </Button>
                      </CardAction>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      {!history.length && (
                        <p className="m-0 text-sm text-muted-foreground">Nenhuma correção registrada até o momento.</p>
                      )}
                      {history.map((event) => (
                        <details
                          key={`${event.alteracao.revisao}-${event.em}`}
                          open
                          className="rounded-lg border bg-card p-3"
                        >
                          <summary className="mb-2 cursor-pointer text-sm font-semibold tabular-nums">
                            {labelMap[event.alteracao.etapa] ?? event.alteracao.etapa} ·{" "}
                            {new Date(event.em).toLocaleString("pt-BR", {
                              day: "2-digit",
                              month: "2-digit",
                              year: "numeric",
                              hour: "2-digit",
                              minute: "2-digit",
                              hour12: false,
                            })}{" "}
                            · Unidade {event.unidade}
                          </summary>
                          <DiffTable rows={formatDiffEntries(event.alteracao.campos, labelMap)} />
                        </details>
                      ))}
                    </CardContent>
                  </Card>
                </div>
              )}

              <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
                <div className="min-h-96 space-y-6 bg-muted/20 px-4 pt-5 pb-8 sm:px-6">
                  {saved &&
                    activeEtapas.slice(0, steps.indexOf(saved.etapa)).map((etapa) => {
                      const EtapaIcon = stageIconFor(etapa.codigo);
                      return (
                        <section className="flex flex-col gap-2" key={etapa.codigo}>
                          <div className="max-w-full self-start break-words rounded-2xl rounded-bl-sm border border-assistant-border bg-assistant-bg px-4 py-3 text-sm sm:max-w-[min(88%,46rem)]">
                            <p className="m-0 mb-1 flex items-center gap-1.5 font-semibold">
                              <EtapaIcon className="size-4 text-primary" aria-hidden="true" />
                              Assistente · {etapa.rotulo}
                            </p>
                            <p className="m-0 text-foreground/90">{etapa.descricao}</p>
                          </div>
                          <div className="max-w-full self-end break-words rounded-2xl rounded-br-sm border border-user-border bg-user-bg px-4 py-3 text-sm sm:max-w-[min(88%,46rem)]">
                            <p className="m-0 mb-1 flex items-center gap-1.5 font-semibold">
                              <UserRound className="size-4 text-primary" aria-hidden="true" />
                              Sua resposta
                            </p>
                            <p className="m-0 text-foreground/90">
                              {summarizeStepAnswer(
                                etapa,
                                saved,
                                labelMap,
                                currentRoteiro?.checklist ?? [],
                                saved.opcoes.diagnostico_meta,
                              )}
                            </p>
                          </div>
                        </section>
                      );
                    })}

                  <div className="flex flex-col gap-3">
                    <div className="max-w-full self-start break-words rounded-2xl rounded-bl-sm border border-assistant-border bg-assistant-bg px-4 py-3 text-sm sm:max-w-[min(88%,46rem)]">
                      <p className="m-0 mb-1 flex items-center gap-1.5 font-semibold">
                        <ActiveStageIcon className="size-4 text-primary" aria-hidden="true" />
                        Assistente ·{" "}
                        {correction
                          ? `Corrigindo ${labelMap[correction] ?? correction}`
                          : (labelMap[activeStep] ?? activeStep)}
                      </p>
                      <p className="m-0 text-foreground/90">{activeStep ? promptFor(activeStep) : ""}</p>
                    </div>

                    <Card className="w-full self-end sm:w-[min(94%,48rem)]">
                      <form
                        onChange={() => dismissErrorToast()}
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (correction) {
                            if (confirming) void run(saveCorrection);
                            else setConfirming(true);
                            return;
                          }
                          void run(async () => {
                            if (screen === "opening") {
                              await showVisit(
                                await api<Visit>("atendimentos", "POST", {
                                  doenca: roteiro?.doenca,
                                  tipo: kind,
                                  situacao: situation,
                                  esquema: regimen,
                                }),
                                "Atendimento salvo",
                              );
                            } else if (visit && step && steps.length) {
                              await save(visit.proxima_etapa ?? steps[Math.min(stepIndex + 1, steps.length - 1)]);
                            }
                          });
                        }}
                      >
                        <CardHeader className="border-b pb-3">
                          <CardTitle>
                            <h2 ref={heading} tabIndex={-1} className="m-0 flex items-center gap-2 text-base font-semibold">
                              {correction ? (
                                <Pencil className="size-4 text-warning-fg" aria-hidden="true" />
                              ) : (
                                <ActiveStageIcon className="size-4 text-primary" aria-hidden="true" />
                              )}
                              {correction ? "Corrigir · " : ""}
                              {activeStep ? (labelMap[activeStep] ?? activeStep) : ""}
                            </h2>
                          </CardTitle>
                          {correction && visit && (
                            <CardAction>
                              <Badge className="border-warning-border bg-warning-bg text-warning-fg">
                                Progresso em: {labelMap[visit.etapa] ?? visit.etapa}
                              </Badge>
                            </CardAction>
                          )}
                        </CardHeader>

                        <CardContent className="space-y-4 pt-4">
                          <fieldset className="m-0 min-w-0 border-0 p-0" disabled={confirming}>
                            {(screen === "opening" || hasField("tipo")) && (
                              <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                                <Field
                                  label="Tipo de cuidado"
                                  required
                                  options={visit ? (activeOptions.tipos ?? Object.keys(catalog)) : Object.keys(catalog)}
                                  labelMap={labelMap}
                                  value={visit?.tipo ?? kind}
                                  onChange={(v) =>
                                    visit ? edit({ tipo: v as Kind, esquema: "" }) : (setKind(v), setRegimen(""))
                                  }
                                />
                                <Field
                                  label="Situação do tratamento"
                                  required
                                  options={situations}
                                  labelMap={labelMap}
                                  value={visit?.situacao ?? situation}
                                  onChange={(v) => (visit ? edit({ situacao: v }) : setSituation(v))}
                                />
                                <Field
                                  label="Esquema informado"
                                  options={
                                    visit
                                      ? (activeOptions.esquemas_por_percurso?.[visit.tipo] ?? activeOptions.esquemas ?? [])
                                      : (catalog[kind] ?? [])
                                  }
                                  labelMap={labelMap}
                                  value={visit?.esquema ?? regimen}
                                  onChange={(v) => (visit ? edit({ esquema: v }) : setRegimen(v))}
                                />
                                {visit && hasField("idade") && (
                                  <Field
                                    label="Idade em anos (opcional)"
                                    type="number"
                                    min={0}
                                    max={120}
                                    value={visit.idade}
                                    onChange={(idade) => edit({ idade })}
                                  />
                                )}
                                {visit && hasField("peso") && (
                                  <Field
                                    label="Peso atual em kg (opcional)"
                                    type="number"
                                    min={0.5}
                                    max={500}
                                    step="any"
                                    value={visit.peso}
                                    onChange={(peso) => edit({ peso })}
                                  />
                                )}
                              </div>
                            )}

                            {visit && hasField("documentos") && (
                              <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                                {activeChecklist.map((item) => (
                                  <Field
                                    key={item.codigo}
                                    label={item.rotulo}
                                    value={visit.documentos[item.codigo]}
                                    options={["presente", "ausente", "incompleto", "nao_informado"]}
                                    labelMap={labelMap}
                                    onChange={(v) =>
                                      edit({
                                        documentos: {
                                          ...visit.documentos,
                                          [item.codigo]: v || "nao_informado",
                                        },
                                      })
                                    }
                                  />
                                ))}
                              </div>
                            )}

                            {visit && hasField("prescricao") && (
                              <PrescriptionForm
                                visit={visit}
                                options={activeOptions}
                                change={(prescricao) => edit({ prescricao })}
                              />
                            )}

                            {visit && hasField("diagnostico") && (
                              <DiagnosisForm
                                kind={visit.tipo}
                                value={visit.diagnostico}
                                options={activeOptions.diagnostico ?? {}}
                                meta={activeOptions.diagnostico_meta}
                                labelMap={labelMap}
                                change={(diagnostico) => edit({ diagnostico })}
                              />
                            )}

                            {visit && hasField("concomitantes") && (
                              <ConcomitantForm
                                value={visit.concomitantes}
                                options={activeOptions.concomitantes}
                                labelMap={labelMap}
                                change={(concomitantes) => edit({ concomitantes })}
                              />
                            )}
                          </fieldset>

                          {visit && isLastStep && !correction && (
                            <Review
                              v={visit}
                              etapas={activeEtapas}
                              checklist={currentRoteiro?.checklist ?? []}
                              labelMap={labelMap}
                            />
                          )}

                          {correction && confirming && (
                            <Alert
                              className="border-warning-border bg-warning-bg text-warning-fg"
                              aria-label="Conferir alterações antes de confirmar"
                            >
                              <AlertTriangle />
                              <AlertTitle>Confira as alterações da correção</AlertTitle>
                              <AlertDescription className="space-y-2 text-warning-fg">
                                <p role="status" className="m-0 text-sm">
                                  A confirmação recalcula todas as regras dependentes e registra a alteração no histórico.
                                </p>
                                <DiffTable rows={localDiff} />
                              </AlertDescription>
                            </Alert>
                          )}

                          <div className="flex flex-wrap justify-end gap-2.5 pt-3">
                            {correction ? (
                              <>
                                <Button
                                  type="button"
                                  variant="outline"
                                  onClick={() => {
                                    if (saved) show(saved, "Correção cancelada.");
                                    dismissErrorToast();
                                  }}
                                >
                                  <X data-icon="inline-start" />
                                  Cancelar correção
                                </Button>
                                {confirming && (
                                  <Button type="button" variant="outline" onClick={() => setConfirming(false)}>
                                    <RotateCcw data-icon="inline-start" />
                                    Voltar à edição
                                  </Button>
                                )}
                                <Button type="submit" disabled={stale || (confirming && !localDiff.length)}>
                                  {confirming ? <Check data-icon="inline-start" /> : <ClipboardCheck data-icon="inline-start" />}
                                  {confirming ? "Confirmar correção" : "Revisar correção"}
                                </Button>
                              </>
                            ) : (
                              <>
                                {step && visit && !isLastStep && (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    disabled={stale}
                                    onClick={() => void run(async () => { await save(step); })}
                                  >
                                    <Save data-icon="inline-start" />
                                    Salvar etapa
                                  </Button>
                                )}
                                {!isLastStep && (
                                  <Button
                                    type="submit"
                                    disabled={stale || (screen === "opening" && !roteiro)}
                                  >
                                    {stepIndex === steps.length - 2 ? (
                                      <>
                                        <ClipboardCheck data-icon="inline-start" />
                                        Salvar e revisar
                                      </>
                                    ) : (
                                      <>
                                        Salvar e continuar
                                        <ArrowRight data-icon="inline-end" />
                                      </>
                                    )}
                                  </Button>
                                )}
                              </>
                            )}
                          </div>
                        </CardContent>
                      </form>
                    </Card>
                  </div>
                </div>
              </fieldset>
            </Card>
          </div>
        )}
      </main>
    </>
  );
}
