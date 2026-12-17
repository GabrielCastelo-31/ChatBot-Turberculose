import { existsSync } from "node:fs";
import { loadEnvFile } from "node:process";

if (existsSync(".env")) {
  loadEnvFile(".env");
}

const backendUrl = process.env.BACKEND_URL;
if (!backendUrl) {
  throw new Error("Defina BACKEND_URL com a origem HTTPS da API.");
}

const backend = new URL(backendUrl);
if (backend.protocol !== "https:" || backend.href !== `${backend.origin}/`) {
  throw new Error("BACKEND_URL deve ser uma origem HTTPS, sem caminho, credenciais ou parâmetros.");
}

export const config = {
  rewrites: [
    {
      source: "/api/:path*",
      destination: `${backend.origin}/api/:path*`,
    },
  ],
};
