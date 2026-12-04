import React, { useEffect, useState } from "react";
import { dismissErrorToast, notifyError } from "./toast";
import { ApiError, api, clearPendingRequest } from "./types";
import {
  actionsRow,
  btnCompact,
  btnPrimary,
  btnSecondary,
  checkboxCls,
  checkOptionCls,
  fieldGrid,
  inputControl,
} from "./ui";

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
    <section
      aria-label="Aviso de privacidade"
      className="my-3.5 rounded-[0.6rem] border border-[#cfe0e3] bg-[#f7fbfb] px-4 py-3.5"
    >
      <h3 className="m-0 mb-1.5 text-base font-bold">Aviso de privacidade</h3>
      <p className="my-1.5 whitespace-pre-wrap">{policy.aviso}</p>
      <p className="my-1.5">
        <strong>Canal dos titulares:</strong> {policy.canal}
      </p>
      <small className="text-muted-foreground">Versão {policy.versao}</small>
    </section>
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
  const [message, setMessage] = useState("");

  return (
    <>
      <h1 className="m-0 mb-4 text-2xl font-bold">
        {register ? "Solicitar conta profissional" : "Acesso profissional"}
      </h1>
      {message && (
        <p
          role="status"
          className="mb-4 rounded-lg border border-success-border bg-success-bg px-4 py-3 text-success-fg"
        >
          {message}
        </p>
      )}
      {!register && DEV_ACCOUNTS.length > 0 && (
        <div className="mb-4 flex flex-wrap justify-end gap-2" aria-label="Credenciais padrão de desenvolvimento">
          {DEV_ACCOUNTS.map((preset) => (
            <button
              key={preset.login}
              type="button"
              className={btnCompact}
              onClick={() => {
                setLogin(preset.login);
                setSenha(preset.senha);
              }}
            >
              {preset.label}
            </button>
          ))}
        </div>
      )}
      <form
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
              setMessage("Solicitação recebida. Aguarde a análise e aprovação da unidade.");
            } else {
              signIn(await api<Professional>("auth/sessao", "POST", credentials));
            }
          });
        }}
      >
        <div className={fieldGrid}>
          <label className="block min-w-0 font-bold text-foreground">
            Identificador profissional
            <input
              className={inputControl}
              name="login"
              value={login}
              onChange={(event) => setLogin(event.target.value)}
              autoComplete="username"
              required
              minLength={3}
              maxLength={80}
            />
          </label>
          <label className="block min-w-0 font-bold text-foreground">
            Senha
            <input
              className={inputControl}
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
              <small className="mt-1 block text-xs font-normal text-muted-foreground">
                Use de 12 a 128 caracteres, diferente do identificador.
              </small>
            )}
          </label>
          {register && (
            <label className="block min-w-0 font-bold text-foreground sm:col-span-2">
              Unidade
              <select className={inputControl} name="unidade" defaultValue="" required>
                <option value="">Selecione</option>
                {units.map((unit) => (
                  <option key={unit.codigo} value={unit.codigo}>
                    {unit.nome}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {register && policy && (
          <>
            <PrivacyNotice policy={policy} />
            <label className={checkOptionCls}>
              <input type="checkbox" className={checkboxCls} required /> Li o aviso de privacidade
            </label>
          </>
        )}
        <div className={actionsRow}>
          <button className={btnPrimary}>{register ? "Enviar solicitação" : "Entrar"}</button>
          {register ? (
            <button
              type="button"
              className={btnSecondary}
              onClick={() => {
                setRegister(false);
                setMessage("");
              }}
            >
              Voltar
            </button>
          ) : (
            policy && (
              <button
                type="button"
                className={btnSecondary}
                onClick={() =>
                  void run(async () => {
                    setUnits(await api<Unit[]>("auth/unidades"));
                    setRegister(true);
                    setMessage("");
                  })
                }
              >
                Solicitar conta
              </button>
            )
          )}
        </div>
      </form>
    </>
  );
}

function Accounts({ actor }: { actor: Professional }) {
  const [accounts, setAccounts] = useState<AccountRow[]>([]);
  const [status, setStatus] = useState<Status | "">("");
  const [busy, setBusy] = useState(true);
  const [confirmation, setConfirmation] = useState<{ account: Professional; action: string; role?: Role }>();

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
    <section className="p-4 sm:p-6">
      <h1 className="m-0 mb-4 text-2xl font-bold">Contas profissionais</h1>
      <label className="mb-3 block max-w-xs font-bold text-foreground">
        Situação
        <select
          className={inputControl}
          value={status}
          onChange={(event) => setStatus(event.target.value as Status | "")}
        >
          <option value="">Todas as situações</option>
          {(Object.keys(statusLabels) as Status[]).map((key) => (
            <option key={key} value={key}>
              {statusLabels[key]}
            </option>
          ))}
        </select>
      </label>
      {confirmation && (
        <section
          className="mb-4 rounded-lg border-l-4 border-warning-border bg-warning-bg px-4 py-3 text-warning-fg"
          aria-label="Confirmar ação administrativa"
        >
          <p className="m-0">
            {confirmation.action === "papel"
              ? "Alterar papel para " + roleLabels[confirmation.role!]
              : ({ aprovar: "Aprovar", rejeitar: "Rejeitar", revogar: "Revogar" })[confirmation.action]}{" "}
            · <strong>{confirmation.account.login}</strong>
          </p>
          <div className={actionsRow}>
            <button className={btnPrimary} disabled={busy} onClick={() => void confirm()}>
              Confirmar
            </button>
            <button type="button" className={btnSecondary} disabled={busy} onClick={() => setConfirmation(undefined)}>
              Cancelar
            </button>
          </div>
        </section>
      )}
      <div className="mt-3 border-t border-[#e4ebed]">
        {busy && <p role="status" className="py-3 text-muted-foreground">Carregando contas…</p>}
        {!busy && !visible.length && <p className="py-3 text-muted-foreground">Nenhuma conta nesta situação.</p>}
        {visible.map((account) => {
          const manageable = account.id !== actor.id && account.papel !== "admin_mestre";
          return (
            <div
              className="flex flex-col items-start justify-between gap-3 border-b border-[#e4ebed] py-4 sm:flex-row sm:items-center"
              key={account.id}
            >
              <div>
                <strong className="block">{account.login}</strong>
                <small className="block break-words text-muted-foreground">
                  {account.unidade} · {roleLabels[account.papel]} · {statusLabels[account.estado]}
                </small>
              </div>
              {manageable && (
                <div className="flex flex-wrap gap-2">
                  {account.estado !== "aprovada" && (
                    <button
                      type="button"
                      className={btnCompact}
                      disabled={busy}
                      onClick={() => setConfirmation({ account, action: "aprovar" })}
                    >
                      Aprovar
                    </button>
                  )}
                  {account.estado === "pendente" && (
                    <button
                      type="button"
                      className={btnCompact}
                      disabled={busy}
                      onClick={() => setConfirmation({ account, action: "rejeitar" })}
                    >
                      Rejeitar
                    </button>
                  )}
                  {account.estado === "aprovada" && (
                    <button
                      type="button"
                      className={btnCompact}
                      disabled={busy}
                      onClick={() => setConfirmation({ account, action: "revogar" })}
                    >
                      Revogar
                    </button>
                  )}
                  {actor.papel === "admin_mestre" && account.estado === "aprovada" && (
                    <button
                      type="button"
                      className={btnCompact}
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
                    </button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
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
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-4 focus:z-50 focus:rounded-lg focus:border-2 focus:border-primary focus:bg-surface focus:px-3.5 focus:py-2 focus:font-bold focus:text-primary"
        href="#main"
      >
        Ir ao conteúdo
      </a>
      {actor && (
        <nav
          className="border-b border-[#c9dfd6] bg-[#e5f1ec] px-4 py-2.5 text-sm text-[#153931]"
          aria-label="Sessão profissional"
        >
          <div className="mx-auto flex max-w-[1220px] flex-wrap items-center justify-between gap-3">
            <span className="font-medium">
              {actor.login} · {roleLabels[actor.papel]} · {actor.unidade_id}
            </span>
            <div className="flex flex-wrap gap-2">
              {canCare && view !== "care" && (
                <button type="button" className={btnCompact} onClick={() => setView("care")}>
                  Atendimentos
                </button>
              )}
              {canAdmin && view !== "admin" && (
                <button type="button" className={btnCompact} onClick={() => setView("admin")}>
                  Administrar contas
                </button>
              )}
              <button
                type="button"
                className={btnCompact}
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
                Sair
              </button>
            </div>
          </div>
        </nav>
      )}
      {view === "care" && canCare ? (
        children(expire)
      ) : (
        <main className="mx-auto max-w-[980px] px-2 pt-3 pb-12 sm:px-4 sm:pt-4" id="main">
          <section
            className="mx-auto max-w-[52rem] overflow-hidden rounded-2xl border border-border bg-surface shadow-[0_8px_28px_rgba(23,56,74,0.05)]"
            aria-busy={busy || undefined}
          >
            {busy && (
              <p role="status" className="mx-6 mt-3 mb-0 text-muted-foreground">
                Aguarde…
              </p>
            )}
            {view === "admin" && actor && canAdmin ? (
              <Accounts actor={actor} />
            ) : (
              <fieldset className="m-0 min-w-0 border-0 p-4 sm:p-6" disabled={busy}>
                {!actor ? (
                  <LoginForm policy={policy} signIn={handleSignedIn} run={run} />
                ) : (
                  <>
                    <h1 className="m-0 mb-3 text-2xl font-bold">Acesso profissional</h1>
                    <p>Situação da conta · {statusLabels[actor.estado]}</p>
                    {clinical && !policy && <p>A instituição ainda não habilitou o acesso assistencial.</p>}
                    {clinical && policy && !canCare && (
                      <>
                        <PrivacyNotice policy={policy} />
                        <button
                          type="button"
                          className={btnPrimary}
                          onClick={() =>
                            void run(async () => {
                              await api("auth/ciencia", "POST", { versao: policy.versao });
                              const refreshed = await api<Professional>("auth/sessao");
                              handleSignedIn(refreshed);
                            })
                          }
                        >
                          Confirmar ciência do aviso
                        </button>
                      </>
                    )}
                  </>
                )}
              </fieldset>
            )}
          </section>
        </main>
      )}
    </>
  );
}
