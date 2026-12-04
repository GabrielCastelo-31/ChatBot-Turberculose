import React from "react";
import { Calendar, Clock, Pill, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Visit, VisitOptions, Med, emptyMed, medicationLabels, labels } from "@/domain/models";
import { maskBrDate, maskTime24 } from "@/domain/navigation";

type Props = {
  label: string;
  icon?: React.ReactNode;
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
  icon,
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
  required,
  min,
  max,
  step,
}: Props) {
  const id = React.useId();
  return (
    <div className="min-w-0 space-y-2">
      <Label htmlFor={id} className="text-foreground">
        {icon}
        {label}
      </Label>
      {options ? (
        <NativeSelect
          id={id}
          className="w-full"
          value={value ?? ""}
          required={required}
          onChange={(e) => onChange(e.target.value)}
        >
          {!options.some((x) => x === "nao_informado" || x === "pendente") && (
            <NativeSelectOption value="">{required ? "Selecione" : "Não informado"}</NativeSelectOption>
          )}
          {options.map((x) => (
            <NativeSelectOption key={x} value={x}>
              {labelMap[x] ?? x}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      ) : (
        <Input
          id={id}
          className="bg-background"
          type={type}
          maxLength={maxLength}
          inputMode={inputMode}
          placeholder={placeholder}
          pattern={pattern}
          title={title}
          required={required}
          min={min}
          max={max}
          step={step}
          value={value ?? ""}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </div>
  );
}

export function PrescriptionForm({
  visit,
  options = visit.opcoes,
  change,
}: {
  visit: Visit;
  options?: VisitOptions;
  change: (p: Visit["prescricao"]) => void;
}) {
  const p = visit.prescricao;
  const medCatalog = options.medicamentos ?? {};
  const formas = options.formas ?? [];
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
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field
          label="Prescritor"
          value={p.prescritor}
          onChange={(prescritor) => update({ prescritor })}
        />
        <Field
          label="Data de emissão (dd/mm/aaaa)"
          icon={<Calendar className="size-4 text-muted-foreground" aria-hidden="true" />}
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
        <Card key={i} size="sm" className="bg-muted/30">
          <CardHeader className="border-b">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold">
              <Pill className="size-4 text-primary" aria-hidden="true" />
              Medicamento {i + 1}
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {(Object.keys(medicationLabels) as (keyof Med)[]).map((k) => {
              const isTime = k.startsWith("horario");
              let options =
                k === "nome"
                  ? Object.keys(medCatalog)
                  : k === "forma"
                    ? formas
                    : k === "concentracao"
                      ? (medCatalog[m.nome] ?? [])
                      : undefined;
              if (options && m[k] && !options.includes(m[k])) options = [...options, m[k]];
              return (
                <Field
                  key={k}
                  label={isTime ? `${medicationLabels[k]} (24h HH:MM)` : medicationLabels[k]}
                  icon={
                    isTime ? <Clock className="size-4 text-muted-foreground" aria-hidden="true" /> : undefined
                  }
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
          </CardContent>
          <CardFooter className="justify-end">
            <Button
              type="button"
              variant="destructive"
              size="sm"
              onClick={() =>
                update({
                  medicamentos: p.medicamentos.filter((_, n) => n !== i),
                })
              }
            >
              <Trash2 data-icon="inline-start" />
              Remover medicamento {i + 1}
            </Button>
          </CardFooter>
        </Card>
      ))}

      <Button
        type="button"
        variant="outline"
        disabled={p.medicamentos.length >= 20}
        onClick={() => update({ medicamentos: [...p.medicamentos, { ...emptyMed }] })}
      >
        <Plus data-icon="inline-start" />
        Adicionar medicamento
      </Button>
    </div>
  );
}
