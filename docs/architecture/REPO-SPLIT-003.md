# REPO-SPLIT-003: all remaining repositories staged by Location

Status: DRAFT. Date: 2026-12-13. Follows DEC-009 to DEC-013 in `OWNER-DECISIONS.md`. Private repositories are not named here.

## What was done

1. Attached and shallow-cloned, read-only, the remaining private and archived repositories (19), and surveyed the 50 earlier public clones.
2. Assigned each code base to a Location: whole-repo where it is single-purpose, folder-level for four large ones, and by the owner-decided evidence paths for the core platform repo.
3. Staged copies with TOOL-EXTRACT-001 (fixed version): 9522 files in 64 code bases.
4. Scanned staged content for credential patterns. 40 files matched: 31 matches were placeholder or local database URLs, 7 were `sk-` look-alikes in URL slugs or test fixtures, 3 were the documented AWS example key. Two config files holding a database URL with a password were withheld from the upload; the owner should review them at source.
5. Uploaded to the private Drive review folder as new files (15 files of 7 MB or less, because the connector limits uploads to about 7 MB). `B2_00_README.txt` there explains how to rejoin the split parts.

## Files staged per Location

| Location | Name | Files |
|---|---|---:|
| PID-LUM | Luminous | 3096 |
| UNASSIGNED | Unassigned | 2816 |
| PID-INF | Infinity | 1125 |
| PID-TWH | The Town Hall | 587 |
| PID-ARC | Arcadia | 208 |
| PID-LIB | The Library | 196 |
| PID-OBS | The Observatory | 174 |
| PID-ART | The Artifactory | 171 |
| PID-DEV | DevOcity | 159 |
| PID-HVE | The HIVE | 97 |
| PID-THB | Turing's Hub | 89 |
| PID-CTL | The Citadel | 75 |
| PID-NXS | The Nexus | 62 |
| PID-CRX | Cryptex | 60 |
| PID-VR3 | VRAR3D | 57 |
| PID-RBA | Royal Bank of Arcadia | 52 |
| PID-TRQ | Tranquility | 47 |
| PID-LTH | The Lighthouse | 37 |
| PID-DOC | DocUtari | 36 |
| PID-AEX | Arcadian Exchange | 35 |
| PID-WRK | The Workshop | 35 |
| PID-CHR | ChronosSphere | 33 |
| PID-LAB | The Lab | 33 |
| PID-VOI | The Void | 28 |
| PID-DGR | The Digital Grid | 23 |
| PID-TCP | The Chaos Party | 22 |
| PID-TFL | TranceFlow | 21 |
| PID-ICB | The Ice Box | 21 |
| PID-DUT | Section 7 | 16 |
| PID-TKG | TateKing | 16 |
| PID-FAB | Fabulousa | 15 |
| PID-ACA | The Academy | 14 |
| PID-IMG | Imaginarium | 12 |
| PID-SPK | The Spark | 11 |
| PID-APM | API Marketplace | 5 |
| PID-TNK | Think Tank | 5 |
| PID-STD | The Studio | 5 |
| PID-TMR | tAimra | 4 |
| PID-RES | Resonate | 4 |
| PID-WRA | Warp Radio | 4 |
| PID-IMD | I-Mind | 4 |
| PID-WTP | The Warp Tunnel | 4 |
| PID-BSM | The Basement | 4 |
| PID-SPS | Sashas Photo Studio | 4 |

## How sure the assignments are

Repo-level and folder-level assignments by confidence: high 20, medium 24, low 20. High means the name and the README agree. Medium means the README suggests it. Low is a guess and is flagged for the owner.

## Honest limits

- Assignment is by name, README and folder names. I did not read every file.
- Two large monorepos are held wholly under Luminous because their internal split needs a deeper pass: they hold a client, a server, about 135 services and about 75 API routers. About 29 MB of the upload is this.
- 3,000+ files of the core platform repo are UNASSIGNED because the evidence file only names the worker folders.
- Several small `-ai` repos are 60-line stubs with a one-line role. Their Location is inferred from that line and is low confidence.
- Some Locations in the catalogue received nothing and some received only stubs.

## Next

1. Owner reviews the low-confidence rows (the private table is in the Drive review folder).
2. Deeper pass on the two Luminous monorepos and the unassigned core-platform files.
3. Drive ZIP work (DEC-013): the connector can save a downloaded ZIP to disk without passing its bytes through the conversation, so own ZIPs can be extracted and filed. 17 own packs are already extracted and classified by Location; the remaining pages of the ZIP search and the larger repo snapshots are still to do. See `logs/ACTIVITY-LOG.md`.
