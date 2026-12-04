import { ChecklistItem, DiagnosisMeta, EtapaMeta, Step, Visit } from "./models";

export type NavigationDestination = "current" | "correct" | "advance";

export type StepNavigationIntent =
  | { kind: "noop" }
  | { kind: "focus-current" }
  | { kind: "correct"; target: Step }
  | { kind: "advance"; target: Step }
  | { kind: "prompt-unsaved"; target: Step; destination: NavigationDestination };

export type DiffRow = {
  campo: string;
  antes: string;
  depois: string;
};

const FIELD_LABELS: Record<string, string> = {
  tipo: "Tipo de cuidado",
  situacao: "Situação do tratamento",
  esquema: "Esquema informado",
  idade: "Idade (anos)",
  peso: "Peso (kg)",
  documentos: "Documentos",
  prescricao: "Prescrição",
  prescritor: "Prescritor",
  emissao: "Data de emissão",
  vias: "Número de vias",
  validade_profissional: "Validade avaliada",
  medicamentos: "Medicamentos",
  diagnostico: "Diagnóstico e fase",
  forma: "Forma clínica",
  gravidade: "Gravidade",
  sensibilidade: "Sensibilidade",
  fase: "Fase do tratamento",
  localizacoes: "Localização extrapulmonar",
  outra_localizacao: "Outra localização",
  concomitantes: "Concomitantes",
  estado: "Situação do uso concomitante",
  itens: "Itens concomitantes",
};

export function planStepNavigation(params: {
  steps: Step[];
  currentStep: Step;
  activeStep: Step;
  targetStep: Step;
  hasUnsavedChanges: boolean;
}): StepNavigationIntent {
  const { steps, currentStep, activeStep, targetStep, hasUnsavedChanges } = params;
  if (targetStep === activeStep) return { kind: "noop" };
  const currentIndex = steps.indexOf(currentStep);
  const targetIndex = steps.indexOf(targetStep);
  if (currentIndex < 0 || targetIndex < 0) return { kind: "noop" };

  const destination: NavigationDestination =
    targetIndex === currentIndex
      ? "current"
      : targetIndex < currentIndex
        ? "correct"
        : "advance";

  if (hasUnsavedChanges) {
    return { kind: "prompt-unsaved", target: targetStep, destination };
  }
  if (destination === "current") return { kind: "focus-current" };
  if (destination === "correct") return { kind: "correct", target: targetStep };
  return { kind: "advance", target: targetStep };
}

function formatItemSummary(item: unknown): string {
  if (!item || typeof item !== "object") return String(item ?? "");
  const record = item as Record<string, unknown>;
  if (typeof record.entrada_original === "string") {
    const parts = [record.entrada_original.trim()];
    if (typeof record.concentracao === "string" && record.concentracao) parts.push(record.concentracao);
    return parts.filter(Boolean).join(" · ");
  }
  if (typeof record.nome === "string") {
    const parts = [record.nome || "Sem nome"];
    if (typeof record.concentracao === "string" && record.concentracao) parts.push(record.concentracao);
    return parts.join(" · ");
  }
  return JSON.stringify(record);
}

export function formatReadableValue(value: unknown, labelMap: Record<string, string>): string {
  if (value === null || value === undefined || value === "") return "Não informado";
  if (typeof value === "boolean") return value ? "Sim" : "Não";
  if (typeof value === "number") return String(value);
  if (typeof value === "string") return labelMap[value] ?? value;
  if (Array.isArray(value)) {
    if (!value.length) return "Nenhum item";
    if (value.every((entry) => typeof entry === "string")) {
      return value.map((entry) => labelMap[entry] ?? entry).join(", ");
    }
    return `${value.length} item(ns): ${value.map(formatItemSummary).join("; ")}`;
  }
  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, val]) => val !== "" && val !== null && val !== undefined && (!Array.isArray(val) || val.length > 0))
      .map(([k, val]) => `${FIELD_LABELS[k] ?? labelMap[k] ?? k}: ${formatReadableValue(val, labelMap)}`);
    return entries.length ? entries.join(" · ") : "Não informado";
  }
  return String(value);
}

function isBeforeAfter(value: unknown): value is { antes: unknown; depois: unknown } {
  return Boolean(value && typeof value === "object" && "antes" in value && "depois" in value);
}

