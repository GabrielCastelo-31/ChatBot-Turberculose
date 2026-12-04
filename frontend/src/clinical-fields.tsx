import React, { useEffect, useState } from "react";
import { Field } from "./fields";
import { maskTime24 } from "./navigation";
import {
  api,
  CmedPresentation,
  CmedProduct,
  Concomitant,
  ConcomitantOptions,
  Concomitants,
  Diagnosis,
  DiagnosisMeta,
  Presentation,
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
  apresentacao_id: null,
  concentracao: "",
  quantidade_por_tomada: "",
  unidade_tomada: "",
  horarios: [],
  frequencia: "NAO_INFORMADA",
  texto_frequencia: "",
  confirmada: false,
  catalogo: null,
};

function presentationLabel(value: Presentation) {
  const ingredients = value.substancias.map((item) => item.nome).join(" + ");
  return [value.produto, ingredients && `(${ingredients})`, value.concentracao, value.forma, value.via]
    .filter(Boolean)
    .join(" · ");
}

function toSelectedPresentation(product: CmedProduct, pres: CmedPresentation): Presentation {
  return {
    id: pres.id,
    produto: product.produto,
    tipo: product.tipo,
    concentracao: pres.concentracao,
    forma: pres.forma,
    via: pres.via,
    substancias: product.substancias,
  };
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
  const [products, setProducts] = useState<CmedProduct[]>([]);
  const [status, setStatus] = useState("");
  const [manual, setManual] = useState(false);
  const term = item.entrada_original.trim();
  const canSearch = !manual && item.categoria === "medicamento" && !item.apresentacao_id && term.length >= 3;

  useEffect(() => {
    if (!canSearch) return;
    let active = true;
    const timer = window.setTimeout(() => {
      setStatus("Buscando no catálogo CMED…");
      api<CmedProduct[]>("catalogo/cmed?q=" + encodeURIComponent(term))
        .then((matches) => {
          if (!active) return;
          setProducts(matches);
          setStatus(
            matches.length
              ? `${matches.length} produto(s) encontrado(s). Selecione a apresentação correspondente.`
              : "Nenhum produto encontrado na base CMED. Você pode registrar manualmente.",
          );
        })
        .catch((error: Error) => {
          if (active) {
            setProducts([]);
            setStatus(error.message);
          }
        });
    }, 275);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [canSearch, term]);

  function changeSearch(entrada_original: string) {
    setProducts([]);
    setStatus("");
    change({
      ...item,
      entrada_original,
      apresentacao_id: null,
      catalogo: null,
      concentracao:
        item.catalogo && item.catalogo.concentracao && item.concentracao === item.catalogo.concentracao
          ? ""
          : item.concentracao,
    });
  }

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
            setManual(false);
            setProducts([]);
            setStatus("");
            change({
              ...item,
              categoria: categoria as Concomitant["categoria"],
              apresentacao_id: null,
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
            placeholder={item.categoria === "medicamento" ? "Digite ao menos 3 letras para buscar na CMED" : "Informe o nome"}
            onChange={(event) => changeSearch(event.target.value)}
          />
        </label>
      </div>

      {item.catalogo && (
        <div className="my-3 flex flex-wrap items-center justify-between gap-3 rounded-[0.6rem] border border-success-border bg-success-bg px-3.5 py-3 text-success-fg">
          <div>
            <strong>Apresentação vinculada</strong>
            <p className="mt-1 mb-0">{presentationLabel(item.catalogo)}</p>
          </div>
          <button
            type="button"
            className={btnCompact}
            onClick={() => {
              setManual(false);
              change({ ...item, apresentacao_id: null, catalogo: null });
            }}
          >
            Trocar seleção
          </button>
        </div>
      )}

      {canSearch && (
        <div className="my-3">
          <p role="status" className="text-sm text-muted-foreground">
            {status}
          </p>
          {products.length > 0 && (
            <ul
              className="mt-2 mb-0 flex max-h-80 list-none flex-col gap-2.5 overflow-y-auto p-0"
              aria-label="Produtos encontrados no catálogo CMED"
            >
              {products.map((product) => {
                const dcb = product.substancias.map((s) => s.nome).join(" + ");
                return (
                  <li
                    className="rounded-[0.65rem] border border-[#cbdce0] bg-[#f9fcfc] px-3.5 py-2.5"
                    key={product.produto_id}
                  >
                    <div className="mb-2 flex flex-col gap-0.5">
                      <strong>{product.produto}</strong>
                      {dcb && <span className="text-sm font-semibold text-[#1c4e5b]">{dcb}</span>}
                      <span className="text-xs text-muted-foreground">
                        {product.tipo}
                        {!product.comercializado ? " · Sem comercialização recente" : ""}
                        {product.restricao_hospitalar ? " · Restrição hospitalar" : ""}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {product.apresentacoes.map((pres) => (
                        <button
                          key={pres.id}
                          type="button"
                          className={`${btnCompact} text-left text-xs`}
                          onClick={() => {
                            const selected = toSelectedPresentation(product, pres);
                            setProducts([]);
                            setStatus("");
                            change({
                              ...item,
                              apresentacao_id: pres.id,
                              catalogo: selected,
                              concentracao: pres.concentracao || item.concentracao,
                            });
                          }}
                        >
                          {[pres.concentracao || "Concentração a informar", pres.forma, pres.via]
                            .filter(Boolean)
                            .join(" · ")}
                        </button>
                      ))}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      {item.categoria === "medicamento" && !item.catalogo && (
        <div className="mt-2.5 mb-3.5 flex flex-col items-start gap-1.5">
          <button
            type="button"
            className={btnCompact}
            onClick={() => {
              setManual(!manual);
              setProducts([]);
              setStatus("");
            }}
          >
            {manual ? "Buscar no catálogo CMED" : "Não encontrei na lista · registrar manualmente"}
          </button>
          {manual && (
            <small className="text-xs text-muted-foreground">
              Registro manual sinalizado para conferência do princípio ativo.
            </small>
          )}
        </div>
      )}

      <div className={fieldGrid}>
        <Field
          label="Concentração informada"
          value={item.concentracao}
          onChange={(concentracao) => change({ ...item, concentracao })}
        />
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
        <Field
          label="Unidade da tomada (opcional)"
          value={item.unidade_tomada ?? ""}
          onChange={(unidade_tomada) => change({ ...item, unidade_tomada })}
        />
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
              <dd className="m-0">{item.catalogo ? presentationLabel(item.catalogo) : "Registro manual"}</dd>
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
