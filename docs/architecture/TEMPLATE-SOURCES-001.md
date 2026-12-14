# TEMPLATE-SOURCES-001 - sources of templates, design structures and standards (steps 5 and 6 of DEC-023)

Version 0.1.0, 2026-12-14. Research from a web search, not from reading licence files. **Every licence below is what a search result said; none is verified until the repository's LICENSE file is read and the entry passes the dependency tracker.** Nothing here is adopted. The go or no-go is the owner's.

## 1. Candidates found

| Area | Candidate | What the search said | Licence status | Source |
|---|---|---|---|---|
| Service template | cookiecutter-fastapi-starter | Configurable generator (Ruff, mypy, pre-commit, Docker, versioned API routes) | MIT stated; maintenance unverified | https://pypi.org/project/cookiecutter-fastapi-starter/ |
| Service template | Tobi-De cookiecutter-fastapi | Cookiecutter for FastAPI | MIT stated | https://github.com/tobi-de/cookiecutter-fastapi |
| Service template | leits/fastapi-nano | Minimal factory-pattern layout for small API micro-services | MIT stated | https://github.com/leits/fastapi-nano |
| Service template | humblebeeai/rest-fastapi-template | Microservice-style, includes CI/CD files we must not use | MIT stated; 0 stars when indexed | https://awesome.ecosyste.ms/projects/github.com%2Fhumblebeeai%2Frest-fastapi-template |
| Accessible UI | Ariakit | Unstyled composable primitives, ARIA behaviour | MIT stated | https://www.sourceforge.net/software/product/Ariakit |
| Accessible UI | Reakit | WAI-ARIA components | MIT stated; maintenance status not found | https://blog.logrocket.com/accessible-components-with-reakit |
| Accessible UI | Radix Primitives | Unstyled, keyboard navigation, WAI-ARIA patterns | Not stated in results | https://www.github.com/radix-ui/primitives/blob/main/philosophy.md |
| Accessible UI | React Aria | Unstyled accessible components and hooks | Not stated in results | https://sourceforge.net/software/product/React-Aria/ |
| Design system | Lily design system | Targets WCAG 2.2 AAA | Multi-licensed (BSD, MIT, Apache-2.0, GPL-2.0 or GPL-3.0); choose the permissive one | https://lilydesignsystem.github.io/about/ |
| Design system | Waria | Framework-agnostic Web Components, WCAG 2.1 AA | BSD-3-Clause stated | https://github.com/dufeutech/waria |
| Architecture docs | arc42 | Documentation template (structure, headings, guidance) | CC BY-SA 4.0. Internal use needs no publication; sharing adaptations outside the organisation requires the same licence. Covers the template, not what we write in it. | https://arc42.org/license/ |
| Architecture docs | C4 model | Notation, tool-agnostic | Licence not stated in results; check c4model.com | https://bitsmuggler.github.io/arc42-c4-software-architecture-documentation-example |
| Decisions | ADR / MADR | Decision record formats | Licence not stated in results; check the repositories | https://rvr06.github.io/c4-bootcamp/docs/adr |

Excluded on sight: the 10up component library (archived, no longer maintained as of September 2025), and any template whose value is its CI/CD or workflow files (we do not use GitHub Actions, workflows or pipelines).

## 2. Benefit assessment (proposed, for the go or no-go)

| Option | Likely benefit | Cost and risk | My lean |
|---|---|---|---|
| Use one FastAPI template for the four low Locations' services | Common layout, health and status routes, pinned deps; the four existing workers already follow a similar shape, so the gain is mostly in tests and structure, not code. | Template conventions may clash with the existing `Dimensionals` auth; CI/CD parts must be stripped; maintenance unknown. | **No-go for now.** The workers already share a shape; write our own tiny internal template from the best of the four instead (no licence risk). |
| Adopt an accessible-primitives library for the UX/UI work | Real ARIA and keyboard behaviour for free; fits the low-code styling goal because primitives are unstyled. | Frontend scope is large; licence not yet verified for two of the four; adds a dependency to track. | **Go to verify.** Read LICENSE for Ariakit and Radix, record backups, then decide. |
| Use arc42 for the architecture documents | Fixes a known structure for Location docs; free; matches the existing numbered Documentation folders. | CC BY-SA means adaptations shared outside the organisation must carry the same licence; our docs are internal today, but customer project packs (DEC-019) leave the organisation. | **Conditional go.** Use as a checklist only, or write our own headings, until the owner decides on the customer-pack licence. |
| Use C4 and ADR for diagrams and decisions | Light notations; we already keep a decisions table. | Licences unconfirmed. | **Go to verify** the licences; low risk either way. |

## 3. What happens next

1. Read each LICENSE file (this needs the repositories attached to the session), record the result and one backup per item in `config/dependency-tracker.json`.
2. Owner gives go or no-go per row of section 2.
3. Approved items feed the stories already drafted in `BACKLOG-LOW4-001.md`.

## 4. Licence files read on 2026-12-14 (verified from the files, not from search results)

| Item | File read | Result |
|---|---|---|
| Radix Primitives | `radix-ui/primitives` LICENSE | MIT. Holder named in the file: "Copyright (c) 2022 WorkOS". |
| MADR (ADR format) | `adr/madr` LICENSE | `MIT OR CC0-1.0` (dual; file holds only the expression). |
| React Aria / React Spectrum | `adobe/react-spectrum` LICENSE | Apache-2.0, "Copyright 2019 Adobe". |
| C4 model site content | c4model.com homepage statement | CC BY 4.0 ("licensed under a Creative Commons Attribution 4.0 International License"). Attribution is required when reused. |
| Ariakit | `ariakit/ariakit` LICENSE at `main` | **Not verified**: the URL returned 404. The earlier MIT claim stays unverified until the real file is found. |

Still to do: a backup alternative per item in `config/dependency-tracker.json`, and a read of the Ariakit licence at its real path. arc42 stays CC BY-SA 4.0 (from arc42.org).
