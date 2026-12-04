import React from "react";
import { maskBrDate, maskTime24 } from "./navigation";
import { Visit, Med, emptyMed, medicationLabels, labels } from "./types";
import { actionsRow, btnSecondary, fieldGrid, fieldsetCard, inputControl } from "./ui";

type Props = {
  label: string;
  value: string | number | null;
  onChange: (s: string) => void;
  options?: string[];
  labelMap?: Record<string, string>;
  type?: string;
  inputMode?: React.HTMLAttributes<HTMLInputElement>["inputMode"];
  placeholder?: string;
  pattern?: string;
  title?: string;
  maxLength?: number;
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
  labelMap = labels,
  type = "text",
  maxLength = 120,
  inputMode,
  placeholder,
  pattern,
  title,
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
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1 block font-bold text-foreground">
        {label}
      </label>
      {options ? (
        <select className={inputControl} {...common}>
          {!options.some((x) => x === "nao_informado" || x === "pendente") && (
            <option value="">{attrs.required ? "Selecione" : "Não informado"}</option>
          )}
          {options.map((x) => (
            <option key={x} value={x}>
              {labelMap[x] ?? x}
            </option>
          ))}
        </select>
      ) : (
        <input
          className={inputControl}
          type={type}
          maxLength={maxLength}
          inputMode={inputMode}
          placeholder={placeholder}
          pattern={pattern}
          title={title}
          {...common}
        />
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
      <div className={fieldGrid}>
        <Field
          label="Prescritor"
          value={p.prescritor}
          onChange={(prescritor) => update({ prescritor })}
        />
        <Field
          label="Data de emissão (dd/mm/aaaa)"
          type="text"
          inputMode="numeric"
          placeholder="dd/mm/aaaa"
          maxLength={10}
          pattern="(0[1-9]|[12][0-9]|3[01])/(0[1-9]|1[0-2])/[0-9]{4}"
          title="Informe a data no formato dd/mm/aaaa"
          value={p.emissao}
          onChange={(emissao) => update({ emissao: maskBrDate(emissao) })}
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
        <fieldset key={i} className={fieldsetCard}>
          <legend className="px-1.5 font-extrabold">Medicamento {i + 1}</legend>
          <div className={fieldGrid}>
            {(Object.keys(medicationLabels) as (keyof Med)[]).map((k) => {
              const isTime = k.startsWith("horario");
              let options =
                k === "nome"
                  ? Object.keys(visit.opcoes.medicamentos)
                  : k === "forma"
                    ? visit.opcoes.formas
                    : k === "concentracao"
                      ? (visit.opcoes.medicamentos[m.nome] ?? [])
                      : undefined;
              if (options && m[k] && !options.includes(m[k])) options = [...options, m[k]];
              return (
                <Field
                  key={k}
                  label={isTime ? `${medicationLabels[k]} (24h HH:MM)` : medicationLabels[k]}
                  type="text"
                  inputMode={isTime ? "numeric" : undefined}
                  placeholder={isTime ? "HH:MM" : undefined}
                  maxLength={isTime ? 5 : 120}
                  pattern={isTime ? "([01][0-9]|2[0-3]):[0-5][0-9]" : undefined}
                  title={isTime ? "Informe o horário no formato 24h (HH:MM)" : undefined}
                  options={options}
                  value={m[k]}
                  onChange={(v) => edit(i, k, isTime ? maskTime24(v) : v)}
                />
              );
            })}
          </div>
          <div className={actionsRow}>
            <button
              type="button"
              className={btnSecondary}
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
        className={`${btnSecondary} mt-3`}
        disabled={p.medicamentos.length >= 20}
        onClick={() => update({ medicamentos: [...p.medicamentos, { ...emptyMed }] })}
      >
        + Adicionar medicamento
      </button>
    </>
  );
}
