#!/usr/bin/env python3
"""Ingest obsidian-vault/sources/ into entities/, concepts/, timelines/ + Mnemon.

Karpathy LLM Wiki pattern — runs locally via Ollama until NanoClaw agent is live.

Usage:
    python3 scripts/ingest_sources_to_wiki.py
    python3 scripts/ingest_sources_to_wiki.py --source sources/voice-memo-*.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VAULT = PROJECT_ROOT / "obsidian-vault"
STATE_PATH = PROJECT_ROOT / "logs" / "wiki-ingest-state.json"
EXCERPT = 8000

INGEST_PROMPT = """Extract a knowledge graph from this source document for a personal wiki.

Return ONLY valid JSON (no markdown fences) with this structure:
{{
  "entities": [
    {{"name": "...", "type": "person|org|project|place", "summary": "1-2 sentences"}}
  ],
  "concepts": [
    {{"name": "...", "summary": "1-2 sentences"}}
  ],
  "timeline_events": [
    {{"date": "YYYY-MM-DD or unknown", "title": "...", "detail": "one sentence"}}
  ],
  "facts_for_memory": ["discrete fact 1", "discrete fact 2"]
}}

Rules:
- Deduplicate by meaning; use canonical names (e.g. "Prudential" not "Pru")
- 3-8 entities, 3-6 concepts, 0-5 timeline events, 2-5 memory facts
- Base everything ONLY on the source text

Source title: {title}
Source path: {path}

---
{body}
"""


def slugify(name: str) -> str:
    s = name.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-") or "item"


def ollama_json(prompt: str, model: str, host: str) -> dict:
    payload = json.dumps(
        {"model": model, "prompt": prompt, "stream": False, "format": "json"}
    ).encode()
    req = urllib.request.Request(
        f"{host.rstrip('/')}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.loads(resp.read().decode())
    text = (data.get("response") or "").strip()
    return json.loads(text)


def default_model() -> str:
    if os.environ.get("OLLAMA_MODEL"):
        return os.environ["OLLAMA_MODEL"]
    if subprocess.run(["ollama", "show", "qwen2.5:7b"], capture_output=True).returncode == 0:
        return "qwen2.5:7b"
    return "llama3.2"


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"ingested": []}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2))


def write_entity(vault: Path, ent: dict, source_rel: str) -> str:
    name = ent["name"].strip()
    path = vault / "entities" / f"{slugify(name)}.md"
    body = f"""---
type: entity
entity_type: {ent.get('type', 'org')}
sources:
  - "[[{source_rel}]]"
