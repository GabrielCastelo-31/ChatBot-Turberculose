import React, { useEffect, useId, useState } from "react";
import { AlertTriangle, CheckCircle2, ClipboardList, LogOut, ShieldCheck, Users } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Separator } from "@/components/ui/separator";
import { dismissErrorToast, notifyError } from "./toast";
import { ApiError, api, clearPendingRequest } from "./types";

type Privacy = { versao: string; aviso: string; canal: string };
type Unit = { codigo: string; nome: string };
type Role = "farmaceutico" | "admin" | "admin_mestre";
type Status = "pendente" | "aprovada" | "rejeitada" | "revogada";
type View = "home" | "care" | "admin";

type Professional = {
  id: string;
  login: string;
  unidade_id: string;
  papel: Role;
  estado: Status;
  politica_lida: string | null;
};

type AccountRow = Professional & { unidade: string };

const roleLabels: Record<Role, string> = {
  farmaceutico: "Farmacêutico",
  admin: "Administrador local",
  admin_mestre: "Administrador mestre",
};

const statusLabels: Record<Status, string> = {
  pendente: "Pendente",
  aprovada: "Aprovada",
  rejeitada: "Rejeitada",
  revogada: "Revogada",
};

function statusBadgeVariant(status: Status): "default" | "secondary" | "destructive" | "outline" {
  if (status === "aprovada") return "default";
  if (status === "pendente") return "secondary";
  if (status === "revogada" || status === "rejeitada") return "destructive";
  return "outline";
}

function defaultViewFor(actor: Professional | null, policy: Privacy | null): View {
  if (!actor || actor.estado !== "aprovada") return "home";
  const clinical = actor.papel !== "admin_mestre";
  if (clinical && policy && actor.politica_lida === policy.versao) return "care";
  if (actor.papel === "admin_mestre") return "admin";
  return "home";
}

function fetchAccounts(): Promise<AccountRow[]> {
  return api<AccountRow[]>("admin/contas");
}

function PrivacyNotice({ policy }: { policy: Privacy }) {
  return (
    <Alert className="my-4 bg-muted/50" aria-label="Aviso de privacidade">
      <ShieldCheck />
      <AlertTitle>Aviso de privacidade (versão {policy.versao})</AlertTitle>
      <AlertDescription className="space-y-1.5">
        <p className="m-0 whitespace-pre-wrap text-foreground">{policy.aviso}</p>
        <p className="m-0 text-xs text-muted-foreground">
          <strong className="font-semibold text-foreground">Canal dos titulares:</strong> {policy.canal}
        </p>
      </AlertDescription>
    </Alert>
  );
}

const DEV_ACCOUNTS = import.meta.env.DEV
  ? [
      {
        label: "Farmacêutico (dev)",
        login: import.meta.env.VITE_DEV_PHARMACIST_LOGIN ?? "",
        senha: import.meta.env.VITE_DEV_PHARMACIST_PASSWORD ?? "",
      },
      {
        label: "Admin (dev)",
        login: import.meta.env.VITE_DEV_ADMIN_LOGIN ?? "",
        senha: import.meta.env.VITE_DEV_ADMIN_PASSWORD ?? "",
      },
    ].filter((preset) => preset.login && preset.senha)
  : [];

