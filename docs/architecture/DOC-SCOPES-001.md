# Documentation scopes and gaps (DOC-SCOPES-001)

Status: proposal for owner review (DEC-015). Nothing in Drive was changed to produce this.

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
| Power Ups Wide | all Power Ups | **definition needed** |
| Dimensional Wide | all Dimensionals | **definition needed** |
| Underverse Wide | the Underverse | **definition needed** |
| Shard Wide | all Shards | **definition needed** |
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

## 5. Questions for the owner

1. **Layout:** should every Location follow Luminous's layout (Application, Documentation, Processing, Sub-Locations, with the numbered set inside Documentation), or should Luminous follow The Nexus, with the numbered set directly at the Location root?
2. **Definitions:** what are Power Ups, Dimensionals, the Underverse and Shards in this platform (where they live and what they contain)?
