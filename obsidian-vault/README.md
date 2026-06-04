# Second Brain Wiki

Persistent knowledge base — Karpathy LLM Wiki pattern + Balakrishnan three-layer architecture.

## Layers

| Layer | Folder | Role |
|-------|--------|------|
| Raw sources | `sources/` | Archive only — never edit after ingest |
| Machine memory | Mnemon (via NanoClaw) | Discrete facts, auto-recall |
| Human wiki | `entities/`, `concepts/`, `timelines/` | Narrative synthesis, Obsidian browse |

## Navigation

- [[index]] — catalog of all wiki pages
- [[log]] — chronological ingest/query history

## Conventions

- One entity per file under `entities/`
- Concepts are abstract ideas; entities are people, orgs, places, projects
- Timelines are dated event sequences
- Cross-link with `[[wikilinks]]`
- Raw clips stay in `sources/`; the agent reads them but does not modify them