function LoginForm({
  policy,
  signIn,
  run,
}: {
  policy: Privacy | null;
  signIn: (actor: Professional) => void;
  run: (task: () => Promise<void>) => Promise<void>;
}) {
  const [register, setRegister] = useState(false);
  const [login, setLogin] = useState(DEV_ACCOUNTS[0]?.login ?? "");
  const [senha, setSenha] = useState(DEV_ACCOUNTS[0]?.senha ?? "");
  const [units, setUnits] = useState<Unit[]>([]);
  const [privacyAccepted, setPrivacyAccepted] = useState(false);
  const [message, setMessage] = useState("");
  const loginId = useId();
  const passwordId = useId();
  const unitId = useId();
  const privacyId = useId();

  return (
    <>
      <CardHeader className="border-b">
        <CardTitle className="text-xl font-semibold tracking-tight">
          {register ? "Solicitar conta profissional" : "Acesso profissional"}
        </CardTitle>
        <CardDescription>
          {register
            ? "Informe suas credenciais e a unidade institucional para análise."
            : "Entre com sua conta aprovada para conduzir ou administrar atendimentos."}
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {message && (
          <Alert className="border-success-border bg-success-bg text-success-fg" role="status">
            <CheckCircle2 />
            <AlertDescription className="text-success-fg">{message}</AlertDescription>
          </Alert>
        )}

        {!register && DEV_ACCOUNTS.length > 0 && (
          <div className="flex flex-wrap justify-end gap-2" aria-label="Credenciais padrão de desenvolvimento">
            {DEV_ACCOUNTS.map((preset) => (
              <Button
                key={preset.login}
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setLogin(preset.login);
                  setSenha(preset.senha);
                }}
              >
                {preset.label}
              </Button>
            ))}
          </div>
        )}

        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const credentials = { login, senha };
            void run(async () => {
              if (register && policy) {
                await api("auth/solicitacoes", "POST", {
                  ...credentials,
                  unidade: data.get("unidade"),
                  politica: policy.versao,
                });
                setRegister(false);
                setPrivacyAccepted(false);
                setMessage("Solicitação recebida. Aguarde a análise e aprovação da unidade.");
              } else {
                signIn(await api<Professional>("auth/sessao", "POST", credentials));
              }
            });
          }}
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="min-w-0 space-y-1.5">
              <Label htmlFor={loginId}>Identificador profissional</Label>
              <Input
                id={loginId}
                className="h-9 bg-background"
                name="login"
                value={login}
                onChange={(event) => setLogin(event.target.value)}
                autoComplete="username"
                required
                minLength={3}
                maxLength={80}
              />
            </div>

            <div className="min-w-0 space-y-1.5">
              <Label htmlFor={passwordId}>Senha</Label>
              <Input
                id={passwordId}
                className="h-9 bg-background"
                name="senha"
                type="password"
                value={senha}
                onChange={(event) => setSenha(event.target.value)}
                required
                minLength={12}
                maxLength={128}
                autoComplete={register ? "new-password" : "current-password"}
              />
              {register && (
                <p className="m-0 text-xs text-muted-foreground">
                  Use de 12 a 128 caracteres, diferente do identificador.
                </p>
              )}
            </div>

            {register && (
              <div className="min-w-0 space-y-1.5 sm:col-span-2">
                <Label htmlFor={unitId}>Unidade</Label>
                <NativeSelect id={unitId} className="w-full" name="unidade" defaultValue="" required>
                  <NativeSelectOption value="">Selecione</NativeSelectOption>
                  {units.map((unit) => (
                    <NativeSelectOption key={unit.codigo} value={unit.codigo}>
                      {unit.nome}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </div>
            )}
          </div>

          {register && policy && (
            <>
              <PrivacyNotice policy={policy} />
              <div className="flex items-center gap-2.5">
                <Checkbox
                  id={privacyId}
                  checked={privacyAccepted}
                  required
                  onCheckedChange={(checked) => setPrivacyAccepted(checked === true)}
                />
                <Label htmlFor={privacyId} className="cursor-pointer font-normal">
                  Li o aviso de privacidade
                </Label>
              </div>
            </>
          )}

          <div className="flex flex-wrap justify-end gap-2 pt-2">
            {register ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setRegister(false);
                  setPrivacyAccepted(false);
                  setMessage("");
                }}
              >
                Voltar
              </Button>
            ) : (
              policy && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    void run(async () => {
                      setUnits(await api<Unit[]>("auth/unidades"));
                      setRegister(true);
                      setPrivacyAccepted(false);
                      setMessage("");
                    })
                  }
                >
                  Solicitar conta
                </Button>
              )
            )}
            <Button type="submit">{register ? "Enviar solicitação" : "Entrar"}</Button>
          </div>
        </form>
      </CardContent>
    </>
  );
}

