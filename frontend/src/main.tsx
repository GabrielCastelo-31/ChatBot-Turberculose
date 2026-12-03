import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Field, PrescriptionForm } from "./fields";
import {
  api,
  Kind,
  Step,
  Visit,
  Summary,
  labels,
  documentLabels,
  medicationLabels,
  Med,
} from "./types";
import "./style.css";

const steps: Step[] = ["dados", "documentos", "prescricao", "revisao"];
const prompts: Record<string, string> = {
  abertura: "Qual é o tipo de cuidado e a situação informada do tratamento?",
  dados: "Informe idade e peso, se estiverem disponíveis.",
  documentos:
    "Qual é o estado de cada documento apresentado? A ausência permite continuar o registro.",
  prescricao:
    "Transcreva a prescrição e registre os horários prescrito e planejado.",
  revisao: "Confira o registro, as pendências e as limitações da revisão.",
};
const situations = ["inicio", "curso", "concluido"];
const docs = Object.entries(documentLabels) as [
  keyof typeof documentLabels,
  string,
][];

function Review({ v }: { v: Visit }) {
  const p = v.prescricao;
  return (
    <>
      <p>
        {labels[v.tipo]} · {labels[v.situacao]} ·{" "}
        {v.esquema || "Esquema não informado"}
      </p>
      <p>
        Idade: {v.idade ?? "Não informada"} · Peso (kg):{" "}
        {v.peso ?? "Não informado"}
      </p>
      <h3>Documentos</h3>
      {docs.map(([k, l]) => (
        <p key={k}>
          {l}: {labels[v.documentos[k]]}
        </p>
      ))}
      <h3>Prescrição</h3>
      <p>
        Prescritor: {p.prescritor || "Não informado"} · Emissão:{" "}
        {p.emissao || "Não informada"} · Vias: {p.vias ?? "Não informadas"} ·
        Validade: {labels[p.validade_profissional]}
      </p>
      {p.medicamentos.map((m, i) => (
        <details key={i} open>
          <summary>
            Medicamento {i + 1} · {m.nome || "Nome não informado"}
          </summary>
          <dl>
            {(Object.keys(medicationLabels) as (keyof Med)[]).map((k) => (
              <React.Fragment key={k}>
                <dt>{medicationLabels[k]}</dt>
                <dd>{m[k] || "Não informado"}</dd>
              </React.Fragment>
            ))}
          </dl>
        </details>
      ))}
      {(["pendencias", "limitacoes"] as const).map((k) => (
        <section key={k} className="review-section">
          <h3>{k === "pendencias" ? "Pendências" : "Limitações"}</h3>
          {v.revisao[k].length ? (
            <ul>
              {v.revisao[k].map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          ) : (
            <p>Nenhuma pendência documental registrada.</p>
          )}
        </section>
      ))}
    </>
  );
}

function App() {
  const [screen, setScreen] = useState<"access" | "list" | "opening" | "visit">(
    "access",
  );
  const [records, setRecords] = useState<Summary[]>([]);
  const [catalog, setCatalog] = useState<Record<string, string[]>>({});
  const [kind, setKind] = useState(""),
    [situation, setSituation] = useState(""),
    [regimen, setRegimen] = useState("");
  const [visit, setVisit] = useState<Visit | null>(null),
    [saved, setSaved] = useState<Visit | null>(null);
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  const retry = useRef<() => Promise<void>>(async () => {});
  const privacy = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const active = screen === "opening" ? "abertura" : visit?.etapa;
  useEffect(() => {
    heading.current?.focus();
  }, [screen, active]);
  async function run(task: () => Promise<void>) {
    setError("");
    setBusy(true);
    retry.current = task;
    try {
      await task();
    } catch (e) {
      setMessage("");
      setError(
        e instanceof Error ? e.message : "Falha ao acessar o atendimento.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function list() {
    const [items, options] = await Promise.all([
      api<Summary[]>("atendimentos"),
      api<{ esquemas: Record<string, string[]> }>("roteiro"),
    ]);
    setCatalog(options.esquemas);
    setRecords(items);
    setVisit(null);
    setSaved(null);
    setScreen("list");
    setMessage("");
  }
  function show(v: Visit, msg: string) {
    setVisit(v);
    setSaved(v);
    setScreen("visit");
    setMessage(msg);
  }
  function edit(value: Partial<Visit>) {
    setError("");
    if (visit) setVisit({ ...visit, ...value });
    setMessage("Alterações não salvas");
  }
  async function save(target: Step) {
    if (!visit || !saved) return;
    const payload: Record<string, unknown> = { etapa: target };
    for (const field of saved.campos as (keyof Visit)[]) {
      if (field === "documentos" || field === "prescricao") {
        const current = visit[field],
          previous = saved[field];
        const changes = Object.fromEntries(
          Object.entries(current).filter(
            ([k, v]) =>
              JSON.stringify(v) !==
              JSON.stringify(previous[k as keyof typeof previous]),
          ),
        );
        if (Object.keys(changes).length) payload[field] = changes;
      } else if (visit[field] !== saved[field]) payload[field] = visit[field];
    }
    show(
      await api<Visit>("atendimentos/" + visit.id, "PATCH", payload),
      "Atendimento salvo",
    );
  }
  const step = visit?.etapa;
  const isFlow = screen === "opening" || screen === "visit";
  return (
    <>
      <a className="skip" href="#main">
        Ir ao conteúdo
      </a>
      <header className="topbar">
        <div className="identity">
          <span className="mark" aria-hidden>
            +
          </span>
          <div>
            <strong>Assistente TB e ILTB</strong>
            <small>Atendimento farmacêutico em conversa</small>
          </div>
        </div>
      </header>
      <main id="main" className="layout">
        <div className="notice">
          <strong>Registre apenas as informações necessárias ao cuidado.</strong>{" "}
          A revisão clínica e a decisão de dispensação cabem ao farmacêutico.
        </div>
        <section className="workspace">
          <div className="heading">
            <div>
              <p className="eyebrow">Registro assistencial</p>
              <h1>Conversa do atendimento</h1>
            </div>
            <span role="status">{busy ? "Aguarde…" : message}</span>
          </div>
          {error && (
            <div role="alert" className="alert">
              {error}{" "}
              <button disabled={busy} onClick={() => run(retry.current)}>
                Tentar novamente
              </button>
            </div>
          )}
          <fieldset className="controls" disabled={busy}>
            {screen === "access" && (
              <section className="chooser">
                <h2>Identificação profissional</h2>
                <p>
                  A identificação individual do profissional e da unidade ainda
                  precisa ser configurada. Os eventos de auditoria usam
                  identificadores fixos nesta versão.
                </p>
                <button
                  className="primary"
                  onClick={() => privacy.current?.showModal()}
                >
                  Acessar atendimentos
                </button>
                <dialog ref={privacy} aria-labelledby="privacy-title">
                  <h2 id="privacy-title">Aviso de privacidade</h2>
                  <p>
                    Os atendimentos contêm informações de saúde. A auditoria
                    registra o identificador técnico, o evento, o horário e os
                    identificadores de ator e unidade. Nesta versão, esses
                    identificadores ainda não comprovam autoria individual.
                  </p>
                  <button
                    className="primary"
                    onClick={() => {
                      privacy.current?.close();
                      run(list);
                    }}
                  >
                    Li o aviso e quero continuar
                  </button>
                </dialog>
              </section>
            )}
            {screen === "list" && (
              <section className="chooser">
                <h2 ref={heading} tabIndex={-1}>
                  Atendimentos
                </h2>
                <button
                  className="primary"
                  onClick={() => {
                    setKind("");
                    setSituation("");
                    setRegimen("");
                    setScreen("opening");
                    setError("");
                  }}
                >
                  Novo atendimento
                </button>
                <button onClick={() => run(list)}>Atualizar lista</button>
                <div className="records">
                  {!records.length && <p>Nenhum atendimento salvo.</p>}
                  {records.map((r) => (
                    <div className="record" key={r.id}>
                      <div>
                        <strong>
                          {labels[r.tipo]} · {labels[r.situacao]}
                        </strong>
                        <small>{r.id}</small>
                      </div>
                      <button
                        onClick={() =>
                          run(async () =>
                            show(
                              await api<Visit>("atendimentos/" + r.id),
                              "Atendimento retomado",
                            ),
                          )
                        }
                      >
                        Retomar
                      </button>
                    </div>
                  ))}
                </div>
              </section>
            )}
            {isFlow && (
              <>
                <div className="sessionbar">
                  <button
                    onClick={() =>
                      run(async () => {
                        if (visit !== saved && visit) await save(visit.etapa);
                        await list();
                      })
                    }
                  >
                    ← Atendimentos
                  </button>
                  <span className="record-meta">{visit?.id}</span>
                </div>
                <nav aria-label="Etapas do atendimento">
                  <ol className="progress">
                    {["abertura", ...steps].map((s) => (
                      <li
                        key={s}
                        aria-current={s === active ? "step" : undefined}
                      >
                        {labels[s]}
                      </li>
                    ))}
                  </ol>
                </nav>
                <div className="conversation">
                  {saved &&
                    [
                      "abertura",
                      ...steps.slice(0, steps.indexOf(saved.etapa)),
                    ].map((s) => (
                      <section className="turn" key={s}>
                        <div className="bubble assistant">
                          <strong>Assistente · {labels[s]}</strong>
                          <p>{prompts[s]}</p>
                        </div>
                        <div className="bubble user">
                          <strong>Sua resposta</strong>
                          <p>
                            {s === "abertura"
                              ? [
                                  labels[saved.tipo],
                                  labels[saved.situacao],
                                  saved.esquema,
                                ]
                                  .filter(Boolean)
                                  .join(" · ")
                              : s === "dados"
                                ? `Idade: ${saved.idade ?? "não informada"} · Peso (kg): ${saved.peso ?? "não informado"}`
                                : s === "documentos"
                                  ? docs
                                      .map(
                                        ([k, l]) =>
                                          l +
                                          ": " +
                                          labels[saved.documentos[k]],
                                      )
                                      .join(" · ")
                                  : `${saved.prescricao.medicamentos.length} medicamento(s) registrado(s)`}
                          </p>
                        </div>
                      </section>
                    ))}
                  <div className="turn">
                    <div className="bubble assistant">
                      <strong>Assistente</strong>
                      <p>{prompts[active!]}</p>
                    </div>
                    <form
                      className="answer"
                      onChange={() => setError("")}
                      onSubmit={(e) => {
                        e.preventDefault();
                        run(async () => {
                          if (screen === "opening")
                            show(
                              await api<Visit>("atendimentos", "POST", {
                                tipo: kind,
                                situacao: situation,
                                esquema: regimen,
                              }),
                              "Atendimento salvo",
                            );
                          else if (step)
                            await save(
                              steps[Math.min(steps.indexOf(step) + 1, 3)],
                            );
                        });
                      }}
                    >
                      <h2 ref={heading} tabIndex={-1}>
                        {labels[active!]}
                      </h2>
                      {(screen === "opening" || step === "dados") && (
                        <div className="fields">
                          <Field
                            label="Tipo de cuidado"
                            required
                            options={
                              visit?.opcoes.tipos ?? Object.keys(catalog)
                            }
                            value={visit?.tipo ?? kind}
                            onChange={(v) =>
                              visit
                                ? edit({ tipo: v as Kind, esquema: "" })
                                : (setKind(v), setRegimen(""))
                            }
                          />
                          <Field
                            label="Situação do tratamento"
                            required
                            options={situations}
                            value={visit?.situacao ?? situation}
                            onChange={(v) =>
                              visit ? edit({ situacao: v }) : setSituation(v)
                            }
                          />
                          <Field
                            label="Fase ou esquema"
                            options={catalog[visit?.tipo ?? kind] ?? []}
                            value={visit?.esquema ?? regimen}
                            onChange={(v) =>
                              visit ? edit({ esquema: v }) : setRegimen(v)
                            }
                          />
                          {visit && (
                            <>
                              <Field
                                label="Idade em anos (opcional)"
                                type="number"
                                min={0}
                                max={120}
                                value={visit.idade}
                                onChange={(idade) => edit({ idade })}
                              />
                              <Field
                                label="Peso atual em kg (opcional)"
                                type="number"
                                min={0.5}
                                max={500}
                                step="any"
                                value={visit.peso}
                                onChange={(peso) => edit({ peso })}
                              />
                            </>
                          )}
                        </div>
                      )}
                      {visit && step === "documentos" && (
                        <div className="fields">
                          {docs.map(([k, l]) => (
                            <Field
                              key={k}
                              label={l}
                              value={visit.documentos[k]}
                              options={[
                                "presente",
                                "ausente",
                                "incompleto",
                                "nao_informado",
                              ]}
                              onChange={(v) =>
                                edit({
                                  documentos: {
                                    ...visit.documentos,
                                    [k]: v || "nao_informado",
                                  },
                                })
                              }
                            />
                          ))}
                        </div>
                      )}
                      {visit && step === "prescricao" && (
                        <PrescriptionForm
                          visit={visit}
                          change={(prescricao) => edit({ prescricao })}
                        />
                      )}
                      {visit && step === "revisao" && <Review v={visit} />}
                      <div className="actions">
                        {step && visit && step !== "revisao" && (
                          <button
                            type="button"
                            onClick={() => run(() => save(step))}
                          >
                            Salvar etapa
                          </button>
                        )}
                        {step !== "revisao" && (
                          <button className="primary">
                            {step === "prescricao"
                              ? "Salvar e revisar"
                              : "Salvar e continuar"}
                          </button>
                        )}
                      </div>
                      {visit && (
                        <div className="actions">
                          {visit.acoes
                            .filter(
                              (s) =>
                                steps.indexOf(s) < steps.indexOf(visit.etapa),
                            )
                            .map((s) => (
                              <button
                                key={s}
                                type="button"
                                onClick={() => run(() => save(s))}
                              >
                                Editar {labels[s]}
                              </button>
                            ))}
                        </div>
                      )}
                    </form>
                  </div>
                </div>
              </>
            )}
          </fieldset>
        </section>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
