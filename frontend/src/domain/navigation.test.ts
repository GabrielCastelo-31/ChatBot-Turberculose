import { describe, expect, it } from "vitest";
import {
  buildLocalDiff,
  formatDiffEntries,
  formatReadableValue,
  maskBrDate,
  maskTime24,
  planStepNavigation,
  summarizeStepAnswer,
} from "./navigation";
import { EtapaMeta, Visit } from "./models";

const STEPS = ["dados", "diagnostico", "documentos", "prescricao", "concomitantes", "revisao"];

const LABELS: Record<string, string> = {
  tb: "TB ativa",
  iltb: "ILTB",
  inicio: "Iniciando",
  presente: "Presente",
  ausente: "Ausente",
  nao_informado: "Não informado",
  nao_usa: "Não usa",
  em_uso: "Em uso",
  grave: "Grave",
  nao_grave: "Não grave",
  pleural: "Pleura",
  sensivel: "Sensível",
  preventivo: "Percurso preventivo",
  foto: "Documento com foto",
};

function makeVisit(overrides: Partial<Visit> = {}): Visit {
  return {
    id: "abc123",
    tipo: "tb",
    situacao: "inicio",
    roteiro: "tb-v2",
    etapa: "prescricao",
    etapa_atual: { codigo: "prescricao", rotulo: "Prescrição", descricao: "", campos: ["prescricao"], permite_rag: true },
    proxima_etapa: "concomitantes",
    idade: 34,
    peso: 68,
    esquema: "RHZE",
    documentos: { foto: "presente", sus: "ausente", prescricao: "nao_informado" },
    prescricao: {
      prescritor: "Dra. Ana",
      emissao: "01/11/2026",
      vias: 2,
      validade_profissional: "regular",
      medicamentos: [
        {
          nome: "Rifampicina",
          forma: "Cápsula",
          concentracao: "300 mg",
          dose: "600 mg",
          frequencia: "1x/dia",
          duracao: "6 meses",
          horario_prescrito: "08:00",
          horario_planejado: "08:00",
        },
      ],
    },
    opcoes: {
      tipos: ["tb", "iltb"],
      esquemas: ["RHZE"],
      esquemas_por_percurso: { tb: ["RHZE"], iltb: ["3HP"] },
      diagnostico_meta: {
        percursos_sem_diagnostico: ["iltb"],
        formas_com_localizacao: ["extrapulmonar", "mista"],
        localizacao_livre: "outra",
      },
      medicamentos: {},
      formas: [],
      checklist: [
        { codigo: "foto", rotulo: "Documento com foto" },
        { codigo: "sus", rotulo: "Cartão do SUS" },
      ],
    },
    campos: ["prescricao"],
    acoes: ["prescricao", "concomitantes", "revisao"],
    diagnostico: { forma: "extrapulmonar", localizacoes: ["pleural"], gravidade: "grave", sensibilidade: "sensivel" },
    concomitantes: {
      estado: "em_uso",
      itens: [
        {
          categoria: "medicamento",
          entrada_original: "losartana",
          concentracao: "50 MG",
          quantidade_por_tomada: "1",
          unidade_tomada: "comprimido",
          horarios: ["08:00"],
          frequencia: "1X_DIA",
          texto_frequencia: "",
          confirmada: false,
          catalogo: null,
        },
      ],
    },
    revisao_registro: 3,
    revisao: { pendencias: [], limitacoes: [] },
    ...overrides,
  };
}

