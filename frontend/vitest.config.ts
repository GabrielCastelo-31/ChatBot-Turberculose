import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["src/**/*.test.ts"],
    coverage: {
      provider: "v8",
      // Cobertura dos módulos puros de adaptador HTTP e domínio de navegação/diff do frontend.
      include: ["src/adapters/http/client.ts", "src/domain/navigation.ts"],
      reporter: ["text", "json-summary", "lcov"],
      thresholds: { lines: 90, statements: 90, functions: 90, branches: 90 },
    },
  },
});
