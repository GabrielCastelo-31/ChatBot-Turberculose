/** Modelos e rótulos puros do domínio assistencial (sem dependências de React ou HTTP). */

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
  codigo: string;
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

export type VisitOptions = {
  tipos?: Kind[];
  esquemas?: string[];
  esquemas_por_percurso?: Record<string, string[]>;
  checklist?: ChecklistItem[];
  diagnostico?: Record<string, string[]>;
  diagnostico_meta?: DiagnosisMeta;
  perfil_revisao?: string;
  concomitantes?: ConcomitantOptions;
  medicamentos?: Record<string, string[]>;
  formas?: string[];
};

export type StageContext = {
  etapa: Step;
  etapa_atual: EtapaMeta;
  proxima_etapa: Step | null;
  campos: string[];
  acoes: Step[];
  opcoes: VisitOptions;
};

export type Visit = {
  id: string;
  tipo: Kind;
  situacao: string;
  roteiro: string;
  etapa: Step;
  etapa_atual: EtapaMeta;
  proxima_etapa: Step | null;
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
  opcoes: VisitOptions;
  campos: string[];
  acoes: Step[];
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
