# LOCATION-DELIVERY-PLAN-001 - per-Location delivery process and current state

Status: proposal for owner review (DEC-023). Written 2026-12-14. Every figure below is measured or stated as unknown; nothing here says a Location is finished.

## 1. The process the owner set (applied to every Location)

| Step | Goal | State today | What I can do | What I need / who acts |
|---|---|---|---|---|
| 1 | Split the files and harvest from repos | Partly done. Repo scans, split map and 55 part archives exist; archives uploaded to Drive Incoming folders. Not unpacked. About 20 low-confidence assignments and 18 unassigned groups wait for review. | Re-run the split and filing tools; unpack in the sandbox and re-file. | DocUtari role unpacks in Drive; owner reviews the low-confidence list. |
| 2 | Move the repos into the infinity-trancendos GitHub environment | Not done. My GitHub access covers only the Spark repository. | Produce the exact move list per repo from `config/split-map.json`. | **Owner moves them** (or adds the target repositories to my session). |
| 3 | Analyse context and content; give a progress % and bar | Baseline below (evidence-based, unverified). | `tools/location_progress.py`; re-run after each verification. | Per-Location test runs to replace "exists" with "passes". |
| 4 | Brainstorm, research, investigate what code is needed and what I need | Not started per Location. | Gap analysis per Location from the evidence and the Location docs. | Repo checkouts for each Location; a free local test runner (no GitHub Actions); decisions on stack. |
| 5 | Investigate sites that host templates, design structures and standards | Not started. | Web research; every candidate goes through the dependency and licence tracker (free, backups, no cost risk). | None. |
| 6 | Recalculate whether the templates help; go or no-go | Not started. | Benefit, cost and licence assessment per template set. | **Owner decides go or no-go.** |
| 7 | Develop agile epics and stories for end-to-end development | Not started. | Epics and stories with Product, Service, Function, Issue and Task IDs and versions, per Location. | Owner approval of scope. |
| 8 | Approval: Tristuran reviews alignment, Cornelius signs | Not started. Tristuran is the Lead AI (Tier 3) of The Town Hall; Cornelius MacIntyre is the Orchestrator for Architecture. | Prepare the review pack and a sign-off record. | I cannot sign for either of them and cannot message them from here; the review runs through the Town Hall process or through you. |
| 9 | Build, then present to the gate review board | Not started. | Build the approved work; assemble the completed solution pack. | Board of specialist AIs assesses; sign-off or feedback. |

Feedback from the board is raised as requests or incidents and converted into epics and stories. If a mistake happens or knowledge is forgotten, a lessons-learned review follows: what happened, why, and the actions that stop it recurring. This feeds the federated learning record (`config/scan-lessons.json` is the first register; L-011 is the first entry raised this way).

## 2. Current state baseline (step 3)

How the figure is made: code present, tests present and service deployed are each worth 1.0 only when **verified**. The evidence can award only 0.5 for "tests exist" and 0.5 for "service defined in compose", so an unverified Location tops out at **67%**. A stage that does not apply (shared directory, or code that runs inside the backend) is left out. Where only one stage applies the figure is not meaningful: Arcadia shows 100% on code existing alone and should be read as unknown. Evidence is from the Tranc3 scan of 2026-12-06 (43 Locations); it shows files exist, not that anything works.