describe("navegação do menu lateral fixo", () => {
  it("direciona corretamente para etapa anterior, atual, futura e ignorada", () => {
    expect(
      planStepNavigation({
        steps: STEPS,
        currentStep: "prescricao",
        activeStep: "prescricao",
        targetStep: "prescricao",
        hasUnsavedChanges: false,
      }),
    ).toEqual({ kind: "noop" });

    expect(
      planStepNavigation({
        steps: STEPS,
        currentStep: "prescricao",
        activeStep: "prescricao",
        targetStep: "inexistente",
        hasUnsavedChanges: false,
      }),
    ).toEqual({ kind: "noop" });

    expect(
      planStepNavigation({
        steps: STEPS,
        currentStep: "prescricao",
        activeStep: "prescricao",
        targetStep: "diagnostico",
        hasUnsavedChanges: false,
      }),
    ).toEqual({ kind: "correct", target: "diagnostico" });

    expect(
      planStepNavigation({
        steps: STEPS,
        currentStep: "prescricao",
        activeStep: "diagnostico",
        targetStep: "prescricao",
        hasUnsavedChanges: false,
      }),
    ).toEqual({ kind: "focus-current" });

    expect(
      planStepNavigation({
        steps: STEPS,
        currentStep: "prescricao",
        activeStep: "prescricao",
        targetStep: "revisao",
        hasUnsavedChanges: false,
      }),
    ).toEqual({ kind: "advance", target: "revisao" });
  });

  it("solicita decisão quando há alterações não salvas", () => {
    expect(
      planStepNavigation({
        steps: STEPS,
        currentStep: "prescricao",
        activeStep: "prescricao",
        targetStep: "dados",
        hasUnsavedChanges: true,
      }),
    ).toEqual({ kind: "prompt-unsaved", target: "dados", destination: "correct" });
  });
});

