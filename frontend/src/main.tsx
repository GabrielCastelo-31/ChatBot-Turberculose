import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { ToastContainer } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { AccessGate } from "./access";
import { ConcomitantForm, ConcomitantReview, DiagnosisForm, diagnosisSummary } from "./clinical-fields";
import { Field, PrescriptionForm } from "./fields";
import {
  buildLocalDiff,
  DiffRow,
  formatDiffEntries,
  NavigationDestination,
  planStepNavigation,
  summarizeStepAnswer,
} from "./navigation";
import { StageSidebar } from "./sidebar";
import { dismissErrorToast, notifyError } from "./toast";
import {
  api,
  ApiError,
  CorrectionEvent,
  Kind,
  labels as baseLabels,
  Med,
  medicationLabels,
  RoteiroOpening,
  Step,
  Summary,
  Visit,
} from "./types";
import { actionsRow, btnCompact, btnPrimary, btnSecondary, fieldGrid } from "./ui";
import "./style.css";

const OPENING_PROMPT = "Qual é o tipo de cuidado e a situação informada do tratamento?";
const situations = ["inicio", "curso", "concluido"];

type PendingNavigation =
  | { type: "list" }
  | { type: "step"; target: Step; destination: NavigationDestination };

function DiffTable({ rows }: { rows: DiffRow[] }) {
  if (!rows.length) return <p className="text-sm text-muted-foreground">Nenhuma alteração nos campos desta etapa.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="mt-2 w-full border-collapse text-sm">
        <thead>
          <tr>
            <th scope="col" className="border border-[#d5e3e6] bg-[#eaf2f4] px-2.5 py-2 text-left">
              Campo
            </th>
            <th scope="col" className="border border-[#d5e3e6] bg-[#eaf2f4] px-2.5 py-2 text-left">
              Antes
            </th>
            <th scope="col" className="border border-[#d5e3e6] bg-[#eaf2f4] px-2.5 py-2 text-left">
              Depois
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.campo}-${row.antes}-${row.depois}`}>
              <td className="border border-[#d5e3e6] px-2.5 py-2 align-top break-words">
                <strong>{row.campo}</strong>
              </td>
              <td className="border border-[#d5e3e6] bg-[#fff5f4] px-2.5 py-2 align-top break-words text-[#6b241c]">
                {row.antes}
              </td>
              <td className="border border-[#d5e3e6] bg-[#eef8f2] px-2.5 py-2 align-top break-words text-success-fg">
                {row.depois}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Review({ v, labelMap }: { v: Visit; labelMap: Record<string, string> }) {
  const p = v.prescricao;
  return (
    <div className="space-y-2 text-sm">
      <p className="my-1">
        {labelMap[v.tipo] ?? v.tipo} · {labelMap[v.situacao] ?? v.situacao} ·{" "}
        {v.esquema || "Esquema não informado"}
      </p>
      <p className="my-1">
        Idade: {v.idade ?? "Não informada"} · Peso (kg): {v.peso ?? "Não informado"}
      </p>
      <h3 className="mt-4 mb-1 text-base font-bold">Documentos</h3>
      {v.checklist.map((item) => (
        <p key={item.codigo} className="my-0.5">
          {item.rotulo}: {labelMap[v.documentos[item.codigo]] ?? v.documentos[item.codigo]}
        </p>
      ))}
      <h3 className="mt-4 mb-1 text-base font-bold">Prescrição</h3>
      <p className="my-1">
        Prescritor: {p.prescritor || "Não informado"} · Emissão: {p.emissao || "Não informada"} · Vias:{" "}
        {p.vias ?? "Não informadas"} · Validade: {labelMap[p.validade_profissional] ?? p.validade_profissional}
      </p>
      {p.medicamentos.map((m, i) => (
        <details key={i} open className="my-2 rounded-lg border border-border bg-surface-soft p-3">
          <summary className="cursor-pointer font-bold">
            Medicamento {i + 1} · {m.nome || "Nome não informado"}
          </summary>
          <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-[12rem_1fr]">
            {(Object.keys(medicationLabels) as (keyof Med)[]).map((k) => (
              <React.Fragment key={k}>
                <dt className="font-bold text-muted-foreground">{medicationLabels[k]}</dt>
                <dd className="m-0">{m[k] || "Não informado"}</dd>
              </React.Fragment>
            ))}
          </dl>
        </details>
      ))}
      {v.etapas.some((step) => step.campos.includes("diagnostico")) && (
        <>
          <h3 className="mt-4 mb-1 text-base font-bold">Diagnóstico e fase</h3>
          <p className="my-1">{diagnosisSummary(v.tipo, v.diagnostico, v.opcoes.diagnostico_meta, labelMap)}</p>
          {v.opcoes.perfil_revisao && (
            <p className="my-1 inline-block rounded-full bg-primary-soft px-2.5 py-1 text-xs font-bold text-primary">
              {labelMap[v.opcoes.perfil_revisao] ?? v.opcoes.perfil_revisao}
            </p>
          )}
        </>
      )}
      {v.etapas.some((step) => step.campos.includes("concomitantes")) && (
        <>
          <h3 className="mt-4 mb-1 text-base font-bold">Concomitantes</h3>
          <ConcomitantReview value={v.concomitantes} labelMap={labelMap} />
        </>
      )}
      {(["pendencias", "limitacoes"] as const).map((k) => (
        <section key={k} className="mt-3.5 border-t border-[#dbe8ea] pt-3">
          <h3 className="m-0 mb-1 text-base font-bold">
            {k === "pendencias"
              ? `Pendências (${v.revisao.pendencias.length})`
              : `Limitações (${v.revisao.limitacoes.length})`}
          </h3>
          {v.revisao[k].length ? (
            <ul className="mt-2 mb-0 list-disc space-y-1 pl-5">
              {v.revisao[k].map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          ) : (
            <p className="my-1 whitespace-pre-line text-muted-foreground">
              {k === "pendencias" ? "Nenhuma pendência registrada." : "Nenhuma limitação adicional registrada."}
            </p>
          )}
        </section>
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
            apresentacao_id: item.apresentacao_id,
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

function App({ expired }: { expired: () => void }) {
  const [screen, setScreen] = useState<"list" | "opening" | "visit">("list");
  const [records, setRecords] = useState<Summary[]>([]);
  const [roteiro, setRoteiro] = useState<RoteiroOpening | null>(null);
  const [kind, setKind] = useState("");
  const [situation, setSituation] = useState("");
  const [regimen, setRegimen] = useState("");
  const [visit, setVisit] = useState<Visit | null>(null);
  const [saved, setSaved] = useState<Visit | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const retry = useRef<() => Promise<void>>(async () => {});
  const [correction, setCorrection] = useState<Step>();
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
              ? async () => show(await api<Visit>("atendimentos/" + visit.id), "Atendimento recarregado")
              : retry.current,
          ),
      });
    } finally {
      setBusy(false);
    }
  }

  async function list() {
    const [items, options] = await loadList();
    setCorrection(undefined);
    setConfirming(false);
    setHistory(null);
    setPendingNav(null);
    setStale(false);
    setRoteiro(options);
    setRecords(items);
    setVisit(null);
    setSaved(null);
    setScreen("list");
    setMessage("");
  }

  function show(v: Visit, msg: string) {
    setCorrection(undefined);
    setConfirming(false);
    setHistory(null);
    setPendingNav(null);
    setStale(false);
    setVisit(v);
    setSaved(v);
    setScreen("visit");
    setMessage(msg);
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
    show(await api<Visit>("atendimentos/" + visit.id, "PATCH", payload), "Atendimento salvo");
  }

  async function saveCorrection() {
    if (!visit || !saved || !correction) return;
    const answers = visitChanges(visit, saved, activeFields);
    if (!Object.keys(answers).length) {
      show(saved, "Nenhuma alteração para corrigir.");
      return;
    }
    show(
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

  const activeEtapas = visit?.etapas ?? roteiro?.etapas ?? [];
  const steps = activeEtapas.map((e) => e.codigo);
  const catalog = roteiro?.esquemas ?? {};
  const activeFields = correction
    ? (activeEtapas.find((e) => e.codigo === correction)?.campos ?? [])
    : (visit?.campos ?? []);
  const checklistLabels = Object.fromEntries((visit?.checklist ?? roteiro?.checklist ?? []).map((i) => [i.codigo, i.rotulo]));
  const labelMap: Record<string, string> = {
    ...baseLabels,
    ...checklistLabels,
    ...(roteiro?.rotulos ?? {}),
    ...(visit?.rotulos ?? {}),
  };

  const promptFor = (code: string) =>
    code === "abertura"
      ? OPENING_PROMPT
      : (activeEtapas.find((e) => e.codigo === code)?.descricao ?? "");

  const step = visit?.etapa;
  const stepIndex = step ? steps.indexOf(step) : -1;
  const isLastStep = step !== undefined && stepIndex === steps.length - 1;
  const hasField = (name: string) => activeFields.includes(name);
  const isFlow = screen === "opening" || screen === "visit";
  const hasUnsavedChanges = Boolean(visit && saved && JSON.stringify(visit) !== JSON.stringify(saved));
  const localDiff = visit && saved && correction ? buildLocalDiff(visit, saved, activeFields, labelMap) : [];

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
      setConfirming(false);
      setPendingNav(null);
      dismissErrorToast();
      setMessage("");
      return;
    }
    if (intent.kind === "correct") {
      setCorrection(intent.target);
      setConfirming(false);
      setPendingNav(null);
      dismissErrorToast();
      setMessage("");
      return;
    }
    void run(() => save(intent.target, false));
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
      setMessage("Alterações descartadas.");
    } else if (nav.destination === "correct") {
      setCorrection(nav.target);
      setMessage("Alterações descartadas.");
    } else {
      void run(() => save(nav.target, false));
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
      void run(() => save(nav.target, true));
    } else if (nav.destination === "correct") {
      void run(async () => {
        await save(visit.etapa, true);
        setCorrection(nav.target);
      });
    }
  }

  return (
    <>
      <header className="border-b border-[#dae5e7] bg-surface px-4 py-3">
        <div className="mx-auto flex max-w-[1220px] flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span
              className="grid h-9 w-9 shrink-0 place-items-center rounded-[0.6rem] bg-primary text-2xl font-extrabold text-white"
              aria-hidden="true"
            >
              +
            </span>
            <div>
              <strong className="block">Assistente farmacêutico</strong>
              <small className="block text-xs text-muted-foreground sm:text-sm">
                Atendimento farmacêutico em conversa
              </small>
            </div>
          </div>
        </div>
      </header>

      <main
        id="main"
        className={`mx-auto px-2 pt-3 pb-12 sm:px-4 sm:pt-4 ${isFlow ? "max-w-[1220px]" : "max-w-[980px]"}`}
      >
        <div className="mb-4 rounded-lg border-l-4 border-warning-border bg-warning-bg px-4 py-3 text-warning-fg">
          <strong>Registre apenas as informações necessárias ao cuidado.</strong> A revisão clínica e a decisão de
          dispensação cabem ao farmacêutico.
        </div>

        {screen === "list" && (
          <section
            className="min-w-0 overflow-hidden rounded-2xl border border-border bg-surface shadow-[0_8px_28px_rgba(23,56,74,0.05)]"
            aria-busy={busy || undefined}
          >
            <div className="flex flex-col justify-between gap-2 border-b border-[#e4ebed] px-4 py-4 sm:flex-row sm:items-center sm:px-6">
              <div>
                <p className="m-0 text-xs font-extrabold uppercase tracking-wider text-primary">
                  Registro assistencial
                </p>
                <h1 className="my-0.5 text-2xl font-bold">Conversa do atendimento</h1>
              </div>
              <span role="status" className="text-sm text-muted-foreground">
                {busy ? "Aguarde…" : message}
              </span>
            </div>
            <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
              <section className="p-4 sm:p-6">
                <h2 ref={heading} tabIndex={-1} className="m-0 mb-3 text-xl font-bold">
                  Atendimentos
                </h2>
                <div className="mb-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    className={btnPrimary}
                    onClick={() => {
                      setKind("");
                      setSituation("");
                      setRegimen("");
                      setScreen("opening");
                      dismissErrorToast();
                    }}
                  >
                    Novo atendimento
                  </button>
                  <button type="button" className={btnSecondary} onClick={() => void run(list)}>
                    Atualizar lista
                  </button>
                </div>
                <div className="mt-3 border-t border-[#e4ebed]">
                  {!records.length && <p className="py-3 text-muted-foreground">Nenhum atendimento salvo.</p>}
                  {records.map((r) => (
                    <div
                      className="flex flex-col items-start justify-between gap-3 border-b border-[#e4ebed] py-4 sm:flex-row sm:items-center"
                      key={r.id}
                    >
                      <div>
                        <strong className="block">
                          {r.rotulo_percurso} · {labelMap[r.situacao] ?? r.situacao}
                        </strong>
                        <small className="block break-words text-muted-foreground">
                          Etapa atual: {r.rotulo_etapa} · {r.id}
                        </small>
                      </div>
                      <button
                        type="button"
                        className={btnSecondary}
                        onClick={() =>
                          void run(async () =>
                            show(await api<Visit>("atendimentos/" + r.id), "Atendimento retomado"),
                          )
                        }
                      >
                        Retomar
                      </button>
                    </div>
                  ))}
                </div>
              </section>
            </fieldset>
          </section>
        )}

        {isFlow && (
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[276px_minmax(0,1fr)]">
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

            <section
              className="min-w-0 overflow-hidden rounded-2xl border border-border bg-surface shadow-[0_8px_28px_rgba(23,56,74,0.05)]"
              aria-busy={busy || undefined}
            >
              <div className="flex flex-col justify-between gap-2 border-b border-[#e4ebed] px-4 py-4 sm:flex-row sm:items-center sm:px-6">
                <div>
                  <p className="m-0 text-xs font-extrabold uppercase tracking-wider text-primary">
                    Registro assistencial
                  </p>
                  <h1 className="my-0.5 text-2xl font-bold">Conversa do atendimento</h1>
                </div>
                <span role="status" className="text-sm text-muted-foreground">
                  {busy ? "Aguarde…" : message}
                </span>
              </div>

              {pendingNav && (
                <section
                  className="mx-3 mt-4 rounded-[0.65rem] border border-warning-border bg-warning-bg px-4 py-3.5 text-warning-fg sm:mx-6"
                  role="region"
                  aria-label="Alterações não salvas"
                >
                  <p className="m-0">
                    <strong>Você tem alterações não salvas em {labelMap[activeStep] ?? activeStep}.</strong>{" "}
                    Escolha como prosseguir antes de mudar para{" "}
                    {pendingNav.type === "list"
                      ? "a lista de atendimentos"
                      : (labelMap[pendingNav.target] ?? pendingNav.target)}
                    :
                  </p>
                  <div className={actionsRow}>
                    <button type="button" className={btnPrimary} onClick={saveAndProceed}>
                      {correction ? "Revisar correção atual" : "Salvar e prosseguir"}
                    </button>
                    <button type="button" className={btnSecondary} onClick={discardAndProceed}>
                      Descartar alterações e ir
                    </button>
                    <button type="button" className={btnSecondary} onClick={() => setPendingNav(null)}>
                      Continuar aqui
                    </button>
                  </div>
                </section>
              )}

              {history !== null && (
                <section
                  className="mx-3 mt-4 rounded-xl border border-[#c5dade] bg-[#f8fbfc] p-4 sm:mx-6"
                  aria-label="Histórico de correções"
                >
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                    <h2 className="m-0 text-base font-bold">Histórico de correções</h2>
                    <button type="button" className={btnCompact} onClick={() => setHistory(null)}>
                      Fechar histórico
                    </button>
                  </div>
                  {!history.length && (
                    <p className="m-0 text-sm text-muted-foreground">Nenhuma correção registrada até o momento.</p>
                  )}
                  {history.map((event) => (
                    <details
                      key={`${event.alteracao.revisao}-${event.em}`}
                      open
                      className="mt-2.5 border-t border-[#dce8eb] pt-2.5"
                    >
                      <summary className="mb-2 cursor-pointer font-bold">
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
                </section>
              )}

              <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
                <div className="min-h-96 bg-gradient-to-b from-surface-soft to-surface px-4 pt-5 pb-8 sm:px-6">
                  {saved &&
                    activeEtapas.slice(0, steps.indexOf(saved.etapa)).map((etapa) => (
                      <section className="mb-6 flex flex-col gap-2" key={etapa.codigo}>
                        <div className="max-w-full self-start break-words rounded-2xl rounded-bl-sm border border-assistant-border bg-assistant-bg px-4 py-3 sm:max-w-[min(88%,46rem)]">
                          <strong className="mb-0.5 block">Assistente · {etapa.rotulo}</strong>
                          <p className="my-0.5">{etapa.descricao}</p>
                        </div>
                        <div className="max-w-full self-end break-words rounded-2xl rounded-br-sm border border-user-border bg-user-bg px-4 py-3 sm:max-w-[min(88%,46rem)]">
                          <strong className="mb-0.5 block">Sua resposta</strong>
                          <p className="my-0.5">{summarizeStepAnswer(etapa, saved, labelMap)}</p>
                        </div>
                      </section>
                    ))}

                  <div className="mb-6 flex flex-col gap-2">
                    <div className="max-w-full self-start break-words rounded-2xl rounded-bl-sm border border-assistant-border bg-assistant-bg px-4 py-3 sm:max-w-[min(88%,46rem)]">
                      <strong className="mb-0.5 block">
                        Assistente ·{" "}
                        {correction
                          ? `Corrigindo ${labelMap[correction] ?? correction}`
                          : (labelMap[activeStep] ?? activeStep)}
                      </strong>
                      <p className="my-0.5">{activeStep ? promptFor(activeStep) : ""}</p>
                    </div>

                    <form
                      className="w-full self-end rounded-2xl rounded-br-sm border border-[#bfd6dc] bg-surface p-4 shadow-[0_3px_12px_rgba(23,56,74,0.04)] sm:w-[min(92%,48rem)] sm:p-5"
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
                            show(
                              await api<Visit>("atendimentos", "POST", {
                                doenca: roteiro?.doenca,
                                tipo: kind,
                                situacao: situation,
                                esquema: regimen,
                              }),
                              "Atendimento salvo",
                            );
                          } else if (step && steps.length) {
                            await save(steps[Math.min(stepIndex + 1, steps.length - 1)]);
                          }
                        });
                      }}
                    >
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <h2 ref={heading} tabIndex={-1} className="m-0 text-lg font-bold">
                          {correction ? "Corrigir · " : ""}
                          {activeStep ? (labelMap[activeStep] ?? activeStep) : ""}
                        </h2>
                        {correction && visit && (
                          <span className="rounded-full border border-[#dfb982] bg-warning-bg px-2.5 py-0.5 text-xs font-bold text-warning-fg">
                            Progresso preservado em: {labelMap[visit.etapa] ?? visit.etapa}
                          </span>
                        )}
                      </div>

                      <fieldset className="m-0 min-w-0 border-0 p-0" disabled={confirming}>
                        {(screen === "opening" || hasField("tipo")) && (
                          <div className={fieldGrid}>
                            <Field
                              label="Tipo de cuidado"
                              required
                              options={visit?.opcoes.tipos ?? Object.keys(catalog)}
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
                                  ? (visit.opcoes.esquemas_por_percurso[visit.tipo] ?? [])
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
                          <div className={fieldGrid}>
                            {visit.checklist.map((item) => (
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
                            change={(prescricao) => edit({ prescricao })}
                          />
                        )}

                        {visit && hasField("diagnostico") && (
                          <DiagnosisForm
                            kind={visit.tipo}
                            value={visit.diagnostico}
                            options={visit.opcoes.diagnostico ?? {}}
                            meta={visit.opcoes.diagnostico_meta}
                            labelMap={labelMap}
                            change={(diagnostico) => edit({ diagnostico })}
                          />
                        )}

                        {visit && hasField("concomitantes") && (
                          <ConcomitantForm
                            value={visit.concomitantes}
                            options={visit.opcoes.concomitantes}
                            labelMap={labelMap}
                            change={(concomitantes) => edit({ concomitantes })}
                          />
                        )}
                      </fieldset>

                      {visit && isLastStep && !correction && <Review v={visit} labelMap={labelMap} />}

                      {correction && confirming && (
                        <section
                          className="mt-4 rounded-[0.65rem] border border-[#dfb982] bg-warning-bg p-3.5"
                          aria-label="Conferir alterações antes de confirmar"
                        >
                          <h3 className="m-0 mb-1 text-base font-bold">Confira as alterações da correção</h3>
                          <p role="status" className="m-0 mb-2 text-sm">
                            A confirmação recalcula todas as regras dependentes e registra a alteração no histórico.
                          </p>
                          <DiffTable rows={localDiff} />
                        </section>
                      )}

                      <div className={actionsRow}>
                        {correction ? (
                          <>
                            <button className={btnPrimary} disabled={stale || (confirming && !localDiff.length)}>
                              {confirming ? "Confirmar correção" : "Revisar correção"}
                            </button>
                            {confirming && (
                              <button type="button" className={btnSecondary} onClick={() => setConfirming(false)}>
                                Voltar à edição
                              </button>
                            )}
                            <button
                              type="button"
                              className={btnSecondary}
                              onClick={() => {
                                if (saved) show(saved, "Correção cancelada.");
                                dismissErrorToast();
                              }}
                            >
                              Cancelar correção
                            </button>
                          </>
                        ) : (
                          <>
                            {step && visit && !isLastStep && (
                              <button
                                type="button"
                                className={btnSecondary}
                                disabled={stale}
                                onClick={() => void run(() => save(step))}
                              >
                                Salvar etapa
                              </button>
                            )}
                            {!isLastStep && (
                              <button className={btnPrimary} disabled={stale || (screen === "opening" && !roteiro)}>
                                {stepIndex === steps.length - 2 ? "Salvar e revisar" : "Salvar e continuar"}
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </form>
                  </div>
                </div>
              </fieldset>
            </section>
          </div>
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <>
    <ToastContainer
      position="bottom-right"
      autoClose={8000}
      closeOnClick={false}
      newestOnTop
      pauseOnHover
      theme="light"
    />
    <AccessGate>{(expired) => <App expired={expired} />}</AccessGate>
  </>,
);
