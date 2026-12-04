# button

2026-12-03, golden pair via CLI (`shadcn@4.24.0` `base-nova`), migrated cleanly to `@base-ui/react/button`.

## Changed

- `frontend/src/components/ui/button.tsx`: replaced `Slot` from `radix-ui` (`asChild`) with `Button as ButtonPrimitive` from `@base-ui/react/button` via `npx shadcn@latest add button --overwrite -y`.
- Leftover scan (`grep -n "radix-ui\|@radix-ui\|IconPlaceholder" frontend/src/components/ui/button.tsx`): clean (0 matches).

## Left alone

- `frontend/src/components/ui/alert.tsx`, `card.tsx`, `field.tsx`, `input.tsx`, `native-select.tsx`, `table.tsx`, `textarea.tsx`: non-Radix wrappers (pure HTML/Tailwind + Lucide), intentionally untouched.
- `frontend/src/toast.tsx`: uses `react-toastify` (not Radix), kept intact; consumer updated to use shadcn `Button`.

## Behavior changes

- `asChild` is replaced by Base UI's `render` prop (`ButtonPrimitive.Props`). No app call sites used `asChild`.

## Verify by hand

- Click primary, outline, secondary, ghost, and destructive buttons across login, visit list, stage sidebar, and form actions; verify disabled states prevent clicks and keyboard `Tab` / `Enter` / `Space` activation works with visible focus ring.
