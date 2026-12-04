export type Step = string;
export type Kind = string;

export type Summary = {
  id: string;
  tipo: Kind;
  situacao: string;
  etapa: Step;
  rotulo_percurso: string;
  rotulo_etapa: string;
};

export type EtapaMeta = {
  codigo: Step;
  rotulo: string;
  descricao: string;
  campos: string[];
  permite_rag: boolean;
};

export type ChecklistItem = {
  codigo: string;
  rotulo: string;
};

export type RoteiroOpening = {
  doenca: string;
  esquemas: Record<string, string[]>;
  etapas: EtapaMeta[];
  checklist: ChecklistItem[];
  rotulos: Record<string, string>;
};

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

export type Diagnosis = {
  forma: string;
  gravidade: string;
  sensibilidade: string;
  fase: string;
  localizacoes: string[];
  outra_localizacao: string;
};

export type DiagnosisMeta = {
  percursos_sem_diagnostico: string[];
  formas_com_localizacao: string[];
  localizacao_livre: string;
};

export type ConcomitantOptions = {
  estados: string[];
  categorias: string[];
  frequencias: string[];
};

export type CatalogSuggestion = {
  termo: string;
  tipo_termo: "sigla" | "generico" | "comercial";
  principio_ativo: string;
  origem: "curado" | "cmed";
  comercializado: boolean;
  hospitalar: boolean;
};

export type CatalogPresentations = {
  nivel: "generico" | "comercial";
  principio_ativo: string;
  concentracoes: string[];
  unidades: string[];
};

export type CatalogResolved = {
  termo: string;
  tipo_termo: "sigla" | "generico" | "comercial";
  principio_ativo: string;
  origem: "curado" | "cmed";
};

export type CatalogSearchResult = {
  sugestoes: CatalogSuggestion[];
  apresentacoes: CatalogPresentations | null;
  resolvido: CatalogResolved | null;
};

export type Concomitant = {
  categoria: "medicamento" | "alimento" | "produto_saude";
  entrada_original: string;
  concentracao: string;
  quantidade_por_tomada: string;
  unidade_tomada: string;
  horarios: string[];
  frequencia: string;
  texto_frequencia: string;
  confirmada: boolean;
  catalogo: CatalogResolved | null;
  horarios_sugeridos?: string[];
  ancoras_agenda?: string[];
  tipo_aprazamento?: string | null;
  tomadas_por_dia?: number | null;
};

export type Concomitants = {
  estado: string;
  itens: Concomitant[];
};

export type CorrectionEvent = {
  ator: string;
  unidade: string;
  em: string;
  alteracao: {
    revisao: number;
    etapa: string;
    campos: Record<string, unknown>;
  };
};

export type Visit = {
  id: string;
  tipo: Kind;
  situacao: string;
  roteiro: string;
  etapa: Step;
  idade: number | string | null;
  peso: number | string | null;
  esquema: string;
  documentos: Record<string, string>;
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
    esquemas_por_percurso: Record<string, string[]>;
    diagnostico?: Record<string, string[]>;
    diagnostico_meta?: DiagnosisMeta;
    perfil_revisao?: string;
    concomitantes?: ConcomitantOptions;
    medicamentos: Record<string, string[]>;
    formas: string[];
  };
  campos: string[];
  acoes: Step[];
  etapas: EtapaMeta[];
  checklist: ChecklistItem[];
  rotulos: Record<string, string>;
  diagnostico: Partial<Diagnosis>;
  concomitantes: Concomitants;
  revisao_registro: number;
  revisao: { pendencias: string[]; limitacoes: string[] };
};

export const labels: Record<string, string> = {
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
  abertura: "Abertura",
};

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

// Conserva a chave somente enquanto a resposta da gravação estiver incerta.
let pending: { signature: string; key: string } | undefined;
let refreshing: Promise<boolean> | undefined;

export function clearPendingRequest() {
  pending = undefined;
}

function readCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  const match = document.cookie.split("; ").find((entry) => entry.startsWith(name + "="));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : undefined;
}

function buildHeaders(path: string, method: string, hasBody: boolean): Record<string, string> | undefined {
  const headers: Record<string, string> = {};
  if (hasBody) {
    headers["Content-Type"] = "application/json";
    headers["Idempotency-Key"] = pending!.key;
  }
  if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
    const csrf =
      path === "auth/refresh" || path === "auth/sair"
        ? (readCookie("tb_csrf_refresh") ?? readCookie("tb_csrf_access"))
        : readCookie("tb_csrf_access");
    if (csrf) headers["X-CSRF-TOKEN"] = csrf;
  }
  return Object.keys(headers).length ? headers : undefined;
}

async function tryRefresh(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      const csrf = readCookie("tb_csrf_refresh");
      if (csrf) headers["X-CSRF-TOKEN"] = csrf;
      const response = await fetch("/api/auth/refresh", { method: "POST", headers, body: "{}" });
      return response.ok;
    })()
      .catch(() => false)
      .finally(() => {
        refreshing = undefined;
      });
  }
  return refreshing;
}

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
  const hasBody = Boolean(data);
  let r = await fetch("/api/" + path, {
    method,
    headers: buildHeaders(path, method, hasBody),
    body,
  });
  const canRefresh =
    path !== "auth/refresh" &&
    path !== "auth/sair" &&
    path !== "auth/solicitacoes" &&
    !(path === "auth/sessao" && method === "POST");
  if (r.status === 401 && canRefresh && (await tryRefresh())) {
    r = await fetch("/api/" + path, {
      method,
      headers: buildHeaders(path, method, hasBody),
      body,
    });
  }
  if (!r.ok) {
    const message = await r.json().catch(() => ({}));
    throw new ApiError(message.erro || "Falha na comunicação com o servidor.", r.status);
  }
  const result = await r.json();
  if (body) pending = undefined;
  return result;
}
