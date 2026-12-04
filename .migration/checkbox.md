# checkbox

2026-12-03, golden pair via CLI (`shadcn@4.24.0` `base-nova`), migrated cleanly to `@base-ui/react/checkbox`.

## Changed

- `frontend/src/components/ui/checkbox.tsx`: replaced `Checkbox as CheckboxPrimitive` from `radix-ui` with `Checkbox as CheckboxPrimitive` from `@base-ui/react/checkbox` via `npx shadcn@latest add checkbox --overwrite -y`.
- Leftover scan (`grep -n "radix-ui\|@radix-ui\|IconPlaceholder" frontend/src/components/ui/checkbox.tsx`): clean (0 matches).

## Left alone

- App consumers (`frontend/src/access.tsx`, `frontend/src/clinical-fields.tsx`): already pass boolean `checked` and `(checked) => checked === true` to `onCheckedChange` (no `"indeterminate"` usage); verified compatible with Base UI's `(checked: boolean, eventDetails)` signature.

## Behavior changes

- Base UI separates `indeterminate` into its own boolean prop instead of `checked="indeterminate"`, and passes `(checked: boolean, eventDetails)` to `onCheckedChange`.

## Verify by hand

- Toggle extrapulmonary location checkboxes in `DiagnosisForm`, custom frequency confirmation in `ConcomitantForm`, and the required privacy notice checkbox in `LoginForm` (verify clicking both the box and its `<Label>`, keyboard `Space`, and native form `required` validation on submission).