function Accounts({ actor }: { actor: Professional }) {
  const [accounts, setAccounts] = useState<AccountRow[]>([]);
  const [status, setStatus] = useState<Status | "">("");
  const [busy, setBusy] = useState(true);
  const [confirmation, setConfirmation] = useState<{ account: Professional; action: string; role?: Role }>();
  const filterId = useId();

  useEffect(() => {
    let active = true;
    fetchAccounts()
      .then((result) => {
        if (active) setAccounts(result);
      })
      .catch((failure: Error) => {
        if (active) notifyError(failure.message);
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function confirm() {
    if (!confirmation) return;
    setBusy(true);
    dismissErrorToast();
    try {
      await api("admin/contas/" + confirmation.account.id, "POST", {
        acao: confirmation.action,
        papel: confirmation.role,
      });
      setConfirmation(undefined);
      setAccounts(await fetchAccounts());
    } catch (failure) {
      notifyError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const visible = accounts.filter((account) => !status || account.estado === status);

  return (
    <>
      <CardHeader className="border-b">
        <CardTitle className="text-xl font-semibold tracking-tight">Contas profissionais</CardTitle>
        <CardDescription>Aprovação, revogação e papéis vinculados às unidades.</CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="max-w-xs space-y-1.5">
          <Label htmlFor={filterId}>Situação</Label>
          <NativeSelect
            id={filterId}
            className="w-full"
            value={status}
            onChange={(event) => setStatus(event.target.value as Status | "")}
          >
            <NativeSelectOption value="">Todas as situações</NativeSelectOption>
            {(Object.keys(statusLabels) as Status[]).map((key) => (
              <NativeSelectOption key={key} value={key}>
                {statusLabels[key]}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>

        {confirmation && (
          <Alert
            className="border-warning-border bg-warning-bg text-warning-fg"
            aria-label="Confirmar ação administrativa"
          >
            <AlertTriangle />
            <AlertTitle>Confirmar ação administrativa</AlertTitle>
            <AlertDescription className="space-y-3 text-warning-fg">
              <p className="m-0">
                {confirmation.action === "papel"
                  ? "Alterar papel para " + roleLabels[confirmation.role!]
                  : ({ aprovar: "Aprovar", rejeitar: "Rejeitar", revogar: "Revogar" })[confirmation.action]}{" "}
                — <strong className="font-semibold">{confirmation.account.login}</strong>
              </p>
              <div className="flex flex-wrap justify-end gap-2">
                <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => setConfirmation(undefined)}>
                  Cancelar
                </Button>
                <Button type="button" size="sm" disabled={busy} onClick={() => void confirm()}>
                  Confirmar
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        )}

        <Separator />

        <div className="divide-y">
          {busy && (
            <p role="status" className="py-4 text-sm text-muted-foreground">
              Carregando contas…
            </p>
          )}
          {!busy && !visible.length && (
            <p className="py-4 text-sm text-muted-foreground">Nenhuma conta nesta situação.</p>
          )}
          {visible.map((account) => {
            const manageable = account.id !== actor.id && account.papel !== "admin_mestre";
            return (
              <div
                className="flex flex-col items-start justify-between gap-3 py-4 sm:flex-row sm:items-center"
                key={account.id}
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-foreground">{account.login}</span>
                    <Badge variant={statusBadgeVariant(account.estado)}>{statusLabels[account.estado]}</Badge>
                  </div>
                  <p className="m-0 text-xs text-muted-foreground">
                    {account.unidade} · {roleLabels[account.papel]}
                  </p>
                </div>
                {manageable && (
                  <div className="flex flex-wrap gap-2">
                    {account.estado !== "aprovada" && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={busy}
                        onClick={() => setConfirmation({ account, action: "aprovar" })}
                      >
                        Aprovar
                      </Button>
                    )}
                    {account.estado === "pendente" && (
                      <Button
                        type="button"
                        variant="destructive"
                        size="sm"
                        disabled={busy}
                        onClick={() => setConfirmation({ account, action: "rejeitar" })}
                      >
                        Rejeitar
                      </Button>
                    )}
                    {account.estado === "aprovada" && (
                      <Button
                        type="button"
                        variant="destructive"
                        size="sm"
                        disabled={busy}
                        onClick={() => setConfirmation({ account, action: "revogar" })}
                      >
                        Revogar
                      </Button>
                    )}
                    {actor.papel === "admin_mestre" && account.estado === "aprovada" && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        disabled={busy}
                        onClick={() =>
                          setConfirmation({
                            account,
                            action: "papel",
                            role: account.papel === "admin" ? "farmaceutico" : "admin",
                          })
                        }
                      >
                        {account.papel === "admin" ? "Tornar farmacêutico" : "Tornar administrador local"}
                      </Button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </CardContent>
    </>
  );
}

export function AccessGate({ children }: { children: (expired: () => void) => React.ReactNode }) {
  const [actor, setActor] = useState<Professional | null>(null);
  const [policy, setPolicy] = useState<Privacy | null>(null);
  const [view, setView] = useState<View>("home");
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.allSettled([api<Professional>("auth/sessao"), api<{ politica: Privacy | null }>("auth/privacidade")]).then(
      ([session, privacy]) => {
        if (!active) return;
        const loadedPolicy = privacy.status === "fulfilled" ? privacy.value.politica : null;
        const loadedActor = session.status === "fulfilled" ? session.value : null;
        if (privacy.status === "fulfilled") setPolicy(loadedPolicy);
        else notifyError((privacy.reason as Error).message);
        if (loadedActor) {
          setActor(loadedActor);
          setView(defaultViewFor(loadedActor, loadedPolicy));
        }
        setBusy(false);
      },
    );
    return () => {
      active = false;
    };
  }, []);

  function expire() {
    clearPendingRequest();
    setActor(null);
    setView("home");
    notifyError("Sessão expirada ou revogada. Entre novamente.");
  }

  function handleSignedIn(nextActor: Professional) {
    dismissErrorToast();
    setActor(nextActor);
    setView(defaultViewFor(nextActor, policy));
  }

  async function run(task: () => Promise<void>) {
    setBusy(true);
    dismissErrorToast();
    try {
      await task();
    } catch (failure) {
      if (actor && failure instanceof ApiError && failure.status === 401) expire();
      else notifyError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const approved = actor?.estado === "aprovada";
  const canAdmin = approved && actor.papel !== "farmaceutico";
  const clinical = approved && actor.papel !== "admin_mestre";
  const canCare = clinical && Boolean(policy) && actor.politica_lida === policy?.versao;

  return (
    <>
      <a
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-4 focus:z-50 focus:rounded-lg focus:border-2 focus:border-primary focus:bg-card focus:px-3.5 focus:py-2 focus:font-semibold focus:text-primary"
        href="#main"
      >
        Ir ao conteúdo
      </a>

      {actor && (
        <nav className="border-b bg-card px-4 py-2.5 text-sm" aria-label="Sessão profissional">
          <div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-foreground">{actor.login}</span>
              <Badge variant="secondary">{roleLabels[actor.papel]}</Badge>
              <Badge variant="outline">{actor.unidade_id}</Badge>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {canCare && view !== "care" && (
                <Button type="button" variant="outline" size="sm" onClick={() => setView("care")}>
                  <ClipboardList data-icon="inline-start" />
                  Atendimentos
                </Button>
              )}
              {canAdmin && view !== "admin" && (
                <Button type="button" variant="outline" size="sm" onClick={() => setView("admin")}>
                  <Users data-icon="inline-start" />
                  Administrar contas
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    await api("auth/sair", "POST", {});
                    clearPendingRequest();
                    setActor(null);
                    setView("home");
                  })
                }
              >
                <LogOut data-icon="inline-start" />
                Sair
              </Button>
            </div>
          </div>
        </nav>
      )}

      {view === "care" && canCare ? (
        children(expire)
      ) : (
        <main className="mx-auto max-w-[980px] px-3 pt-6 pb-12 sm:px-4" id="main">
          <Card className="mx-auto max-w-[48rem]" aria-busy={busy || undefined}>
            {busy && (
              <p role="status" className="px-4 pt-1 text-sm text-muted-foreground">
                Aguarde…
              </p>
            )}
            {view === "admin" && actor && canAdmin ? (
              <Accounts actor={actor} />
            ) : (
              <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
                {!actor ? (
                  <LoginForm policy={policy} signIn={handleSignedIn} run={run} />
                ) : (
                  <>
                    <CardHeader className="border-b">
                      <CardTitle className="text-xl font-semibold tracking-tight">Acesso profissional</CardTitle>
                      <CardDescription>
                        Situação da conta: {statusLabels[actor.estado]}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      {clinical && !policy && (
                        <p className="text-sm text-muted-foreground">
                          A instituição ainda não habilitou o acesso assistencial.
                        </p>
                      )}
                      {clinical && policy && !canCare && (
                        <>
                          <PrivacyNotice policy={policy} />
                          <Button
                            type="button"
                            onClick={() =>
                              void run(async () => {
                                await api("auth/ciencia", "POST", { versao: policy.versao });
                                const refreshed = await api<Professional>("auth/sessao");
                                handleSignedIn(refreshed);
                              })
                            }
                          >
                            Confirmar ciência do aviso
                          </Button>
                        </>
                      )}
                    </CardContent>
                  </>
                )}
              </fieldset>
            )}
          </Card>
        </main>
      )}
    </>
  );
}
