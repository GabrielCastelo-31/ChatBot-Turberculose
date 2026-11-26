import React from "react";
import { Visit, Med, emptyMed, medicationLabels, labels } from "./types";

type Props = {
  label: string;
  value: string | number | null;
  onChange: (s: string) => void;
  options?: string[];
  type?: string;
  required?: boolean;
  min?: number;
  max?: number;
  step?: string;
};
export function Field({
  label,
  value,
  onChange,
  options,
  type = "text",
  ...attrs
}: Props) {
  const id = React.useId();
  const common = {
    id,
    value: value ?? "",
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      onChange(e.target.value),
    ...attrs,
  };
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {options ? (
        <select {...common}>
          {!options.some((x) => x === "nao_informado" || x === "pendente") && <option value="">
            {attrs.required ? "Selecione" : "Não informado"}
          </option>}
          {options.map((x) => (
            <option key={x} value={x}>
              {labels[x] ?? x}
            </option>
          ))}
        </select>
      ) : (
        <input type={type} maxLength={120} {...common} />
      )}
    </div>
  );
}

export function PrescriptionForm({
  visit,
  change,
}: {
  visit: Visit;
  change: (p: Visit["prescricao"]) => void;
}) {
  const p = visit.prescricao;
  const update = (v: Partial<typeof p>) => change({ ...p, ...v });
  function edit(i: number, key: keyof Med, value: string) {
    const meds = p.medicamentos.map((m, n) =>
      n === i
        ? {
            ...m,
            [key]: value,
            ...(key === "nome" ? { concentracao: "" } : {}),
          }
        : m,
    );
    update({ medicamentos: meds });
  }
  return (
    <>
      <div className="fields">
        <Field
          label="Prescritor"
          value={p.prescritor}
          onChange={(prescritor) => update({ prescritor })}
        />
        <Field
          label="Data de emissão"
          type="date"
          value={p.emissao}
          onChange={(emissao) => update({ emissao })}
        />
        <Field
          label="Número de vias"
          options={["0", "1", "2", "3"]}
          value={p.vias}
          onChange={(vias) => update({ vias })}
        />
        <Field
          label="Validade avaliada pelo profissional"
          options={["pendente", "regular", "irregular"]}
          value={p.validade_profissional}
          onChange={(v) => update({ validade_profissional: v || "pendente" })}
        />
      </div>
      {p.medicamentos.map((m, i) => (
        <fieldset key={i}>
          <legend>Medicamento {i + 1}</legend>
          <div className="fields">
            {(Object.keys(medicationLabels) as (keyof Med)[]).map((k) => {
              let options =
                k === "nome"
                  ? Object.keys(visit.opcoes.medicamentos)
                  : k === "forma"
                    ? visit.opcoes.formas
                    : k === "concentracao"
                      ? (visit.opcoes.medicamentos[m.nome] ?? [])
                      : undefined;
              if (options && m[k] && !options.includes(m[k]))
                options = [...options, m[k]];
              return (
                <Field
                  key={k}
                  label={medicationLabels[k]}
                  type={k.startsWith("horario") ? "time" : "text"}
                  options={options}
                  value={m[k]}
                  onChange={(v) => edit(i, k, v)}
                />
              );
            })}
          </div>
          <div className="actions">
            <button
              type="button"
              onClick={() =>
                update({
                  medicamentos: p.medicamentos.filter((_, n) => n !== i),
                })
              }
            >
              Remover medicamento {i + 1}
            </button>
          </div>
        </fieldset>
      ))}
      <button
        type="button"
        disabled={p.medicamentos.length >= 20}
        onClick={() =>
          update({ medicamentos: [...p.medicamentos, { ...emptyMed }] })
        }
      >
        + Adicionar medicamento
      </button>
    </>
  );
}
