# Micromouse Timer — referee UI design and audit

## Design references and scope

Review based on [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)
(MIT), its [SKILL.md](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/SKILL.md)
and quick reference. Applied the existing-UI audit checklist manually to the
PyQt6 implementation; its framework-specific code and generator are not used.
This is a native desktop competition control surface, not a marketing page.
The visual design is an original adaptation, with SRC branding retained.

## Audit

| Finding | Decision |
|---|---|
| Run clock and session countdown had equal weight | Prominent dark run clock; countdown, best and runs in a secondary row |
| Minimum dashboard height was 760 logical pixels | Reduce to 700; stable card geometry and vertical scroll only when needed |
| Connection state did not distinguish connecting | Explicit connecting state; avoid repeated restyling |
| Vision readiness was mostly in the footer/configuration dialog | Dedicated textual readiness directly below preview |
| Fixed SRC avatar for every team | Initials derived from selected team |
| Small muted text and scattered color choices | Stronger secondary contrast, common semantic tokens in ui/theme.py |
| Inputs lacked accessible names and label association | Add names and buddies for team/duration; named clock/status labels |
| Frequent header stylesheet updates | Apply only when state changes |
| Video view and ROI mapping already stable | Retain existing coordinate mapping and geometry isolation |
| Multiple workspaces not yet present | Add real navigation when each workspace exists; no nonfunctional buttons |

## Design system

- Audience: referees, organizers and live broadcast operators, frequently
  under time pressure. Compact technical console with low decorative motion.
- Keep camera largest, run clock prominent, timing state explicit in text.
  Primary action teal; destructive/session stop red; neutral controls secondary.
- Native system font for UI, fixed-width clock figures; 12px supporting text,
  13px controls, 16px headings, responsive run clock. Logical Qt dimensions,
  not physical screen pixels.
- Semantic palette in `microtimer/ui/theme.py`: background, surface, ink,
  muted, border, focus, primary, danger and run states.
- Stable 8/12/16 logical-pixel spacing, no animation of video geometry.
  Desktop targets at least 32px (touch-only rules are not assumed).
- Test layouts at 760x480, 1024x640, 1440x900 and 1920x1080 logical pixels.
  Test mixed-DPI physical displays separately.
- No color-only warnings; retain keyboard focus, tooltips for elided detail,
  plain-text labels. Existing ROI drawing still requires pointer input.

## Competition & Live Studio roadmap

1. **Referee UI foundation** — current local patch; visual hierarchy, diagnostics,
   typography and compact layout. Regression test timing and ROI.
2. **Competition persistence** — SQLite schema, events, teams, rounds,
   sessions and runs. Store immutable measured timestamps, explicit invalidation
   and ranking policy. Import/export with validation, migrate from current sessions.
3. **Competition Manager** — real app navigation; create/import teams, queue,
   session handoff, ranking, audit trail, results export. No silent deletion
   of valid measurements.
4. **Local broadcast service** — independent, read-only state snapshot;
   loopback bind by default, no stream keys, no remote referee actions.
   HTML timer overlay, leaderboard and spectator layout. WebSocket or polling
   benchmark; no video re-encoding or synchronous network work on timing thread.
5. **Broadcast Studio** — OBS Browser Source setup, clean 16:9 program views,
   separate spectator/full-screen display; scene presets, next team and break.
   OBS handles Facebook/YouTube output; never require live network for timing.
6. **Integration and validation** — 60-minute real camera/OBS soak test,
   CPU/RSS/frame latency, independent timing reference, disconnect/recovery,
   Windows/Ubuntu CI, mixed-DPI physical displays. Verify copyright permissions
   and dependency licensing before packaged release.

Use small independent changesets in a development branch before merging;
do not rewrite vision, timer or capture code as part of visual redesign.
