import React, { useEffect, useId, useState } from "react";
import { Field } from "./fields";
import { maskTime24 } from "./navigation";
import {
  api,
  CatalogPresentations,
  CatalogResolved,
  CatalogSearchResult,
  CatalogSuggestion,
  Concomitant,
  ConcomitantOptions,
  Concomitants,
  Diagnosis,
  DiagnosisMeta,
} from "./types";
import {
  actionsRow,
  btnCompact,
  btnSecondary,
  checkboxCls,
  checkOptionCls,
  fieldGrid,
  fieldsetCard,
  inputControl,
  textareaControl,
} from "./ui";

const DEFAULT_DIAGNOSIS_META: DiagnosisMeta = {
  percursos_sem_diagnostico: [],
  formas_com_localizacao: [],
  localizacao_livre: "",
};

const DEFAULT_CONCOMITANT_OPTIONS: ConcomitantOptions = {
  estados: ["nao_informado", "nao_usa", "em_uso"],
  categorias: ["medicamento", "alimento", "produto_saude"],
  frequencias: [
    "NAO_INFORMADA",
    "1X_DIA",
    "1X_JEJUM",
    "1X_DEITAR",
    "12_12H",
    "2X_REFEICAO",
    "8_8H",
    "3X_REFEICAO",
    "6_6H",
    "SOS",
    "CUSTOM_TEXT",
  ],
};

export function DiagnosisForm({
  kind,
  value,
  options,
  meta = DEFAULT_DIAGNOSIS_META,
  labelMap,
  change,
}: {
  kind: string;
  value: Partial<Diagnosis>;
  options: Record<string, string[]>;
  meta?: DiagnosisMeta;
  labelMap: Record<string, string>;
  change: (value: Partial<Diagnosis>) => void;
}) {
  if (meta.percursos_sem_diagnostico.includes(kind)) {
    return (
      <p className="text-foreground">
        {labelMap[kind] ?? kind} · {labelMap.preventivo ?? "Percurso preventivo"}.
      </p>
    );
  }
  const locations = value.localizacoes ?? [];
  const showsLocations = meta.formas_com_localizacao.includes(value.forma ?? "");
  const freeLocation = meta.localizacao_livre;

  return (
    <>
      <div className={fieldGrid}>
        {([
          ["forma", "Forma clínica"],
          ["gravidade", "Gravidade informada"],
          ["sensibilidade", "Sensibilidade"],
          ["fase", "Fase do tratamento"],
        ] as const).map(([key, label]) => (
          <Field
            key={key}
            label={label}
            options={options[key] ?? []}
            labelMap={labelMap}
            value={value[key] ?? ""}
            onChange={(input) =>
              change({
                ...value,
                [key]: input,
                ...(key === "forma" && !meta.formas_com_localizacao.includes(input)
                  ? { localizacoes: [], outra_localizacao: "" }
                  : {}),
              })
            }
          />
        ))}
      </div>
      {showsLocations && (
        <fieldset className={fieldsetCard}>
          <legend className="px-1.5 font-extrabold">Localização extrapulmonar</legend>
          <div className={fieldGrid}>
            {(options.localizacoes ?? []).map((location) => (
              <label className={checkOptionCls} key={location}>
                <input
                  type="checkbox"
                  className={checkboxCls}
                  checked={locations.includes(location)}
                  onChange={(event) =>
                    change({
                      ...value,
                      localizacoes: event.target.checked
                        ? [...locations, location]
                        : locations.filter((part) => part !== location),
                      ...(!event.target.checked && location === freeLocation
                        ? { outra_localizacao: "" }
                        : {}),
                    })
                  }
                />{" "}
                {labelMap[location] ?? location}
              </label>
            ))}
            {freeLocation && locations.includes(freeLocation) && (
              <Field
                label="Descreva a outra localização"
                value={value.outra_localizacao ?? ""}
                onChange={(outra_localizacao) => change({ ...value, outra_localizacao })}
              />
            )}
          </div>
        </fieldset>
      )}
    </>
  );
}

export function diagnosisSummary(
  kind: string,
  value: Partial<Diagnosis>,
  meta: DiagnosisMeta | undefined,
  labelMap: Record<string, string>,
) {
  if (meta?.percursos_sem_diagnostico.includes(kind)) {
    return `${labelMap[kind] ?? kind} · ${labelMap.preventivo ?? "Percurso preventivo"}`;
  }
  const entries = [value.forma, ...(value.localizacoes ?? []), value.gravidade, value.sensibilidade, value.fase];
  if (value.outra_localizacao) entries.push(value.outra_localizacao);
  return (
    entries
      .filter((item): item is string => Boolean(item))
      .map((item) => labelMap[item] ?? item)
      .join(" · ") || "Diagnóstico e fase não informados"
  );
}

