# badge

2026-12-03, golden pair via CLI (`shadcn@4.24.0` `base-nova`), migrated cleanly to `@base-ui/react/use-render`.

## Changed

- `frontend/src/components/ui/badge.tsx`: replaced `Slot` from `radix-ui` (`asChild`) with `useRender` + `mergeProps` from `@base-ui/react` (`render` prop) via `npx shadcn@latest add badge --overwrite -y`.
- Leftover scan (`grep -n "radix-ui\|@radix-ui\|IconPlaceholder" frontend/src/components/ui/badge.tsx`): clean (0 matches).

## Left alone

- App consumers (`frontend/src/access.tsx`, `frontend/src/sidebar.tsx`, `frontend/src/main.tsx`, `frontend/src/clinical-fields.tsx`): none used `asChild`, so no call-site edits were needed.

## Behavior changes

- `asChild` is replaced by Base UI's `render` prop. No app call sites used `asChild`.

## Verify by hand

- Verify status badges in account administration (`Aprovada`, `Pendente`, `Revogada`), role/unit badges in top navigation, stage/regimen badges in sidebar and visit list, and catalog term-kind badges in concomitant suggestions.
