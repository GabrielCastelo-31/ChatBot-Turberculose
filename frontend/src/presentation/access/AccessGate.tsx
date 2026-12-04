import React, { useEffect, useId, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowLeftRight,
  Ban,
  Building2,
  Check,
  CheckCircle2,
  ClipboardList,
  Eye,
  EyeOff,
  Filter,
  KeyRound,
  Lock,
  LogIn,
  LogOut,
  Send,
  ShieldCheck,
  Stethoscope,
  UserCheck,
  UserPlus,
  UserRound,
  Users,
  UserX,
  X,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Separator } from "@/components/ui/separator";
import { ApiError, api, clearPendingRequest } from "@/adapters/http/client";
import { dismissErrorToast, notifyError } from "@/adapters/notifications/toast";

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
    <Alert className="bg-muted/50" aria-label="Aviso de privacidade">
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

function LoginScreen({
  policy,
  busy,
  signIn,
  run,
}: {
  policy: Privacy | null;
  busy: boolean;
  signIn: (actor: Professional) => void;
  run: (task: () => Promise<void>) => Promise<void>;
}) {
  const [register, setRegister] = useState(false);
  const [login, setLogin] = useState(DEV_ACCOUNTS[0]?.login ?? "");
  const [senha, setSenha] = useState(DEV_ACCOUNTS[0]?.senha ?? "");
  const [showPassword, setShowPassword] = useState(false);
  const [units, setUnits] = useState<Unit[]>([]);
  const [privacyAccepted, setPrivacyAccepted] = useState(false);
  const [message, setMessage] = useState("");
  const loginId = useId();
  const passwordId = useId();
  const unitId = useId();
  const privacyId = useId();

  return (
    <main
      id="main"
      className="flex min-h-screen flex-col items-center justify-center px-4 py-10"
    >
      <div className={`w-full space-y-6 transition-all ${register ? "max-w-[540px]" : "max-w-[440px]"}`}>
        <div className="flex flex-col items-center text-center">
          <span
            className="mb-3 grid size-13 place-items-center rounded-2xl bg-primary text-primary-foreground shadow-sm"
            aria-hidden="true"
          >
            <Stethoscope className="size-7" />
          </span>
          <h1 className="m-0 text-2xl font-semibold tracking-tight text-foreground">
            Assistente farmacêutico
          </h1>
          <p className="mt-1 mb-0 text-sm text-muted-foreground">
            Apoio ao atendimento clínico em TB e ILTB
          </p>
        </div>

        <Card className="shadow-sm" aria-busy={busy || undefined}>
          <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
            <CardHeader className="border-b pb-4">
              <CardTitle className="text-lg font-semibold tracking-tight">
                {register ? "Solicitar conta profissional" : "Entrar na sua conta"}
              </CardTitle>
              <CardDescription>
                {register
                  ? "Preencha seus dados institucionais para aprovação pela unidade."
                  : "Use seu identificador profissional e senha para acessar o sistema."}
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-5 pt-5">
              {message && (
                <Alert className="border-success-border bg-success-bg text-success-fg" role="status">
                  <CheckCircle2 />
                  <AlertDescription className="text-success-fg">{message}</AlertDescription>
                </Alert>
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
                <div className="space-y-2">
                  <Label htmlFor={loginId}>
                    <UserRound className="size-4 text-muted-foreground" aria-hidden="true" />
                    Identificador profissional
                  </Label>
                  <Input
                    id={loginId}
                    className="bg-background"
                    name="login"
                    value={login}
                    placeholder="Ex.: farmaceutico.unidade"
                    onChange={(event) => setLogin(event.target.value)}
                    autoComplete="username"
                    required
                    minLength={3}
                    maxLength={80}
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor={passwordId}>
                    <Lock className="size-4 text-muted-foreground" aria-hidden="true" />
                    Senha
                  </Label>
                  <div className="relative">
                    <Input
                      id={passwordId}
                      className="bg-background pr-11"
                      name="senha"
                      type={showPassword ? "text" : "password"}
                      value={senha}
                      placeholder="Digite sua senha"
                      onChange={(event) => setSenha(event.target.value)}
                      required
                      minLength={12}
                      maxLength={128}
                      autoComplete={register ? "new-password" : "current-password"}
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      className="absolute top-1/2 right-1 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                      aria-label={showPassword ? "Ocultar senha" : "Mostrar senha"}
                      onClick={() => setShowPassword((prev) => !prev)}
                    >
                      {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                    </Button>
                  </div>
                  {register && (
                    <p className="m-0 text-xs text-muted-foreground">
                      Use de 12 a 128 caracteres, diferente do identificador profissional.
                    </p>
                  )}
                </div>

                {register && (
                  <div className="space-y-2">
                    <Label htmlFor={unitId}>
                      <Building2 className="size-4 text-muted-foreground" aria-hidden="true" />
                      Unidade
                    </Label>
                    <NativeSelect id={unitId} className="w-full" name="unidade" defaultValue="" required>
                      <NativeSelectOption value="">Selecione sua unidade</NativeSelectOption>
                      {units.map((unit) => (
                        <NativeSelectOption key={unit.codigo} value={unit.codigo}>
                          {unit.nome}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </div>
                )}

                {register && policy && (
                  <div className="space-y-3 pt-1">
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
                  </div>
                )}

                <Button type="submit" size="lg" className="w-full">
                  {register ? <Send data-icon="inline-start" /> : <LogIn data-icon="inline-start" />}
                  {busy ? "Aguarde…" : register ? "Enviar solicitação" : "Entrar"}
                </Button>
              </form>

              {(register || policy) && (
                <>
                  <div className="relative flex items-center py-0.5">
                    <Separator className="flex-1" />
                    <span className="px-3 text-xs text-muted-foreground">ou</span>
                    <Separator className="flex-1" />
                  </div>

                  {register ? (
                    <Button
                      type="button"
                      variant="outline"
                      className="w-full"
                      onClick={() => {
                        setRegister(false);
                        setPrivacyAccepted(false);
                        setMessage("");
                      }}
                    >
                      <ArrowLeft data-icon="inline-start" />
                      Voltar para o login
                    </Button>
                  ) : (
                    policy && (
                      <Button
                        type="button"
                        variant="outline"
                        className="w-full"
                        onClick={() =>
                          void run(async () => {
                            setUnits(await api<Unit[]>("auth/unidades"));
                            setRegister(true);
                            setPrivacyAccepted(false);
                            setMessage("");
                          })
                        }
                      >
                        <UserPlus data-icon="inline-start" />
                        Solicitar conta profissional
                      </Button>
                    )
                  )}
                </>
              )}

              {!register && DEV_ACCOUNTS.length > 0 && (
                <div className="space-y-2 rounded-lg border bg-muted/40 p-3">
                  <p className="m-0 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                    <KeyRound className="size-3.5" aria-hidden="true" />
                    Acesso rápido de desenvolvimento
                  </p>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2" aria-label="Credenciais padrão de desenvolvimento">
                    {DEV_ACCOUNTS.map((preset) => (
                      <Button
                        key={preset.login}
                        type="button"
                        variant="secondary"
                        size="sm"
                        className="w-full"
                        onClick={() => {
                          setLogin(preset.login);
                          setSenha(preset.senha);
                        }}
                      >
                        <UserRound data-icon="inline-start" />
                        {preset.label}
                      </Button>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </fieldset>
        </Card>

        <p className="m-0 text-center text-xs text-muted-foreground">
          Uso institucional · A revisão clínica e a decisão de dispensação cabem ao farmacêutico.
        </p>
      </div>
    </main>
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
      <CardHeader className="border-b pb-4">
        <CardTitle className="flex items-center gap-2 text-xl font-semibold tracking-tight">
          <Users className="size-5 text-primary" aria-hidden="true" />
          Contas profissionais
        </CardTitle>
        <CardDescription>Aprovação, revogação e papéis vinculados às unidades.</CardDescription>
      </CardHeader>

      <CardContent className="space-y-4 pt-4">
        <div className="max-w-xs space-y-2">
          <Label htmlFor={filterId}>
            <Filter className="size-4 text-muted-foreground" aria-hidden="true" />
            Situação
          </Label>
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
                  <X data-icon="inline-start" />
                  Cancelar
                </Button>
                <Button type="button" size="sm" disabled={busy} onClick={() => void confirm()}>
                  <Check data-icon="inline-start" />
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
                    <UserRound className="size-4 text-muted-foreground" aria-hidden="true" />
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
                        <UserCheck data-icon="inline-start" />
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
                        <UserX data-icon="inline-start" />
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
                        <Ban data-icon="inline-start" />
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
                        <ArrowLeftRight data-icon="inline-start" />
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
    void Promise.allSettled([api<Professional>("auth/sessao"), api<{ politica: Privacy | null }>("auth/privacidade")]).then(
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
        <nav className="border-b bg-card px-4 py-3 text-sm" aria-label="Sessão profissional">
          <div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <UserRound className="size-4 text-primary" aria-hidden="true" />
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
                variant="outline"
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

      {!actor ? (
        <LoginScreen policy={policy} busy={busy} signIn={handleSignedIn} run={run} />
      ) : view === "care" && canCare ? (
        children(expire)
      ) : (
        <main className="mx-auto max-w-[980px] px-3 pt-6 pb-12 sm:px-4" id="main">
          <Card className="mx-auto max-w-[48rem] shadow-sm" aria-busy={busy || undefined}>
            {busy && (
              <p role="status" className="px-4 pt-2 text-sm text-muted-foreground">
                Aguarde…
              </p>
            )}
            {view === "admin" && canAdmin ? (
              <Accounts actor={actor} />
            ) : (
              <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
                <CardHeader className="border-b pb-4">
                  <CardTitle className="flex items-center gap-2 text-xl font-semibold tracking-tight">
                    <ShieldCheck className="size-5 text-primary" aria-hidden="true" />
                    Acesso profissional
                  </CardTitle>
                  <CardDescription>Situação da conta: {statusLabels[actor.estado]}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 pt-4">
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
                        size="lg"
                        onClick={() =>
                          void run(async () => {
                            await api("auth/ciencia", "POST", { versao: policy.versao });
                            const refreshed = await api<Professional>("auth/sessao");
                            handleSignedIn(refreshed);
                          })
                        }
                      >
                        <Check data-icon="inline-start" />
                        Confirmar ciência do aviso
                      </Button>
                    </>
                  )}
                </CardContent>
              </fieldset>
            )}
          </Card>
        </main>
      )}
    </>
  );
}
