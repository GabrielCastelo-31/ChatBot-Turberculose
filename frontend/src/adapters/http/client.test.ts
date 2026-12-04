import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

describe("cliente da API", () => {
  let api: typeof import("./client").api;
  let clearPendingRequest: typeof import("./client").clearPendingRequest;
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(async () => {
    vi.resetModules();
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    ({ api, clearPendingRequest } = await import("./client"));
  });

  afterEach(() => vi.unstubAllGlobals());

  it("lê registros sem enviar corpo ou chave de gravação", async () => {
    fetchMock.mockResolvedValue(Response.json([{ id: "demo" }]));
    await expect(api("atendimentos")).resolves.toEqual([{ id: "demo" }]);
    expect(fetchMock).toHaveBeenCalledWith("/api/atendimentos", {
      method: "GET",
      headers: undefined,
      body: undefined,
    });
  });

  it("reutiliza a chave após falha de rede e renova após confirmação", async () => {
    fetchMock.mockRejectedValueOnce(new Error("offline"));
    fetchMock.mockImplementation(async () => Response.json({ id: "demo" }));
    const payload = { tipo: "tb", situacao: "inicio" };
    await expect(api("atendimentos", "POST", payload)).rejects.toThrow("offline");
    await api("atendimentos", "POST", payload);
    await api("atendimentos", "POST", payload);
    const options = fetchMock.mock.calls.map((call) => call[1]!);
    const key = (index: number) => (options[index].headers as Record<string, string>)["Idempotency-Key"];
    expect(key(0)).toMatch(/^[a-f0-9-]{36}$/);
    expect(key(1)).toBe(key(0));
    expect(key(2)).not.toBe(key(0));
    expect(options[0].body).toBe(JSON.stringify(payload));
    expect(options[0].headers).toHaveProperty("Content-Type", "application/json");
  });

  it("renova a chave quando o conteúdo muda ou quando limpa o estado pendente no logout", async () => {
    fetchMock.mockRejectedValue(new Error("offline"));
    await expect(api("atendimentos/demo", "PATCH", { idade: 30 })).rejects.toThrow();
    clearPendingRequest();
    await expect(api("atendimentos/demo", "PATCH", { idade: 30 })).rejects.toThrow();
    await expect(api("atendimentos/demo", "PATCH", { idade: 31 })).rejects.toThrow();
    expect(fetchMock.mock.calls[0][1]!.headers).not.toEqual(fetchMock.mock.calls[1][1]!.headers);
    expect(fetchMock.mock.calls[1][1]!.headers).not.toEqual(fetchMock.mock.calls[2][1]!.headers);
  });

  it("envia X-CSRF-TOKEN do cookie correto em rotas mutáveis", async () => {
    vi.stubGlobal("document", { cookie: "tb_csrf_access=acc-123; tb_csrf_refresh=ref-456" });
    fetchMock.mockImplementation(async () => Response.json({ ok: true }));

    await api("atendimentos/demo", "PATCH", { idade: 30 });
    expect((fetchMock.mock.calls[0][1]!.headers as Record<string, string>)["X-CSRF-TOKEN"]).toBe("acc-123");

    await api("auth/sair", "POST", {});
    expect((fetchMock.mock.calls[1][1]!.headers as Record<string, string>)["X-CSRF-TOKEN"]).toBe("ref-456");

    vi.stubGlobal("document", { cookie: "tb_csrf_access=acc-only" });
    await api("auth/sair", "POST", {});
    expect((fetchMock.mock.calls[2][1]!.headers as Record<string, string>)["X-CSRF-TOKEN"]).toBe("acc-only");
  });

  it("renova sessão via /api/auth/refresh em 401 deduplicando chamadas concorrentes", async () => {
    vi.stubGlobal("document", { cookie: "tb_csrf_access=old-acc; tb_csrf_refresh=ref-tok" });
    let refreshCount = 0;
    fetchMock.mockImplementation(async (url) => {
      if (url === "/api/auth/refresh") {
        refreshCount += 1;
        vi.stubGlobal("document", { cookie: "tb_csrf_access=new-acc; tb_csrf_refresh=new-ref" });
        return Response.json({ id: "u1" });
      }
      if (refreshCount === 0) {
        return Response.json({ erro: "Expirado" }, { status: 401 });
      }
      return Response.json({ ok: url });
    });

    const [a, b] = await Promise.all([api("atendimentos"), api("atendimentos/1")]);
    expect(a).toEqual({ ok: "/api/atendimentos" });
    expect(b).toEqual({ ok: "/api/atendimentos/1" });
    expect(refreshCount).toBe(1);
    const refreshCall = fetchMock.mock.calls.find((c) => c[0] === "/api/auth/refresh");
    expect((refreshCall![1]!.headers as Record<string, string>)["X-CSRF-TOKEN"]).toBe("ref-tok");
  });

  it("propaga 401 quando /api/auth/refresh falha ou rota não permite refresh", async () => {
    fetchMock.mockResolvedValueOnce(Response.json({ erro: "Expirado" }, { status: 401 }));
    fetchMock.mockRejectedValueOnce(new Error("offline"));
    await expect(api("atendimentos")).rejects.toThrow("Expirado");

    fetchMock.mockResolvedValueOnce(Response.json({ erro: "Credenciais inválidas" }, { status: 401 }));
    await expect(api("auth/sessao", "POST", { login: "a", senha: "b" })).rejects.toThrow("Credenciais inválidas");
  });

  it("mostra a mensagem de erro devolvida pela API", async () => {
    fetchMock.mockResolvedValue(Response.json({ erro: "Peso inválido" }, { status: 400 }));
    await expect(api("atendimentos/demo", "PATCH", { peso: -1 })).rejects.toThrow("Peso inválido");
  });

  it.each([
    () => Response.json({}, { status: 500 }),
    () => new Response("Bad Gateway", { status: 502 }),
  ])("usa uma mensagem padrão quando o erro não contém detalhes JSON", async (response) => {
    fetchMock.mockResolvedValue(response());
    await expect(api("atendimentos")).rejects.toThrow("Falha na comunicação com o servidor.");
  });
});
