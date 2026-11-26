export type Step = "dados" | "documentos" | "prescricao" | "revisao";
export type Kind = "tb" | "iltb";
export type Summary = { id: string; tipo: Kind; situacao: string };
export const medicationLabels = {
  nome: "Nome",
  forma: "Forma farmacêutica",
  concentracao: "Concentração",
  dose: "Dose prescrita",
  frequencia: "Frequência",
  duracao: "Duração",
  horario_prescrito: "Horário prescrito",
  horario_planejado: "Horário planejado",
};
export type Med = Record<keyof typeof medicationLabels, string>;
export const emptyMed: Med = {
  nome: "",
  forma: "",
  concentracao: "",
  dose: "",
  frequencia: "",
  duracao: "",
  horario_prescrito: "",
  horario_planejado: "",
};
export const documentLabels = {
  foto: "Documento com foto",
  sus: "Cartão do SUS",
  prescricao: "Prescrição",
};
export type Visit = Summary & {
  etapa: Step;
  idade: number | string | null;
  peso: number | string | null;
  esquema: string;
  documentos: Record<keyof typeof documentLabels, string>;
  prescricao: {
    prescritor: string;
    emissao: string;
    vias: string | number | null;
    validade_profissional: string;
    medicamentos: Med[];
  };
  opcoes: {
    tipos: Kind[];
    esquemas: string[];
    medicamentos: Record<string, string[]>;
    formas: string[];
  };
  campos: string[];
  acoes: Step[];
  contexto_demo: { ator: string; unidade: string };
  revisao: { pendencias: string[]; limitacoes: string[] };
};
export const labels: Record<string, string> = {
  tb: "TB ativa",
  iltb: "ILTB",
  inicio: "Iniciando",
  curso: "Em curso",
  concluido: "Concluído",
  presente: "Presente",
  ausente: "Ausente",
  incompleto: "Incompleto",
  nao_informado: "Não informado",
  pendente: "Pendente de avaliação",
  regular: "Regular",
  irregular: "Irregular",
  abertura: "Início",
  dados: "Dados mínimos",
  documentos: "Documentos",
  prescricao: "Prescrição",
  revisao: "Revisão",
};
// Conserva a chave somente enquanto a resposta da gravação estiver incerta.
let pending: { signature: string; key: string } | undefined;
export async function api<T>(
  path: string,
  method = "GET",
  data?: unknown,
): Promise<T> {
  const body = data ? JSON.stringify(data) : undefined;
  const signature = JSON.stringify([method, path, body]);
  if (body && pending?.signature !== signature) {
    pending = { signature, key: crypto.randomUUID() };
  }
  const r = await fetch("/api/" + path, {
    method,
    headers: data ? { "Content-Type": "application/json", "Idempotency-Key": pending!.key } : undefined,
    body,
  });
  if (!r.ok) {
    const message = await r.json().catch(() => ({}));
    throw new Error(message.erro || "Falha na comunicação com o servidor.");
  }
  const result = await r.json();
  if (body) pending = undefined;
  return result;
}
