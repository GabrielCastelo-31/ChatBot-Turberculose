import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

describe("cliente da API", () => {
  let api: typeof import("./types").api;
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(async () => {
    vi.resetModules();
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    ({ api } = await import("./types"));
  });

  afterEach(() => vi.unstubAllGlobals());

  it("lê registros sem enviar corpo ou chave de gravação", async () => {
    fetchMock.mockResolvedValue(Response.json([{ id: "demo" }]));
    await expect(api("atendimentos")).resolves.toEqual([{ id: "demo" }]);
    expect(fetchMock).toHaveBeenCalledWith("/api/atendimentos", {
      method: "GET", headers: undefined, body: undefined,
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

  it("renova a chave quando o conteúdo da tentativa muda", async () => {
    fetchMock.mockRejectedValue(new Error("offline"));
    await expect(api("atendimentos/demo", "PATCH", { idade: 30 })).rejects.toThrow();
    await expect(api("atendimentos/demo", "PATCH", { idade: 31 })).rejects.toThrow();
    expect(fetchMock.mock.calls[0][1]!.headers).not.toEqual(fetchMock.mock.calls[1][1]!.headers);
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
