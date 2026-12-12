# Job Description Portfolio (ARCH-JDP-001, v0.1.0, DRAFT for owner correction)

Source: Google Drive, `The Townhall` tree. Read on 2026-12-05, read-only. Nothing in Drive was changed.

## What was found, and what it is

| Drive item | Finding |
|---|---|
| `job-descriptions/` (parent `1ti8p1vsVzYqrcy3eXwP1B7qIDl0cAB0Y`, files dated 2026-10-22) | `INDEX.md` plus 13 role files. All 13 read in full. |
| `Job Descriptions/` (parent `1kgYs3eNTksIDgyNmbhSKUcC94mOukd0L`) | Query for its children returned nothing. Treated as empty or inaccessible, not as "no content". |
| An older copy of 9 of the same files (parent `1AiCAwq3x6hwRlewfdjky0S8rCxicRoJV`, dated 2026-10-16) | File sizes differ from the newer copies (e.g. ISMS 2451 vs 2339 bytes), so these are **earlier versions, not identical duplicates**. Not diffed yet. |
| `TEMPLATE-JOB-DESCRIPTION.md` and `generate_job_descriptions.py` | Two copies of each (2026-10-16 and 2026-10-22). The script generates the 13 files; not read. |

The 13 files are **human compliance roles** written for ISO 27001 A.5/A.6 and SOC 2 CC1, status "Template — requires
executive appointment". They are Tier 0 (Human Governance) roles. They are not AI, agent or bot job descriptions.
The compliance artefacts they cite (PROC-*, POL-*, the BIBLEs, RACI-MATRIX, COMPLIANCE-BLUEPRINT) live elsewhere in
Drive and were **not read** here, so the "owned artefacts" column below is copied from the JDs, not verified.

## Portfolio (13 roles) mapped to Locations

Mapping is my reading from each role's summary and the Location profiles in `LOCATION-CATALOGUE.md`. It is a
proposal. "Gap" means I found no Location that plainly owns the work.

| Portfolio ID | Drive JD | Role (human, Tier 0) | Primary Location(s) | Supporting Location(s) | Prime / hub owner | Fit |
|---|---|---|---|---|---|---|
| PORT-JD-001 | JD-ISMS-001 | ISMS Lead | The Town Hall (PID-TWH) | The Observatory (PID-OBS) | Cornelius MacIntyre (hub) | Good |
| PORT-JD-002 | JD-PRI-001 | Data Protection Officer | The Town Hall (PID-TWH) | DocUtari (PID-DOC), The Basement (PID-BSM) | Norman Hawkins / The Guardian | Partial |
| PORT-JD-003 | JD-SEC-001 | CISO | Cryptex (PID-CRX) | Ice Box, Warp Tunnel, Void, Lighthouse, Infinity | The Guardian | Good |
| PORT-JD-004 | JD-CAB-001 | CAB Chair | DevOcity (PID-DEV) | The Town Hall (ITIL scans) | Trancendos | Good |
| PORT-JD-005 | JD-ENG-001 | Engineering Lead | The Lab (PID-LAB) | The Workshop, The Chaos Party | The Dr. | Good |
| PORT-JD-006 | JD-AI-001 | AI Governance Lead | Turing's Hub (PID-THB) | The Spark (AIBOM, registry), Luminous | Cornelius MacIntyre | Partial |
| PORT-JD-007 | JD-HR-001 | HR / People Lead | Tranquility (PID-TRQ) | The Academy (training attestation), I-Mind | Savania | Partial |
| PORT-JD-008 | JD-FIN-001 | Finance Controller | Royal Bank of Arcadia (PID-RBA) | Arcadian Exchange | Dorris Fontaine | Good |
| PORT-JD-009 | JD-LEG-001 | Legal Counsel | The Town Hall (PID-TWH) | DocUtari (contracts) | none | **Gap: no legal Prime** |
| PORT-JD-010 | JD-PRM-001 | Procurement Lead | Royal Bank of Arcadia (PID-RBA) | API Marketplace (supplier/vendor integrations) | Dorris Fontaine | Partial |
| PORT-JD-011 | JD-HSE-001 | Health & Safety Lead | none clear | Tranquility (wellbeing) | Savania | **Gap: physical H&S is not a platform Location** |
| PORT-JD-012 | JD-IT-001 | IT Operations Lead | The Citadel (PID-CTL) | DevOcity, The Observatory | Trancendos | Good |
| PORT-JD-013 | JD-DAT-001 | Data Governance Lead | The Basement (PID-BSM) | DocUtari, The Library | Norman Hawkins | Good |

Decisions needed from the owner: the 3 partial/gap items above (DPO placement, Legal Prime, H&S), and whether the
CAB Chair belongs to DevOcity or The Town Hall.

## Constraints that shape the AI/agent/bot step

- **The DPO must be an independent human.** UK GDPR Art. 37 is the cited authority and the JD itself requires
  independence. An AI can assist the DPO (draft records, track DSR deadlines). It cannot hold the role.
- The same applies to the CISO, Legal Counsel and Finance Controller as *accountable* roles: the platform can
  prepare evidence and run checks; a named human signs. This matches Tier 0 in the hierarchy.
- All 13 JDs say appointment and the live HRIS record stay operational (outside this repository). Nothing here
  records a named person.

## Archive and merge status (nothing deleted)

- No Drive file has been changed, moved or trashed. This connector reports `canEdit`/`canTrash` false on all of
  these files, so it could not delete them in any case.
- The older 2026-10-16 copies must be diffed against the 2026-10-22 files before anything is called superseded.
- Archive-before-delete applies: copy to an Archive folder for human review; the owner removes originals.
