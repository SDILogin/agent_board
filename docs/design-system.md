# Agent Board design system

Agent Board uses Bootstrap 5.3.8 as the documented component foundation and a small application theme layer in `static/board.css`. Bootstrap provides the shared interaction and component vocabulary; Agent Board owns the board layout, state semantics, and navy visual identity.

## Dependency and delivery

- Version is pinned to **Bootstrap 5.3.8**.
- CSS, JavaScript bundle, and the MIT license are vendored under `static/vendor/bootstrap/5.3.8/` and served by Flask's static route. The UI makes no runtime request to a CDN, external font, or other third-party host.
- `bootstrap.min.css` is loaded before `board.css`; `bootstrap.bundle.min.js` is loaded before the module controller (`board.js`).
- The license is retained in `static/vendor/bootstrap/5.3.8/LICENSE.txt` and must remain with the assets.
- To upgrade, obtain the matching official Bootstrap release assets, replace the contents of a new versioned directory, update both template URLs and this document, then run the browser suite and the responsive visual checks. Keep the previous directory until the upgrade is verified so rollback is a path change.

Bootstrap was selected over Material Web because Agent Board is a server-rendered, dependency-light page that needs documented vanilla-JavaScript components and stable local assets. Material Web's web components are in maintenance mode, while Bootstrap's component contracts and release packaging match this application's constraints.

## Theme tokens

The `:root` block in `board.css` is the single source for Agent Board tokens. `--ab-*` tokens are intentionally independent of Bootstrap's generated defaults and are mapped to the relevant `--bs-*` variables.

| Token group | Tokens | Use |
| --- | --- | --- |
| Color | `--ab-ink`, `--ab-muted`, `--ab-line`, `--ab-surface`, `--ab-canvas`, `--ab-navy`, `--ab-blue` | Text, borders, surfaces, page canvas, header, and links/focus |
| State | `--ab-todo`, `--ab-active`, `--ab-done` | TODO, in-progress, and done status labels only |
| Typography | `--ab-font-family`, `--ab-font-size`, `--ab-line-height` | System-only type stack and base rhythm |
| Spacing | `--ab-space-1` through `--ab-space-5` | Reusable quarter-rem spacing scale |
| Shape | `--ab-radius-sm`, `--ab-radius-md`, `--ab-radius-lg` | Control, card, and modal rounding |
| Elevation | `--ab-shadow-sm`, `--ab-shadow-lg` | Task cards and task detail modal |

## Component mapping

| Agent Board UI | Bootstrap foundation | Application-owned behavior |
| --- | --- | --- |
| Project selector | Compact content-level `nav nav-pills` / `nav-link` visual language | URL selection, TODO counts, active-task border state, ordered projects, roving tab focus, polling, and horizontal scrolling |
| Task and empty states | `card`, `card-body` | Compact adaptive task-grid rows, status indicators, icon-only copy actions, hover/focus description previews, and the empty state |
| Retry, copy, and close | `btn`, `btn-outline-*`, `btn-close` | Automatic five-second polling, copy feedback, and route-aware close behavior |
| State counts | `badge` | Neutral count presentation shared by every column |
| Load and link messages | `alert alert-warning` / `alert-info` | Existing live-region text and visibility |
| Task details | `modal`, `modal-dialog-centered`, `modal-dialog-scrollable` | Deep links, history, event loading, deletion handling, and focus restoration |
| Event history | `list-group` / `list-group-item` visual language | Event rendering and safe text insertion |

## Accessibility, responsive layout, and JavaScript ownership

- Existing landmark, heading, `role="tablist"`, `role="tab"`, `aria-selected`, `aria-controls`, `aria-labelledby`, status live regions, and visually-hidden copy status hooks remain part of the UI contract. Project tabs show the pending-task count beside the same circle symbol used by the board summary, while an amber border marks projects with in-progress work.
- Focus indicators are visible and use a high-contrast three-pixel outline. Project tabs use roving `tabindex` with Arrow, Home, and End support; the Bootstrap tab plugin is intentionally not used because project tabs own data fetching and URL state.
- The task detail uses Bootstrap modal semantics (`aria-modal`, labelled title, Escape/backdrop close, and focus return). Route/history behavior remains the responsibility of `board.js`; the vendor bundle supplies only the modal primitive.
- The dashboard uses one adaptive CSS Grid rather than fixed Kanban columns. It uses `repeat(auto-fit, minmax(270px, 1fr))`: narrow phones resolve to one column, foldable/tablet widths to two, and wider desktop screens to three or more. Task rows flow left-to-right and then top-to-bottom in status order: in progress, todo, done. The status summary is compact and the task-list hooks remain separate for rendering and accessibility.
- Every task row carries a small status indicator at the left. In-progress task rows use a lightweight CSS-only rotating ring, which becomes static when reduced motion is preferred; the compact status summary uses the same ring without animation. TODO and done use static symbols. Semantic TODO, in-progress, and done colors are reserved for these indicators and the summary; task surfaces, borders, and counts remain neutral.
- The product header is a compact text-led application bar containing only the Agent Board title and last-update time. Board data refreshes automatically every five seconds; retry remains available when a load fails. The header uses a slim accent rule rather than an avatar or profile-like brand mark. Project navigation is rendered as the first compact content section below the header.
- Dashboard task cards stay intentionally compact: the title opens the full modal and the adjacent icon-only button copies the reference. Pointer hover and keyboard focus may reveal a non-interactive description preview; touch users use the modal, which remains the authoritative detail surface. Icon-only controls require an accessible name and visible focus state.
- `board.js` owns API requests, DOM rendering, safe `textContent` insertion, polling, URL/history synchronization, and state transitions. Polling compares render keys before replacing project or task elements, and project selection adjusts only the pill row's horizontal scroll; background refreshes must not move the page or replace unchanged focused elements. Bootstrap owns presentational primitives and modal mechanics. `board.css` owns Agent Board tokens, Kanban layout, responsive behavior, and application-specific state styling.
