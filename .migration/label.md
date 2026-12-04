# label

2026-12-03, golden pair via CLI (`shadcn@4.24.0` `base-nova`), migrated cleanly to native `<label>`.

## Changed

- `frontend/src/components/ui/label.tsx`: replaced `Label as LabelPrimitive` from `radix-ui` with a native `<label>` element via `npx shadcn@latest add label --overwrite -y`.
- Leftover scan (`grep -n "radix-ui\|@radix-ui\|IconPlaceholder" frontend/src/components/ui/label.tsx`): clean (0 matches).

## Left alone

- `frontend/src/components/ui/field.tsx`: imports `@/components/ui/label` without Radix-specific props, intentionally untouched.

## Behavior changes

- Native `<label>` does not suppress double-click text selection on the label itself (Radix's `LabelPrimitive` prevented default on `mousedown` when `detail > 1`); `select-none` class preserves visual feel.

## Verify by hand

- Click field labels in login, opening, diagnosis, prescription, and concomitant forms; confirm clicking each label focuses the linked `<input>`, `<select>`, `<textarea>`, or toggles the linked `Checkbox`.