const newItem: Concomitant = {
  categoria: "medicamento",
  entrada_original: "",
  concentracao: "",
  quantidade_por_tomada: "",
  unidade_tomada: "",
  horarios: [],
  frequencia: "NAO_INFORMADA",
  texto_frequencia: "",
  confirmada: false,
  catalogo: null,
};

const TERM_KIND_LABEL: Record<CatalogResolved["tipo_termo"], string> = {
  sigla: "sigla",
  generico: "genérico",
  comercial: "comercial",
};

function catalogLabel(value: CatalogResolved) {
  const origin = value.origem === "curado" ? "base curada" : "CMED";
  return `${value.principio_ativo} (${TERM_KIND_LABEL[value.tipo_termo]} · ${origin})`;
}

function ConcomitantFields({
  item,
  options,
  labelMap,
  change,
  remove,
  index,
}: {
  item: Concomitant;
  options: ConcomitantOptions;
  labelMap: Record<string, string>;
  change: (next: Concomitant) => void;
  remove: () => void;
  index: number;
}) {
  const [suggestions, setSuggestions] = useState<CatalogSuggestion[]>([]);
  const [presentations, setPresentations] = useState<CatalogPresentations | null>(null);
  const [resolved, setResolved] = useState<CatalogResolved | null>(item.catalogo);
  const [status, setStatus] = useState("");
  const datalistId = useId();
  const concDatalistId = useId();
  const unitDatalistId = useId();
  const term = item.entrada_original.trim();
  const canSearch = item.categoria === "medicamento" && term.length >= 2;

  useEffect(() => {
    if (!canSearch) return;
    let active = true;
    const timer = window.setTimeout(() => {
      api<CatalogSearchResult>("catalogo/cmed?q=" + encodeURIComponent(term))
        .then((result) => {
          if (!active) return;
          setSuggestions(result.sugestoes);
          setPresentations(result.apresentacoes);
          setResolved(result.resolvido);
          setStatus(
            result.sugestoes.length
              ? ""
              : "Nenhum item correspondente no catálogo; será mantido como registro manual.",
          );
          if (result.apresentacoes) {
            const autoConc =
              result.apresentacoes.concentracoes.length === 1 && !item.concentracao.trim()
                ? result.apresentacoes.concentracoes[0]
                : null;
            const autoUnit =
              result.apresentacoes.unidades.length === 1 && !item.unidade_tomada.trim()
                ? result.apresentacoes.unidades[0]
                : null;
            if (autoConc || autoUnit) {
              change({
                ...item,
                concentracao: autoConc ?? item.concentracao,
                unidade_tomada: autoUnit ?? item.unidade_tomada,
                catalogo: result.resolvido ?? item.catalogo,
              });
            }
          }
        })
        .catch((error: Error) => {
          if (active) {
            setSuggestions([]);
            setPresentations(null);
            setStatus(error.message);
          }
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canSearch, term]);

  function changeSearch(entrada_original: string) {
    if (entrada_original.trim().length < 2) {
      setSuggestions([]);
      setPresentations(null);
      setResolved(null);
      setStatus("");
    }
    change({
      ...item,
      entrada_original,
      catalogo: null,
    });
  }

  function pickSuggestion(suggestion: CatalogSuggestion) {
    const nextResolved: CatalogResolved = {
      termo: suggestion.termo,
      tipo_termo: suggestion.tipo_termo,
      principio_ativo: suggestion.principio_ativo,
      origem: suggestion.origem,
    };
    setResolved(nextResolved);
    setSuggestions([]);
    setStatus("");
    change({
      ...item,
      entrada_original: suggestion.termo,
      catalogo: nextResolved,
    });
  }

  const activeCatalog = resolved ?? item.catalogo;
  const concOptions = presentations?.concentracoes ?? [];
  const unitOptions = presentations?.unidades ?? [];

  return (
    <fieldset className={fieldsetCard}>
      <legend className="px-1.5 font-extrabold">Concomitante {index + 1}</legend>
      <div className={fieldGrid}>
        <Field
          label="Categoria"
          required
          options={options.categorias}
          labelMap={labelMap}
          value={item.categoria}
          onChange={(categoria) => {
            setSuggestions([]);
            setPresentations(null);
            setResolved(null);
            setStatus("");
            change({
              ...item,
              categoria: categoria as Concomitant["categoria"],
              catalogo: null,
            });
          }}
        />
        <label className="block min-w-0 font-bold text-foreground">
          Nome informado
          <input
            className={inputControl}
            value={item.entrada_original}
            maxLength={200}
            required
            autoComplete="off"
            list={item.categoria === "medicamento" ? datalistId : undefined}
            placeholder={
              item.categoria === "medicamento"
                ? "Digite sigla, genérico ou nome comercial (ex.: DTG, Pantoprazol, Glifage)"
                : "Informe o nome"
            }
            onChange={(event) => changeSearch(event.target.value)}
          />
          {item.categoria === "medicamento" && (
            <datalist id={datalistId}>
              {suggestions.map((s) => (
                <option
                  key={`${s.tipo_termo}-${s.termo}`}
                  value={s.termo}
                  label={`${s.termo} — ${s.principio_ativo} (${TERM_KIND_LABEL[s.tipo_termo]})`}
                />
              ))}
            </datalist>
          )}
        </label>
      </div>

      {item.categoria === "medicamento" && activeCatalog && (
        <p className="mt-2 mb-3 rounded-[0.55rem] border border-success-border bg-success-bg px-3 py-2 text-sm text-success-fg">
          <strong>Princípio ativo identificado:</strong> {catalogLabel(activeCatalog)}
        </p>
      )}

      {item.categoria === "medicamento" && canSearch && suggestions.length > 0 && !activeCatalog && (
        <div className="my-2.5 flex flex-wrap gap-1.5" role="group" aria-label="Sugestões do catálogo">
          {suggestions.slice(0, 8).map((s) => (
            <button
              key={`${s.tipo_termo}-${s.termo}`}
              type="button"
              className={`${btnCompact} text-left text-xs`}
              onClick={() => pickSuggestion(s)}
            >
              <strong>{s.termo}</strong> · {s.principio_ativo} ({TERM_KIND_LABEL[s.tipo_termo]})
            </button>
          ))}
        </div>
      )}

      {status && (
        <p role="status" className="my-2 text-xs text-muted-foreground">
          {status}
        </p>
      )}

      <div className={fieldGrid}>
        <label className="block min-w-0 font-bold text-foreground">
          Concentração informada
          <input
            className={inputControl}
            value={item.concentracao}
            maxLength={120}
            list={concOptions.length > 0 ? concDatalistId : undefined}
            placeholder={concOptions.length > 0 ? "Selecione ou digite a concentração" : ""}
            onChange={(event) => change({ ...item, concentracao: event.target.value })}
          />
          {concOptions.length > 0 && (
            <datalist id={concDatalistId}>
              {concOptions.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          )}
        </label>
        <Field
          label="Frequência informada"
          value={item.frequencia}
          options={options.frequencias}
          labelMap={labelMap}
          onChange={(frequencia) =>
            change({
              ...item,
              frequencia: frequencia || "NAO_INFORMADA",
              texto_frequencia: "",
              confirmada: false,
            })
          }
        />
        <Field
          label="Quantidade por tomada (opcional)"
          value={item.quantidade_por_tomada ?? ""}
          onChange={(quantidade_por_tomada) => change({ ...item, quantidade_por_tomada })}
        />
        <label className="block min-w-0 font-bold text-foreground">
          Unidade da tomada (opcional)
          <input
            className={inputControl}
            value={item.unidade_tomada ?? ""}
            maxLength={40}
            list={unitOptions.length > 0 ? unitDatalistId : undefined}
            placeholder={unitOptions.length > 0 ? "Selecione ou digite (ex.: comprimido, mL)" : ""}
            onChange={(event) => change({ ...item, unidade_tomada: event.target.value })}
          />
          {unitOptions.length > 0 && (
            <datalist id={unitDatalistId}>
              {unitOptions.map((u) => (
                <option key={u} value={u} />
              ))}
            </datalist>
          )}
        </label>
      </div>

      {item.frequencia === "CUSTOM_TEXT" && (
        <div className={`${fieldGrid} mt-3`}>
          <label className="block min-w-0 font-bold text-foreground sm:col-span-2">
            Descreva a frequência relatada
            <textarea
              className={textareaControl}
              value={item.texto_frequencia}
              maxLength={240}
              required
              placeholder="Ex.: 08:00 e 20:00 · 1x por semana às segundas · dias alternados"
              onChange={(event) =>
                change({ ...item, texto_frequencia: event.target.value, confirmada: false })
              }
            />
            <small className="mt-1 block text-xs font-normal text-muted-foreground">
              Horários explícitos (ex.: 08:00 e 20:00) e intervalos padrão são interpretados automaticamente; textos
              ambíguos exigem confirmação abaixo.
            </small>
          </label>
          <label className={`${checkOptionCls} sm:col-span-2`}>
            <input
              type="checkbox"
              className={checkboxCls}
              checked={item.confirmada}
              onChange={(event) => change({ ...item, confirmada: event.target.checked })}
            />
            Confirmo a redação original quando a frequência não puder ser interpretada automaticamente
          </label>
        </div>
      )}

      {item.horarios.length > 0 && (
        <div className={`${fieldGrid} mt-3`}>
          {item.horarios.map((time, i) => (
            <div className="grid gap-1.5" key={i}>
              <Field
                label={`Horário ${i + 1} (24h HH:MM)`}
                type="text"
                inputMode="numeric"
                placeholder="HH:MM"
                maxLength={5}
                pattern="([01][0-9]|2[0-3]):[0-5][0-9]"
                title="Informe o horário no formato 24h (HH:MM)"
                required
                value={time}
                onChange={(val) =>
                  change({ ...item, horarios: item.horarios.map((old, n) => (n === i ? maskTime24(val) : old)) })
                }
              />
              <button
                type="button"
                className={btnCompact}
                onClick={() =>
                  change({
                    ...item,
                    horarios: item.horarios.filter((_, n) => n !== i),
                  })
                }
              >
                Remover horário {i + 1}
              </button>
            </div>
          ))}
        </div>
      )}

      <div className={actionsRow}>
        <button
          type="button"
          className={btnSecondary}
          disabled={item.horarios.length >= 24}
          onClick={() => change({ ...item, horarios: [...item.horarios, ""] })}
        >
          + Adicionar horário
        </button>
        <button type="button" className={btnSecondary} onClick={remove}>
          Remover concomitante {index + 1}
        </button>
      </div>
    </fieldset>
  );
}

export function ConcomitantForm({
  value,
  options = DEFAULT_CONCOMITANT_OPTIONS,
  labelMap,
  change,
}: {
  value: Concomitants;
  options?: ConcomitantOptions;
  labelMap: Record<string, string>;
  change: (value: Concomitants) => void;
}) {
  return (
    <>
      <Field
        label="Situação do uso concomitante"
        value={value.estado}
        options={options.estados}
        labelMap={labelMap}
        onChange={(estado) =>
          change({
            estado: estado || "nao_informado",
            itens: estado === "em_uso" ? value.itens : [],
          })
        }
      />
      {value.estado === "em_uso" && (
        <>
          {value.itens.map((item, index) => (
            <ConcomitantFields
              key={index}
              item={item}
              options={options}
              labelMap={labelMap}
              index={index}
              change={(next) =>
                change({ ...value, itens: value.itens.map((old, i) => (i === index ? next : old)) })
              }
              remove={() => change({ ...value, itens: value.itens.filter((_, i) => i !== index) })}
            />
          ))}
          <button
            type="button"
            className={`${btnSecondary} mt-3`}
            disabled={value.itens.length >= 40}
            onClick={() => change({ ...value, itens: [...value.itens, { ...newItem }] })}
          >
            + Adicionar concomitante
          </button>
        </>
      )}
    </>
  );
}

export function concomitantSummary(value: Concomitants, labelMap: Record<string, string>) {
  return value.estado === "em_uso"
    ? `${value.itens.length} item(ns) em uso`
    : (labelMap[value.estado] ?? value.estado);
}

export function ConcomitantReview({
  value,
  labelMap,
}: {
  value: Concomitants;
  labelMap: Record<string, string>;
}) {
  return (
    <>
      <p className="my-1">{concomitantSummary(value, labelMap)}</p>
      {value.itens.map((item, i) => {
        const dose = [item.quantidade_por_tomada, item.unidade_tomada].filter(Boolean).join(" ");
        const allTimes = item.horarios.length ? item.horarios : (item.horarios_sugeridos ?? []);
        return (
          <details key={i} open className="my-2 rounded-lg border border-border bg-surface-soft p-3">
            <summary className="cursor-pointer font-bold">{item.entrada_original}</summary>
            <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 text-sm sm:grid-cols-[12rem_1fr]">
              <dt className="font-bold text-muted-foreground">Categoria</dt>
              <dd className="m-0">{labelMap[item.categoria] ?? item.categoria}</dd>
              <dt className="font-bold text-muted-foreground">Identificação</dt>
              <dd className="m-0">{item.catalogo ? catalogLabel(item.catalogo) : "Registro manual"}</dd>
              <dt className="font-bold text-muted-foreground">Concentração</dt>
              <dd className="m-0">{item.concentracao || "Não informada"}</dd>
              {dose && (
                <>
                  <dt className="font-bold text-muted-foreground">Quantidade por tomada</dt>
                  <dd className="m-0">{dose}</dd>
                </>
              )}
              <dt className="font-bold text-muted-foreground">Horários</dt>
              <dd className="m-0">{allTimes.join(", ") || "Não informados"}</dd>
              <dt className="font-bold text-muted-foreground">Frequência</dt>
              <dd className="m-0">
                {item.texto_frequencia || labelMap[item.frequencia] || item.frequencia}
                {item.tipo_aprazamento ? ` (${labelMap[item.tipo_aprazamento] ?? item.tipo_aprazamento})` : ""}
              </dd>
            </dl>
          </details>
        );
      })}
    </>
  );
}
