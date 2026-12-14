# Documentation scopes and gaps (DOC-SCOPES-001)

Status: proposal for owner review (DEC-015, DEC-016). Section 5 records the owner's answers.

## 1. What the Drive layouts look like today (read from Drive, 2026-12-13)

| Location folder | Layout inside it |
|---|---|
| Luminous | Four wrapper folders: Application, Documentation, Processing, Sub-Locations (Sub-Locations was created this morning), plus Archive. The Documentation folder holds the full numbered set below. |
| The Nexus | The same numbered set (02 to 11) directly at the Location root, plus Harmony (Cogs, Healers, Markers, Nodes, Registry), Archive and Incoming. No wrapper folders. |
| The Townhall | A different, shorter set: 01 Project Management, 02 Service Management, 03 The Agile, 04 Meeting Rooms, 05 Design Boards, 06 Legal and Governance, plus Harmony, From_Incoming and Superseded Versions. |

So at least three layouts exist, and the same topic gets a different number or name in each (for example Service Management is 02 in The Townhall and 06 in Luminous and The Nexus).

The numbered documentation set in Luminous (91 folders, 9 files):
01 Documentation (Framework with Financial and Legal Governance and Compliance; Job Descriptions and Roles; Policies and Procedures) / 02 Code Compliance and Governance (16 sub-folders) / 03 UX and UI / 04 Storyboards / 05 Guides / 06 Service Management (ITSM and CMDB) / 07 Health and Safety / 08 Security / 09 Project Management (Gate Reviews, Governance Board, Projects) / 10 Agile / 11 Sub-Apps, Modules and Nodes / C4 and Topology Diagrams.

## 2. Gaps found

1. **Mostly empty.** 91 folders hold 9 files. Only Framework, the job description seat charter, the living-documentation standard, one compliance and lifecycle pack, one UX/UI and storyboard kit, one ITSM/security/H&S/Agile pack, two sign-off papers and a gate-review handover exist. Folders such as Financial, Security (12 sub-folders), Health and Safety and Agile have no documents in them yet.
2. **Inconsistent layout** across Locations (table above), so a document cannot be found by a predictable path.
3. **No scope field.** Nothing says whether a document applies to the whole ecosystem or to one Location, so ecosystem-wide policies (for example Ecosystem_Master_Policies in The Townhall) sit beside Location documents.
4. **Missing subject folders.** There is no home for documents that belong to a kind of worker (AI, Agent, Bot) or a Job Description rather than to a place.
5. **Content that exists in the code and repos but not in Drive documentation:** service cards, nanoservice descriptions (for example the Stage Gates card), API specifications, database schemas and deployment guides found in the staged repositories and extracted packs. These are candidates to be filed under the matching numbered folder.

## 3. Scope model (proposal)

A document has one **scope** (where it applies) and may have one **subject** (who or what it is about). Wider scope wins unless a narrower document is stricter and does not contradict it.

| Scope | Applies to | Home |
|---|---|---|
| Ecosystem Wide | the whole platform | ecosystem policy folder at the top of the Drive tree |
| Pillar Wide | every Location in a pillar | the pillar folder |
| Location Wide | one Location | the Location's Documentation folder |
| Sub-Location Wide | one Sub-Location | its Sub-Locations folder |
| Power Ups Wide | the abilities (Power-Ups) listed per Location in the Master Framework (field "Key Power-Ups (Abilities)" in `config/master-framework-locations.json`, LDS-04 in the Location documentation standard) | ecosystem policy folder, plus each Location's Abilities section |
| Dimensional Wide | Dimensionals, which are shared-core services | the shared-core repository docs, summarised at ecosystem level |
| Underverse Wide | the Underverse: other companies associated with Trancendos, that is the owner's other projects | a separate top-level area outside the Location tree, with a link back to the ecosystem policies |
| Shard Wide | Shards: they interact with active Power Ups to add power and abilities, and are supplied by Infinity on demand | the Infinity Location's documentation, referenced from each Power-Up that uses them |
| Tiers Wide | every member of a tier (0 Human Governance, 1 Orchestrators, 2 Primes, 3 AIs, 4 Agents, 5 Bots) | ecosystem policy folder, one section per tier |

| Subject | Covers | Home |
|---|---|---|
| AI Based | one AI or all AIs (charter, directive, offline / local online / web modes) | the AI's repository docs, summarised in its Location |
| Job Description Based | one seat (duties, authority, escalation) | Job Descriptions and Roles |
| Agent Based | one Agent type (the one Agent an AI manages) | its AI's docs |
| Bot / Worker Based | one Bot type (the three Bot types an AI manages) | its AI's docs |

Rule that keeps the hierarchy intact: a document at a lower tier cannot grant itself more authority than the tier above it (a Bot cannot surpass an Agent, an Agent an AI, an AI a Prime, a Prime an Orchestrator).

## 4. Proposed next steps (none started)

1. Owner picks the one standard layout (see question).
2. Add a `scope` and `subject` line to the documentation standard so every new document declares them.
3. Build a gap list per Location from the numbered set: required, present, missing.
4. File the code-derived material (section 2, item 5) under the matching folder as new documents.
5. Only then create new Drive folders; the Drive connector can create folders and files but cannot move or rename existing ones, so existing folders would be mirrored, not moved.

