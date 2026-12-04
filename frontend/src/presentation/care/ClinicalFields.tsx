import React, { useEffect, useId, useState } from "react";
import { CheckCircle2, Clock, MapPin, Plus, Search, Tablets, Trash2 } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/adapters/http/client";
import {
  CatalogPresentations,
  CatalogResolved,
  CatalogSearchResult,
  CatalogSuggestion,
  Concomitant,
  ConcomitantOptions,
  Concomitants,
  Diagnosis,
  DiagnosisMeta,
} from "@/domain/models";
import { maskTime24 } from "@/domain/navigation";
import { Field } from "./PrescriptionFields";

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
      <p className="text-sm text-foreground">
        {labelMap[kind] ?? kind} — {labelMap.preventivo ?? "Percurso preventivo"}.
      </p>
    );
  }
  const locations = value.localizacoes ?? [];
  const showsLocations = meta.formas_com_localizacao.includes(value.forma ?? "");
  const freeLocation = meta.localizacao_livre;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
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
        <Card size="sm" className="bg-muted/30">
          <CardHeader className="border-b">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold">
              <MapPin className="size-4 text-primary" aria-hidden="true" />
              Localização extrapulmonar
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {(options.localizacoes ?? []).map((location) => {
              const checkboxId = `loc-${location}`;
              return (
                <div className="flex items-center gap-2.5" key={location}>
                  <Checkbox
                    id={checkboxId}
                    checked={locations.includes(location)}
                    onCheckedChange={(checked) => {
                      const isChecked = checked === true;
                      change({
                        ...value,
                        localizacoes: isChecked
                          ? [...locations, location]
                          : locations.filter((part) => part !== location),
                        ...(!isChecked && location === freeLocation ? { outra_localizacao: "" } : {}),
                      });
                    }}
                  />
                  <Label htmlFor={checkboxId} className="cursor-pointer font-medium">
                    {labelMap[location] ?? location}
                  </Label>
                </div>
              );
            })}
            {freeLocation && locations.includes(freeLocation) && (
              <div className="sm:col-span-2">
                <Field
                  label="Descreva a outra localização"
                  value={value.outra_localizacao ?? ""}
                  onChange={(outra_localizacao) => change({ ...value, outra_localizacao })}
                />
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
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
  const nameId = useId();
  const concId = useId();
  const unitId = useId();
  const customFreqId = useId();
  const confirmId = useId();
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
    <Card size="sm" className="bg-muted/30">
      <CardHeader className="border-b">
        <CardTitle className="flex items-center gap-2 text-sm font-semibold">
          <Tablets className="size-4 text-primary" aria-hidden="true" />
          Concomitante {index + 1}
        </CardTitle>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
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
          <div className="min-w-0 space-y-2">
            <Label htmlFor={nameId}>
              {item.categoria === "medicamento" && (
                <Search className="size-4 text-muted-foreground" aria-hidden="true" />
              )}
              Nome informado
            </Label>
            <Input
              id={nameId}
              className="bg-background"
              value={item.entrada_original}
              maxLength={200}
              required
              autoComplete="off"
              list={item.categoria === "medicamento" ? datalistId : undefined}
              placeholder={
                item.categoria === "medicamento"
                  ? "Sigla, genérico ou comercial (ex.: DTG, Pantoprazol, Glifage)"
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
          </div>
        </div>

        {item.categoria === "medicamento" && activeCatalog && (
          <Alert className="border-success-border bg-success-bg text-success-fg">
            <CheckCircle2 />
            <AlertDescription className="text-success-fg">
              <strong className="font-semibold">Princípio ativo identificado:</strong> {catalogLabel(activeCatalog)}
            </AlertDescription>
          </Alert>
        )}

        {item.categoria === "medicamento" && canSearch && suggestions.length > 0 && !activeCatalog && (
          <div className="flex flex-wrap gap-2" role="group" aria-label="Sugestões do catálogo">
            {suggestions.slice(0, 8).map((s) => (
              <Button
                key={`${s.tipo_termo}-${s.termo}`}
                type="button"
                variant="outline"
                size="xs"
                className="h-auto py-1.5 text-left"
                onClick={() => pickSuggestion(s)}
              >
                <span className="font-semibold">{s.termo}</span>
                <span className="text-muted-foreground">{s.principio_ativo}</span>
                <Badge variant="secondary" className="ml-0.5 text-[10px]">
                  {TERM_KIND_LABEL[s.tipo_termo]}
                </Badge>
              </Button>
            ))}
          </div>
        )}

        {status && (
          <p role="status" className="text-xs text-muted-foreground">
            {status}
          </p>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="min-w-0 space-y-2">
            <Label htmlFor={concId}>Concentração informada</Label>
            <Input
              id={concId}
              className="bg-background"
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
          </div>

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

          <div className="min-w-0 space-y-2">
            <Label htmlFor={unitId}>Unidade da tomada (opcional)</Label>
            <Input
              id={unitId}
              className="bg-background"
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
          </div>
        </div>

        {item.frequencia === "CUSTOM_TEXT" && (
          <div className="space-y-3 rounded-lg border bg-background p-3.5">
            <div className="space-y-2">
              <Label htmlFor={customFreqId}>Descreva a frequência relatada</Label>
              <Textarea
                id={customFreqId}
                value={item.texto_frequencia}
                maxLength={240}
                required
                placeholder="Ex.: 08:00 e 20:00 · 1x por semana às segundas · dias alternados"
                onChange={(event) =>
                  change({ ...item, texto_frequencia: event.target.value, confirmada: false })
                }
              />
              <p className="text-xs text-muted-foreground">
                Horários explícitos (ex.: 08:00 e 20:00) e intervalos padrão são interpretados automaticamente; textos
                ambíguos exigem confirmação abaixo.
              </p>
            </div>
            <div className="flex items-start gap-2.5">
              <Checkbox
                id={confirmId}
                checked={item.confirmada}
                onCheckedChange={(checked) => change({ ...item, confirmada: checked === true })}
              />
              <Label htmlFor={confirmId} className="cursor-pointer leading-snug font-normal">
                Confirmo a redação original quando a frequência não puder ser interpretada automaticamente
              </Label>
            </div>
          </div>
        )}

        {item.horarios.length > 0 && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {item.horarios.map((time, i) => (
              <div className="space-y-2" key={i}>
                <Field
                  label={`Horário ${i + 1} (24h HH:MM)`}
                  icon={<Clock className="size-4 text-muted-foreground" aria-hidden="true" />}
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
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="text-destructive hover:text-destructive"
                  onClick={() =>
                    change({
                      ...item,
                      horarios: item.horarios.filter((_, n) => n !== i),
                    })
                  }
                >
                  <Trash2 data-icon="inline-start" />
                  Remover horário {i + 1}
                </Button>
              </div>
            ))}
          </div>
        )}
      </CardContent>

      <CardFooter className="flex-wrap justify-end gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={item.horarios.length >= 24}
          onClick={() => change({ ...item, horarios: [...item.horarios, ""] })}
        >
          <Clock data-icon="inline-start" />
          Adicionar horário
        </Button>
        <Button type="button" variant="destructive" size="sm" onClick={remove}>
          <Trash2 data-icon="inline-start" />
          Remover concomitante {index + 1}
        </Button>
      </CardFooter>
    </Card>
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
    <div className="space-y-4">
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
        <div className="space-y-4">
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
          <Button
            type="button"
            variant="outline"
            disabled={value.itens.length >= 40}
            onClick={() => change({ ...value, itens: [...value.itens, { ...newItem }] })}
          >
            <Plus data-icon="inline-start" />
            Adicionar concomitante
          </Button>
        </div>
      )}
    </div>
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
    <div className="space-y-2">
      <p className="text-sm text-foreground">{concomitantSummary(value, labelMap)}</p>
      {value.itens.map((item, i) => {
        const dose = [item.quantidade_por_tomada, item.unidade_tomada].filter(Boolean).join(" ");
        const allTimes = item.horarios.length ? item.horarios : (item.horarios_sugeridos ?? []);
        return (
          <details key={i} open className="rounded-lg border bg-muted/30 p-3">
            <summary className="cursor-pointer text-sm font-semibold">{item.entrada_original}</summary>
            <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 text-sm sm:grid-cols-[12rem_1fr]">
              <dt className="font-medium text-muted-foreground">Categoria</dt>
              <dd className="m-0">{labelMap[item.categoria] ?? item.categoria}</dd>
              <dt className="font-medium text-muted-foreground">Identificação</dt>
              <dd className="m-0">{item.catalogo ? catalogLabel(item.catalogo) : "Registro manual"}</dd>
              <dt className="font-medium text-muted-foreground">Concentração</dt>
              <dd className="m-0">{item.concentracao || "Não informada"}</dd>
              {dose && (
                <>
                  <dt className="font-medium text-muted-foreground">Quantidade por tomada</dt>
                  <dd className="m-0">{dose}</dd>
                </>
              )}
              <dt className="font-medium text-muted-foreground">Horários</dt>
              <dd className="m-0 tabular-nums">{allTimes.join(", ") || "Não informados"}</dd>
              <dt className="font-medium text-muted-foreground">Frequência</dt>
              <dd className="m-0">
                {item.texto_frequencia || labelMap[item.frequencia] || item.frequencia}
                {item.tipo_aprazamento ? ` (${labelMap[item.tipo_aprazamento] ?? item.tipo_aprazamento})` : ""}
              </dd>
            </dl>
          </details>
        );
      })}
    </div>
  );
}
