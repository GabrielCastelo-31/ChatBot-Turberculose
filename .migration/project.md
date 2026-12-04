# project

2026-12-03, whole-project migration via golden pair CLI (`shadcn@4.24.0`, `radix-nova` -> `base-nova`), all 5 Radix wrappers migrated to `@base-ui/react` and `radix-ui` removed.

## Changed

- `frontend/components.json`: flipped `style` from `"radix-nova"` to `"base-nova"`.
- `frontend/package.json` & `frontend/package-lock.json`: installed `@base-ui/react` and uninstalled `radix-ui` (removed 69 transitive packages; `npm audit --audit-level=high`: 0 vulnerabilities).
- Migrated wrappers in dependency order: `button.tsx`, `label.tsx`, `badge.tsx`, `separator.tsx`, `checkbox.tsx` (per-component reports in `.migration/`).
- App consumer sweep across `frontend/src/` (`access.tsx`, `clinical-fields.tsx`, `fields.tsx`, `sidebar.tsx`, `main.tsx`, `toast.tsx`): 0 Radix-only props (`asChild`, `decorative`, `activationMode`, etc.) found; all `Checkbox` call sites verified against Base UI's boolean `onCheckedChange`.
- Global leftover scan (`grep -rn "radix-ui\|@radix-ui\|IconPlaceholder" frontend/src/`): clean (0 matches; **0 wrappers remain on Radix**).

## Left alone

- Non-Radix UI wrappers (`alert.tsx`, `card.tsx`, `field.tsx`, `input.tsx`, `native-select.tsx`, `table.tsx`, `textarea.tsx`): pure HTML/Tailwind/Lucide, no Radix imports.
- `react-toastify` (`frontend/src/toast.tsx`): non-Radix toast library kept per project CSP policy (`default-src 'self'`).

## Behavior changes

- See individual component reports (`button.md`, `label.md`, `badge.md`, `separator.md`, `checkbox.md`) for per-primitive deltas (`render` vs `asChild`, native `<label>`, `Separator` dropping `decorative`, `Checkbox` separate `indeterminate` prop).

## Verify by hand

- Run `make build && make dev`, sign in, navigate all stages via `StageSidebar`, toggle checkboxes in Diagnosis / Concomitants / Registration, trigger a validation error toast, and confirm zero browser console or CSP violations.
