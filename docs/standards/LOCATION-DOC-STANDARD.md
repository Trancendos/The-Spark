# Location documentation standard (STD-LOCDOC-001, v0.1.0, DRAFT for owner review)

Every Location has one profile document, `docs/locations/<slug>.md`, with the 14 sections defined in
`config/location-doc-standard.json` (LDS-01 to LDS-14). The standard is the JSON file; this page explains how it is applied.

**Accurate.** Sections LDS-01, 02, 04, 05, 06 come from the Master Framework copy (`config/master-framework-locations.json`).
LDS-11 and LDS-12 come from measured repo evidence (`docs/architecture/LOCATION-EVIDENCE.json`). Nothing else is invented:
a field no source supplies is written `TO CONFIRM`.

**Comprehensive.** A section counts as complete only if it exists and has no `TO CONFIRM`. `python tools/location_docs.py audit`
prints each Location's completeness and exits 1 while any gap remains. The score is a floor on how much is written down, not a
judgement that what is written is right; correctness of owner-supplied sections needs the owner or the Location's lead.

**No overlap.** LDS-03 must say what the Location does NOT do and which Location does it instead.
`python tools/location_docs.py overlap` flags pairs of Locations whose stated functions, power-ups, Lead AI or code path coincide.
It is a similarity heuristic: a flagged pair is a question for the owner, not a finding of fault.

**Tools.** `generate` writes missing profiles and never overwrites an existing one (edit by hand; archive before replacing).
`audit` and `overlap` are read-only. All three exit 2 on unreadable or malformed input.

**Not covered yet.** Whether each Location's text is true of its code (needs a human or Location-lead review), wireframes,
storyboards and style guides (separate documents per the owner's preferences), and the Docs/Zero-cost/Harmonised stages of
the completion workbook.

## Glossary (owner, 2026-12-11, DEC-005)

Pillar = Domain. Location = Application (or Service/Services). Dimensional = a shared function or Service.
Prime = Manager. Lead AI = Team Leader (App Manager); one Lead AI may lead several Locations (DEC-004).
Agents = Team members. Bots = Junior team members.

## Drafting boundaries

`python tools/location_docs.py boundaries` drafts LDS-03 for every Location from the Master Framework and the placement rules
and writes `docs/architecture/LOCATION-BOUNDARIES.md`. Drafts carry the marker `UNCONFIRMED`; the audit counts a section with
that marker as incomplete until the owner or a Location lead edits the text and removes it. The command only replaces an
LDS-03 that still holds the generated placeholder; replaced text is appended to `archive/docs-replaced/LDS-03-placeholders.md`.
