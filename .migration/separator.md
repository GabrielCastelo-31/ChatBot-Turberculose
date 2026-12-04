# separator

2026-12-03, golden pair via CLI (`shadcn@4.24.0` `base-nova`), migrated cleanly to `@base-ui/react/separator`.

## Changed

- `frontend/src/components/ui/separator.tsx`: replaced `Separator as SeparatorPrimitive` from `radix-ui` with `Separator as SeparatorPrimitive` from `@base-ui/react/separator` (dropped `decorative` prop) via `npx shadcn@latest add separator --overwrite -y`.
- Leftover scan (`grep -n "radix-ui\|@radix-ui\|IconPlaceholder" frontend/src/components/ui/separator.tsx`): clean (0 matches).

## Left alone

- App consumers (`frontend/src/access.tsx`, `frontend/src/sidebar.tsx`, `frontend/src/main.tsx`): none passed `decorative`, so no call-site edits were needed.

## Behavior changes

- Base UI `Separator` drops Radix's `decorative` prop and renders `role="separator"` with `aria-orientation`.

## Verify by hand

- Visually inspect horizontal dividers in the stage sidebar, account list, visit list, and review summary on both desktop and mobile widths.
