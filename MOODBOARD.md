# Moodboard — Gridlume (Business Intelligence Dashboard)

## Concept
A night-shift control room for business numbers: one wall of glowing instruments that leadership, operations and data teams all read the same way.

## Feel
Calm, precise, nocturnal, instrument-grade.

## Palette
| Token | Value | Use |
|---|---|---|
| --color-canvas | oklch(0.17 0.035 262) midnight navy | page background |
| --color-night | oklch(0.135 0.03 264) | deeper bands, sidebar, inputs |
| --color-panel / --color-panel-2 | oklch(0.205 0.04 260) / oklch(0.245 0.045 258) | chart panels, dialogs |
| --color-line | oklch(0.33 0.045 256) | hairlines, gridlines |
| --color-ink | oklch(0.96 0.01 240) | main text |
| --color-muted / --color-faint | oklch(0.74 0.03 248) / oklch(0.58 0.035 252) | secondary text, axis labels |
| --color-cyan | oklch(0.83 0.13 214) | primary signal: buttons, active states, glow |
| --color-amber | oklch(0.83 0.15 74) | second signal: live dots, AI, numbers, filters |
| --color-up / --color-down | green / coral | change and status only, always with ▲▼ and words |
| --color-s1…s6 | #01a2c5 #c48225 #36a558 #cc4a7c #7d5cc7 #8a8b3e | chart series, fixed order — passed the dataviz palette validator against the dark panel (lightness band, chroma, CVD, contrast) |

## Type
- Display: Chakra Petch 600/700 — hero (4.4rem desktop / 2.6rem phone), section headings (3rem), widget titles.
- Body: Barlow 400–600.
- Figures & labels: Space Mono — axis ticks, kickers ("02 / Data sources"), KPI deltas, schema badges.

## Pages & sections
- Home: Hero chart wall (two-line headline + text/CTAs, KPI tiles row, area/bar/donut wall over the live sample) → Movers ticker → "One wall, three ways of reading it" (leadership / operations / data teams) → "From a CSV to a chart in under a minute" (clickable schema detection) → "Charts that explain themselves" (AI) → "Targets that stay honest" (goals) → "The Monday report writes itself" (owner-only email card) → In use (counters + quotes) → closing CTA.
- Product: tabbed feature groups, screen photo band, FAQ accordion.
- Pricing: monthly/yearly toggle, three plans in ₹.
- Contact: validated form (sendToOwner), office photo, details.
- 404: "This chart has no data".
- /app: Dashboards (editor, range, filters, drill-down, PDF/CSV export, explain, what changed), Breakdowns (region × team matrix + drill trend), Goals, Data sources (CSV upload/paste + schema detection), Reports (schedule, next send, send now, history).

## Imagery
Cinematic night photography lit only by screens: cyan and amber chart glow, deep navy shadows, people seen from behind (no faces, no readable text). Files: team-leadership.jpg, team-ops.jpg, team-data.jpg, screen-closeup.jpg, office-dusk.jpg. Charts are never images — always live SVG/HTML.

## Motion & interaction
Hero area line draws itself in with a glow and a scan-light sweep; KPI numbers count up; blinking LIVE dots; movers marquee; goal bars fill on scroll; cards lift on hover; every chart has hover read-outs; bars and slices drill down on click.

## Departures
1. The hero is a working chart wall across the full width (no hero image, no headline-left/card-right): KPI tiles directly under a short headline.
2. Sections are numbered like instrument channels (01 / … 06 /) with tick-mark rulers and corner brackets instead of cards-with-icons; the report section shows a light "paper" email card tilted against the dark room.
