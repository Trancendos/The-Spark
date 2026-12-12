# Location overlap check (ARCH-OVERLAP-001, 2026-12-11, DRAFT for owner review)

Produced by `python tools/location_docs.py overlap` over the Master Framework copy and the repo evidence. It flags pairs that
share a Lead AI, a code path, or have similar function wording (word overlap >= 0.30). It is a heuristic: a flag is a question
for the owner, not a finding of fault, and no flag does not prove two Locations are separate.

## Flagged pairs

```
ChronosSphere <-> ArcStream: same Lead AI: Chronos
The Studio <-> Imaginarium: same Lead AI: Voxx
The Lighthouse <-> The Warp Tunnel: same Lead AI: Rocking Ricki
The Citadel <-> Think Tank: same Lead AI: Trancendos
The Lighthouse <-> Warp Radio: same Lead AI: Rocking Ricki
The Warp Tunnel <-> Warp Radio: same Lead AI: Rocking Ricki
```

## Reading the flags

- **ChronosSphere / ArcStream** is the only pair with both a shared Lead AI (Chronos) and the highest wording overlap (0.29 at a
  0.10 threshold). Per DEC-002 they are separate Locations, so their LDS-03 boundary statements need to say who owns what. The repo
  evidence has no separate ArcStream code path (the Tranc3 catalogue merges them).
- **Shared Lead AI** (The Studio/Imaginarium - Voxx; The Lighthouse/Warp Tunnel/Warp Radio - Rocking Ricki; The Citadel/Think Tank -
  Trancendos): may be intended (one Lead AI over several Locations). The owner confirms; each Location still needs its own boundary text.
- **Code-level overlap** is a separate, known case: the `the-observatory` dump holds files for ~14 Locations (see
  `PLACEMENT-MAP-the-observatory.md`).
- **Not checked:** overlap in actual code, in APIs, or in the agent and bot names (name collisions are in `NAME-RECONCILIATION.md`).
