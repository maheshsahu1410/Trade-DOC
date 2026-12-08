# UX standards

Status: **in progress**

## Design system

UI is built on **[shadcn/ui](https://ui.shadcn.com/)** (Radix primitives + Tailwind + CVA):

- Existing: `Button`, `Card`, `Badge`, `Alert`, `Input`, `Label`, `Separator`, `Sidebar`, `Tooltip`, `Popover`, `Table`
- Added for trades workbench: `Select`, `Progress`, `Skeleton`, `ScrollArea`

Prefer these over raw HTML controls. Motions use `tailwindcss-animate` (`animate-in`, fade/zoom on Select) plus light page enter (`.animate-in-fade` / `.animate-in-up`).

## Rules

- Realtime progress: poll pack/trade `progress_*` while status is processing
- Loading bar must reflect `progress_current / progress_total` when available (`Progress` + `ProgressBar`)
- Prefer purposeful motion (fade/slide, hover translate) — not decorative noise
- Long actions (OCR, attest, discrepancy) never leave the user without visible progress
- Use `Badge` for status/severity; `Skeleton` for first load; `Select` instead of native `<select>`
- Avoid clutter: no redundant sidebar widgets or filler Settings cards