## 5. Owner answers

1. **Layout (answered):** every Location follows Luminous's layout (Application, Documentation, Processing, Sub-Locations), and the same layout continues down into each Sub-Location so it is easy to digest and logical.
2. **Definitions (answered):** Dimensionals are shared-core services; the Underverse is other companies and projects associated with Trancendos; Power Ups are in the Master Framework file (they were: `config/master-framework-locations.json` carries them per Location, and I should have searched there before asking); Shards interact with active Power Ups to give more power and abilities and come from Infinity when required.

## 6. Open points

- Whether Underverse companies get the same Location layout, or a lighter one.
- Whether a Shard is documented once (in Infinity) or also per Power Up that uses it. Proposal: once in Infinity, referenced from each Power Up.

## 7. Drive changes made (2026-12-13, new folders only)

- Created Application, Documentation, Processing and Sub-Locations in each of the 35 Location folders that had no such wrapper: The Nexus, The Townhall, The Chaos Party, The HIVE, Chronos Sphere, ArcStream, Infinity, The Cryptex, Turing's Hub, API Marketplace, TheStudio, The Library, I-Mind, The Imaginarium, The Arcadian Exchange, The Royal Bank of Arcadia, The Observatory, The Workshop, Artifactory, TranQuility, Arcadia, The Citadel, Docutari, The Academy, The Spark, The Void, VRAR3D, The IceBox, The Lighthouse, TheLab, Resonate, DevOcity, tAImra, Think Tank, Section7. Checked afterwards: 140 folders, all 35 Locations have all four, no duplicates.
- Names are clean (no trailing space); Luminous's own wrapper names have a trailing space, which I did not touch.
- Nothing was moved, renamed or deleted: the existing numbered folders in The Nexus and The Townhall still sit beside the new wrappers until you decide how to fold them in (the connector cannot move items).
- The Drive Location tree has 36 folders against 44 Locations in the working set, so about eight Locations have no Drive folder yet; I have not yet identified which.
- Not yet done: the numbered documentation set (01 to 11 and C4 diagrams) inside each Documentation folder, and a Sub-Location template. Each Documentation folder is about 90 folders, so about 3,000 more in total.

## 8. What each folder is for (DEC-017) and answers to the open points (DEC-018)

| Folder | Purpose |
|---|---|
| Application | The Location's core code files and functionality. |
| Documentation | All documentation on the Location. |
| Processing / Incoming | Files known to belong to the Location but not yet organised. |
| Processing / Archive | Files processed, or no longer required. |
| Sub-Locations | Apps within the app; also houses Nodes. Each Sub-Location repeats this layout. |

Answers to section 6: a Shard is documented once in Infinity and referenced from each Power Up that uses it (no per-Location Shard folder); the Underverse is one folder named `Underverse` in each Prime's folder; the numbered documentation set is created only together with its content (documents and code bases), never as empty folders.

Drive changes this stretch (new folders only, nothing moved, renamed or deleted): Incoming and Archive in all 35 new Processing folders (70 folders, verified one of each per Processing folder); `Underverse` in the 8 Prime folders.

Consequence for next work: filing is the work. The connector can only create new files up to about 7 MB, so each filed item is an uploaded copy; large code bases go as archives. Order of filing: documents already extracted per Location, then code bases per the assignment table, into the numbered Documentation folders and Application folders as they are filled.


## 9. First filing run (2026-12-13)

`tools/location_tree.py` built the per-Location trees locally from the staged code, extracted packs and generated profiles, then packed upload-sized parts. 45 part archives (about 42.6 MB, all verified by size after upload) were uploaded as new files into each matching Location's `Processing/Incoming` (owner: "proceed", under DEC-011). Incoming is the right home by DEC-017: files known to belong to the Location but not yet organised. Nothing was moved, renamed or deleted, and no secret-pattern hit was in any uploaded part (the only two hits were in the unassigned group, which was not uploaded to a Location).

Held back, with the reason:
- 8 parts belong to Master-list Locations that DO have Drive folders, nested inside other Locations: Fabulousa, Sasha's Photo Studio, TateKing Studios, TranceFlow and DigitalGrid inside TheStudio; The Basement inside The Library; Warp Tunnel and Warp Radio inside The Lighthouse. Correction 2026-12-14: earlier text said they had no folder; that was wrong (a results page was not followed and nesting was not considered). Duplicate folders created on 2026-12-14 and the archives uploaded into them are awaiting the owner's decision (remove duplicates, re-upload into the real Incoming folders).
- 2 parts of unassigned material (no Location mapped yet), already held in the private review folder.
- ArcStream has a Drive folder but no code or packs of its own yet.

Next: unpack each Incoming archive into the numbered Documentation folders and Application, as a human or Prime approves (the connector cannot unpack or move), or push the unpacked trees with rclone from the owner's computer. The rclone route needs the same human or Prime approval before anything is uploaded. The folder names `01_Location_Profile` and `02_Research_Packs` that `tools/location_tree.py` writes are staging names only: they are not the numbered documentation set (where 01 is Documentation and 02 is Code Compliance and Governance). Before any upload, each generated folder is classified into the numbered set (or the tree is regenerated with numbered paths), because the Drive connector cannot move or rename folders afterwards.
