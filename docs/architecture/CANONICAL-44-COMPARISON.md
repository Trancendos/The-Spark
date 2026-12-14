# Which "44 Locations"? Side-by-side comparison (DOC-CANON44-001)

Status: for owner decision. Nothing here deletes or renames anything.

## The two lists

| | Master Framework list | Topology Map list |
|---|---|---|
| Source | repo catalogue (43 rows) plus ArcStream split out (DEC-007) = 44; Drive Master Blueprint v1.1.0 | owner's Topology Map HTML |
| Grouping | seven pillars | eight pillars (Aether, Archive, Sovereign, Forge, Vigil, Vitalis, Exchange, Wonder) |
| Overlap | about 19 names match | 25 names appear only on the map (for example The Anvil, The Loom, The Kiln, The Registry, The Mint, The Map Room, The Infirmary, Infinity Relay) |

## Evidence from the code (counted, not assumed)

- The 25 map-only names have no code paths in any attached or cloned repository: anvil 0, loom 0, kiln 0, mint 0, map-room 0, infirmary 0, relay 1. "Registry" has many hits but they are generic uses of the word.
- The Master list has code evidence for 42 of its 43 Locations in the main platform repository (The Workshop is configuration only). Three have their own tests.
- A Drive research pack (Governance Design Research Starter) contains ADR-001 (status PROPOSED) and `locations_data.json` (43 entries). It states the canonical identity source is the platform entity file in code, checked against the entity document, and that runtime status comes from deployment checks. It also lists an approval gate for four Drive-only names, five repo-only names and the combined/separate ArcStream and ChronosSphere boundary. This agrees with using the code-backed list.

## Recommendation

1. Use the Master list (43 plus ArcStream) as the working set, because it is the one with code behind it.
2. Keep every Topology Map name as a vision backlog entry. Nothing is discarded; a map-only name is promoted to a Location when code or an owner decision backs it.
3. Treat the map's note that ArcStream was split from ChronosSphere in "Freeze v1" as consistent with DEC-007.

## Question for the owner

Is the Master list (with ArcStream separate) the working set, with the map-only names kept as a vision backlog?