updated: {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
---

# {name}

{ent.get('summary', '').strip()}

## Sources

- [[{source_rel}]]
"""
    if path.exists():
        existing = path.read_text()
        if source_rel not in existing:
            path.write_text(existing.rstrip() + f"\n- [[{source_rel}]]\n")
    else:
        path.write_text(body)
    return path.stem


def write_concept(vault: Path, concept: dict, source_rel: str) -> str:
    name = concept["name"].strip()
    path = vault / "concepts" / f"{slugify(name)}.md"
    body = f"""---
type: concept
sources:
  - "[[{source_rel}]]"
updated: {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
---

# {name}

{concept.get('summary', '').strip()}

## Sources

- [[{source_rel}]]
"""
    if path.exists():
        existing = path.read_text()
        if source_rel not in existing:
            path.write_text(existing.rstrip() + f"\n- [[{source_rel}]]\n")
    else:
        path.write_text(body)
    return path.stem


def write_timeline_event(vault: Path, event: dict, source_rel: str) -> None:
    date = event.get("date", "unknown")
    if date == "unknown":
        date = dt.date.today().isoformat()
    path = vault / "timelines" / f"{date}.md"
    entry = f"\n### {event.get('title', 'Event')}\n\n{event.get('detail', '')}\n\n- Source: [[{source_rel}]]\n"
    if path.exists():
        path.write_text(path.read_text().rstrip() + "\n" + entry)
    else:
        path.write_text(
            f"---\ntype: timeline\ndate: {date}\n---\n\n# {date}\n{entry}"
        )


def mnemon_remember(fact: str) -> None:
    subprocess.run(
        ["mnemon", "remember", fact, "--cat", "fact", "--tags", "wiki-ingest", "--source", "external"],
        capture_output=True,
        check=False,
    )


def update_index(vault: Path) -> None:
    entities = sorted(p.stem for p in (vault / "entities").glob("*.md"))
    concepts = sorted(p.stem for p in (vault / "concepts").glob("*.md"))
    timelines = sorted(p.stem for p in (vault / "timelines").glob("*.md"))
    sources = sorted(p.name for p in (vault / "sources").glob("*.md"))

    ent_lines = "\n".join(f"- [[entities/{e}]]" for e in entities) or "_None yet._"
    con_lines = "\n".join(f"- [[concepts/{c}]]" for c in concepts) or "_None yet._"
    tl_lines = "\n".join(f"- [[timelines/{t}]]" for t in timelines) or "_None yet._"
    src_lines = "\n".join(f"- `sources/{s}`" for s in sources) or "_None yet._"

    index = f"""# Wiki Index

> Auto-maintained during ingest. Read this first when answering queries.

_Last updated: {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}_

## Entities

{ent_lines}

## Concepts

{con_lines}

## Timelines

{tl_lines}

## Sources ingested

{src_lines}

See also [[log]], [[executive-coaching]].
"""
    (vault / "index.md").write_text(index)


def ingest_source(path: Path, vault: Path, model: str, host: str) -> None:
    rel = f"sources/{path.name}"
    text = path.read_text(encoding="utf-8")
    title_m = re.search(r"^title:\s*(.+)$", text, re.MULTILINE)
    title = json.loads(title_m.group(1)) if title_m else path.stem
    body_start = text.find("\n\n", text.find("-->"))
    body = text[body_start:].strip() if body_start > 0 else text
    if len(body) > EXCERPT:
        body = body[:EXCERPT] + "\n\n[... truncated for ingest ...]"

    print(f"ingesting {rel} ...")
    extracted = ollama_json(
        INGEST_PROMPT.format(title=title, path=rel, body=body),
        model,
        host,
    )

    for ent in extracted.get("entities", []):
        write_entity(vault, ent, rel)
    for concept in extracted.get("concepts", []):
        write_concept(vault, concept, rel)
    for event in extracted.get("timeline_events", []):
        write_timeline_event(vault, event, rel)
    for fact in extracted.get("facts_for_memory", [])[:5]:
        if fact.strip():
            mnemon_remember(fact.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", default=str(DEFAULT_VAULT))
    ap.add_argument("--model", default=default_model())
    ap.add_argument("--ollama-host", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))
    ap.add_argument("--reprocess", action="store_true")
    ap.add_argument("--source", action="append", help="Specific source file(s)")
    args = ap.parse_args()

    vault = Path(args.vault).expanduser()
    state = load_state()
    ingested = set(state.get("ingested", []))

    if args.source:
        paths = [Path(s) if Path(s).is_absolute() else vault / s for s in args.source]
    else:
        paths = sorted((vault / "sources").glob("*.md"))

    paths = [p for p in paths if p.is_file() and p.name != ".gitkeep"]
    if not args.reprocess:
        paths = [p for p in paths if p.name not in ingested]

    if not paths:
        print("no new sources to ingest")
        update_index(vault)
        return 0

    for path in paths:
        try:
            ingest_source(path, vault, args.model, args.ollama_host)
            ingested.add(path.name)
        except Exception as e:
            print(f"failed {path.name}: {e}", file=sys.stderr)

    state["ingested"] = sorted(ingested)
    state["last_run"] = dt.datetime.now(dt.timezone.utc).isoformat()
    save_state(state)
    update_index(vault)
    print(f"done — {len(paths)} source(s), index updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