| # | Location | PID | progress | bar | code LOC | own tests |
|---|---|---|---|---|---|---|
| 1 | Luminous | PID-LUM | 67% | `[#############-------]` | 2148 | 2 |
| 2 | The HIVE | PID-HVE | 67% | `[#############-------]` | 408 | 0 |
| 3 | The Nexus | PID-NXS | 67% | `[#############-------]` | 562 | 0 |
| 4 | The Town Hall | PID-TWH | 75% | `[###############-----]` | 3885 | 0 |
| 5 | API Marketplace | PID-APM | 75% | `[###############-----]` | 350 | 0 |
| 6 | Arcadia | PID-ARC | 100% | `[####################]` | 27013 | 1 |
| 7 | Arcadian Exchange | PID-AEX | 67% | `[#############-------]` | 662 | 0 |
| 8 | Royal Bank of Arcadia | PID-RBA | 67% | `[#############-------]` | 457 | 0 |
| 9 | The Artifactory | PID-ART | 33% | `[#######-------------]` | 386 | 0 |
| 10 | Warp Radio | PID-WRA | 50% | `[##########----------]` | 444 | 0 |
| 11 | Fabulousa | PID-FAB | 33% | `[#######-------------]` | 315 | 0 |
| 12 | Imaginarium | PID-IMG | 50% | `[##########----------]` | 617 | 0 |
| 13 | Sashas Photo Studio | PID-SPS | 50% | `[##########----------]` | 700 | 0 |
| 14 | TateKing | PID-TKG | 50% | `[##########----------]` | 1169 | 0 |
| 15 | The Studio | PID-STD | 50% | `[##########----------]` | 524 | 0 |
| 16 | TranceFlow | PID-TFL | 67% | `[#############-------]` | 1216 | 0 |
| 17 | ChronosSphere | PID-CHR | 67% | `[#############-------]` | 889 | 0 |
| 18 | DevOcity | PID-DEV | 50% | `[##########----------]` | 505 | 0 |
| 19 | Section 7 | PID-DUT | 50% | `[##########----------]` | 504 | 0 |
| 20 | The Citadel | PID-CTL | 50% | `[##########----------]` | 70 | 0 |
| 21 | Think Tank | PID-TNK | 75% | `[###############-----]` | 678 | 0 |
| 22 | Turing's Hub | PID-THB | 75% | `[###############-----]` | 1384 | 0 |
| 23 | The Chaos Party | PID-TCP | 50% | `[##########----------]` | 848 | 0 |
| 24 | The Digital Grid | PID-DGR | 67% | `[#############-------]` | 1194 | 0 |
| 25 | The Lab | PID-LAB | 50% | `[##########----------]` | 1007 | 0 |
| 26 | The Workshop | PID-WRK | 50% | `[##########----------]` | 0 | 0 |
| 27 | DocUtari | PID-DOC | 67% | `[#############-------]` | 799 | 0 |
| 28 | The Academy | PID-ACA | 50% | `[##########----------]` | 712 | 0 |
| 29 | The Basement | PID-BSM | 50% | `[##########----------]` | 433 | 0 |
| 30 | The Library | PID-LIB | 67% | `[#############-------]` | 948 | 0 |
| 31 | The Observatory | PID-OBS | 67% | `[#############-------]` | 895 | 0 |
| 32 | The Spark | PID-SPK | 75% | `[###############-----]` | 6065 | 0 |
| 33 | Cryptex | PID-CRX | 50% | `[##########----------]` | 1081 | 0 |
| 34 | Infinity | PID-INF | 67% | `[#############-------]` | 1958 | 3 |
| 35 | The Ice Box | PID-ICB | 33% | `[#######-------------]` | 247 | 0 |
| 36 | The Lighthouse | PID-LTH | 67% | `[#############-------]` | 337 | 0 |
| 37 | The Void | PID-VOI | 67% | `[#############-------]` | 583 | 0 |
| 38 | The Warp Tunnel | PID-WTP | 33% | `[#######-------------]` | 417 | 0 |
| 39 | I-Mind | PID-IMD | 50% | `[##########----------]` | 709 | 0 |
| 40 | Resonate | PID-RES | 50% | `[##########----------]` | 683 | 0 |
| 41 | Tranquility | PID-TRQ | 50% | `[##########----------]` | 456 | 0 |
| 42 | VRAR3D | PID-VR3 | 67% | `[#############-------]` | 1415 | 0 |
| 43 | tAimra | PID-TMR | 50% | `[##########----------]` | 477 | 0 |

Platform mean over 43 Locations with an applicable stage: 58%. Unverified ceiling is 67%.

## 3. What to read from the baseline

- Highest real signal: Locations with a production compose service and tests found (67%).
- Lowest: The Artifactory, Fabulousa, The Ice Box and The Warp Tunnel at 33% (code present, no tests, no production service).
- 41 of 43 Locations have no tests of their own; the "tests exist" credit mostly comes from other test files that mention the Location.
- No Location has a verified pass. The next step that moves any number is running each Location's tests and recording the result.

## 4. Things I need to do this properly

1. Checkouts of the repositories behind each Location (the owner moving them in step 2 makes this possible).
2. A free local test runner approach for each stack, with no GitHub Actions, workflows or Cloudflare Workers.
3. The low-confidence assignment list and the 18 unassigned groups resolved.
4. Confirmation of how Tristuran and Cornelius receive a review pack (Town Hall process, or through you).