describe("formatação legível de diffs e resumos", () => {
  it("traduz valores simples, listas, objetos e estruturas de diff", () => {
    expect(formatReadableValue(null, LABELS)).toBe("Não informado");
    expect(formatReadableValue(true, LABELS)).toBe("Sim");
    expect(formatReadableValue(false, LABELS)).toBe("Não");
    expect(formatReadableValue(42, LABELS)).toBe("42");
    expect(formatReadableValue([], LABELS)).toBe("Nenhum item");
    expect(formatReadableValue(["pleural"], LABELS)).toBe("Pleura");
    expect(formatReadableValue({ forma: "grave", vazio: "" }, LABELS)).toBe("Forma clínica: Grave");
    expect(formatReadableValue({}, LABELS)).toBe("Não informado");
    expect(formatReadableValue([{ entrada_original: "losartana", concentracao: "50 MG" }], LABELS)).toBe(
      "1 item(ns): losartana · 50 MG",
    );
    expect(formatReadableValue([{ entrada_original: "agua" }], LABELS)).toBe("1 item(ns): agua");
    expect(formatReadableValue([{ nome: "Rifampicina", concentracao: "300 mg" }], LABELS)).toBe(
      "1 item(ns): Rifampicina · 300 mg",
    );
    expect(formatReadableValue([{ nome: "" }], LABELS)).toBe("1 item(ns): Sem nome");
    expect(formatReadableValue([{ x: 1 }], LABELS)).toContain('{"x":1}');
    expect(formatReadableValue([123, null], LABELS)).toBe("2 item(ns): 123; ");
    expect(formatReadableValue("desconhecido", LABELS)).toBe("desconhecido");
    expect(formatReadableValue(["sem_rotulo"], LABELS)).toBe("sem_rotulo");
    expect(formatReadableValue({ custom: "valor" }, LABELS)).toBe("custom: valor");
    expect(formatReadableValue(Symbol("x"), LABELS)).toBe("Symbol(x)");

    const rows = formatDiffEntries(
      {
        idade: { antes: 34, depois: 35 },
        diagnostico: { gravidade: { antes: "grave", depois: "nao_grave" }, ignorado: "x" },
        custom_secao: { sub_custom: { antes: "a", depois: "b" } },
      },
      LABELS,
    );
    expect(rows).toEqual([
      { campo: "Idade (anos)", antes: "34", depois: "35" },
      { campo: "Diagnóstico e fase · Gravidade", antes: "Grave", depois: "Não grave" },
      { campo: "custom_secao · sub_custom", antes: "a", depois: "b" },
    ]);
  });

  it("gera diff local antes da confirmação da correção", () => {
    const saved = makeVisit();
    const edited = makeVisit({
      idade: 36,
      documentos: { ...saved.documentos, foto: "ausente" },
    });
    expect(buildLocalDiff(edited, saved, ["idade", "peso", "documentos"], LABELS)).toEqual([
      { campo: "Idade (anos)", antes: "34", depois: "36" },
      { campo: "Documentos · Documento com foto", antes: "Presente", depois: "Ausente" },
    ]);
    expect(buildLocalDiff(saved, saved, ["idade", "documentos"], LABELS)).toEqual([]);
  });

  it("resume turnos da conversa dinamicamente a partir dos campos da etapa", () => {
    const visit = makeVisit({
      diagnostico: {
        forma: "extrapulmonar",
        localizacoes: ["pleural", "outra"],
        outra_localizacao: "Abdominal",
        gravidade: "grave",
        sensibilidade: "sensivel",
      },
    });
    const etapa = (codigo: string, campos: string[]): EtapaMeta => ({
      codigo,
      rotulo: codigo,
      descricao: "",
      campos,
      permite_rag: false,
    });
    expect(summarizeStepAnswer(etapa("dados", ["tipo", "situacao", "esquema", "idade", "peso"]), visit, LABELS)).toContain(
      "TB ativa · Iniciando · RHZE",
    );
    expect(
      summarizeStepAnswer(
        etapa("dados", ["tipo", "idade", "peso"]),
        makeVisit({ tipo: "custom", situacao: "x", esquema: "", idade: null, peso: null }),
        LABELS,
      ),
    ).toContain("não informada");
    expect(summarizeStepAnswer(etapa("diagnostico", ["diagnostico"]), visit, LABELS)).toContain("Abdominal");
    expect(
      summarizeStepAnswer(
        etapa("diagnostico", ["diagnostico"]),
        makeVisit({ tipo: "iltb", diagnostico: {} }),
        {},
      ),
    ).toBe("iltb · Percurso preventivo");
    expect(
      summarizeStepAnswer(etapa("diagnostico", ["diagnostico"]), makeVisit({ diagnostico: {} }), LABELS),
    ).toBe("Diagnóstico e fase não informados");
    expect(summarizeStepAnswer(etapa("documentos", ["documentos"]), visit, {})).toContain("Documento com foto: presente");
    expect(
      summarizeStepAnswer(
        etapa("documentos", ["documentos"]),
        makeVisit({ opcoes: {} }),
        {},
        [{ codigo: "foto", rotulo: "Doc Foto" }],
      ),
    ).toContain("Doc Foto: presente");
    expect(summarizeStepAnswer(etapa("documentos", ["documentos"]), makeVisit({ opcoes: {} }), {})).toBe(
      "Etapa registrada",
    );
    expect(summarizeStepAnswer(etapa("prescricao", ["prescricao"]), visit, LABELS)).toBe("1 medicamento(s) registrado(s)");
    expect(summarizeStepAnswer(etapa("concomitantes", ["concomitantes"]), visit, LABELS)).toBe("1 item(ns) em uso");
    expect(
      summarizeStepAnswer(
        etapa("concomitantes", ["concomitantes"]),
        makeVisit({ concomitantes: { estado: "nao_usa", itens: [] } }),
        {},
      ),
    ).toBe("nao_usa");
    expect(summarizeStepAnswer(etapa("revisao", []), visit, LABELS)).toBe("Etapa registrada");
  });

  it("aplica máscaras dd/mm/aaaa e 24h HH:MM", () => {
    expect(maskBrDate("03")).toBe("03");
    expect(maskBrDate("0312")).toBe("03/12");
    expect(maskBrDate("03122026")).toBe("03/12/2026");
    expect(maskBrDate("03/12/202699")).toBe("03/12/2026");
    expect(maskTime24("08")).toBe("08");
    expect(maskTime24("0830")).toBe("08:30");
    expect(maskTime24("23:599")).toBe("23:59");
  });
});