export function formatDiffEntries(
  campos: Record<string, unknown>,
  labelMap: Record<string, string>,
): DiffRow[] {
  const rows: DiffRow[] = [];
  for (const [key, value] of Object.entries(campos)) {
    const sectionLabel = FIELD_LABELS[key] ?? labelMap[key] ?? key;
    if (isBeforeAfter(value)) {
      rows.push({
        campo: sectionLabel,
        antes: formatReadableValue(value.antes, labelMap),
        depois: formatReadableValue(value.depois, labelMap),
      });
    } else if (value && typeof value === "object") {
      for (const [subKey, subVal] of Object.entries(value as Record<string, unknown>)) {
        const subLabel = FIELD_LABELS[subKey] ?? labelMap[subKey] ?? subKey;
        if (isBeforeAfter(subVal)) {
          rows.push({
            campo: `${sectionLabel} · ${subLabel}`,
            antes: formatReadableValue(subVal.antes, labelMap),
            depois: formatReadableValue(subVal.depois, labelMap),
          });
        }
      }
    }
  }
  return rows;
}

export function buildLocalDiff(
  visit: Visit,
  saved: Visit,
  fields: string[],
  labelMap: Record<string, string>,
): DiffRow[] {
  const diff: Record<string, unknown> = {};
  for (const field of fields as (keyof Visit)[]) {
    const before = saved[field];
    const after = visit[field];
    if (JSON.stringify(before) === JSON.stringify(after)) continue;
    if (
      before &&
      after &&
      typeof before === "object" &&
      typeof after === "object" &&
      !Array.isArray(before) &&
      !Array.isArray(after)
    ) {
      const bObj = before as Record<string, unknown>;
      const aObj = after as Record<string, unknown>;
      const sub: Record<string, { antes: unknown; depois: unknown }> = {};
      for (const k of new Set([...Object.keys(bObj), ...Object.keys(aObj)])) {
        if (JSON.stringify(bObj[k]) !== JSON.stringify(aObj[k])) {
          sub[k] = { antes: bObj[k], depois: aObj[k] };
        }
      }
      if (Object.keys(sub).length) diff[field] = sub;
    } else {
      diff[field] = { antes: before, depois: after };
    }
  }
  return formatDiffEntries(diff, labelMap);
}

export function maskBrDate(raw: string): string {
  const digits = raw.replace(/\D/g, "").slice(0, 8);
  if (digits.length <= 2) return digits;
  if (digits.length <= 4) return `${digits.slice(0, 2)}/${digits.slice(2)}`;
  return `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`;
}

export function maskTime24(raw: string): string {
  const digits = raw.replace(/\D/g, "").slice(0, 4);
  if (digits.length <= 2) return digits;
  return `${digits.slice(0, 2)}:${digits.slice(2)}`;
}

export function summarizeStepAnswer(
  etapa: EtapaMeta,
  visit: Visit,
  labelMap: Record<string, string>,
  checklist: ChecklistItem[] = [],
  diagnosisMeta?: DiagnosisMeta,
): string {
  const parts: string[] = [];
  if (etapa.campos.includes("tipo")) {
    const core = [labelMap[visit.tipo] ?? visit.tipo, labelMap[visit.situacao] ?? visit.situacao, visit.esquema]
      .filter(Boolean)
      .join(" · ");
    if (core) parts.push(core);
  }
  if (etapa.campos.includes("idade") || etapa.campos.includes("peso")) {
    parts.push(`Idade: ${visit.idade ?? "não informada"} · Peso (kg): ${visit.peso ?? "não informado"}`);
  }
  if (etapa.campos.includes("diagnostico")) {
    const meta = diagnosisMeta ?? visit.opcoes.diagnostico_meta;
    if (meta?.percursos_sem_diagnostico.includes(visit.tipo)) {
      parts.push(`${labelMap[visit.tipo] ?? visit.tipo} · ${labelMap.preventivo ?? "Percurso preventivo"}`);
    } else {
      const d = visit.diagnostico;
      const entries = [d.forma, ...(d.localizacoes ?? []), d.gravidade, d.sensibilidade, d.fase];
      if (d.outra_localizacao) entries.push(d.outra_localizacao);
      const text = entries.filter((x): x is string => Boolean(x)).map((x) => labelMap[x] ?? x).join(" · ");
      parts.push(text || "Diagnóstico e fase não informados");
    }
  }
  if (etapa.campos.includes("documentos")) {
    const items = checklist.length ? checklist : (visit.opcoes.checklist ?? []);
    parts.push(
      items
        .map((item) => `${item.rotulo}: ${labelMap[visit.documentos[item.codigo]] ?? visit.documentos[item.codigo]}`)
        .join(" · "),
    );
  }
  if (etapa.campos.includes("prescricao")) {
    parts.push(`${visit.prescricao.medicamentos.length} medicamento(s) registrado(s)`);
  }
  if (etapa.campos.includes("concomitantes")) {
    parts.push(
      visit.concomitantes.estado === "em_uso"
        ? `${visit.concomitantes.itens.length} item(ns) em uso`
        : (labelMap[visit.concomitantes.estado] ?? visit.concomitantes.estado),
    );
  }
  return parts.join(" — ") || "Etapa registrada";
}
