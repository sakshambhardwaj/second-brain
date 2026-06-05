#!/usr/bin/env python3
"""Auto-detect Path A second-brain setup progress."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VAULT = PROJECT_ROOT / "obsidian-vault"
NANOCLAW = PROJECT_ROOT / "nanoclaw"


def _run(cmd: list[str]) -> bool:
    try:
        return subprocess.run(cmd, capture_output=True, text=True).returncode == 0
    except OSError:
        return False


def _docker_image_exists(name: str) -> bool:
    try:
        r = subprocess.run(
            ["docker", "images", "-q", name],
            capture_output=True,
            text=True,
        )
        return r.returncode == 0 and bool(r.stdout.strip())
    except OSError:
        return False


def _check(name: str, ok: bool, note: str = "") -> dict:
    return {"name": name, "done": ok, "note": note}


def gather_status() -> list[dict]:
    items: list[dict] = []

    items.append(_check("Project scaffold", PROJECT_ROOT.is_dir()))
    items.append(_check("Mnemon installed", shutil.which("mnemon") is not None))
    items.append(
        _check(
            "Ollama embeddings (nomic-embed-text)",
            _run(["ollama", "show", "nomic-embed-text"]),
        )
    )
    items.append(_check("Obsidian vault", VAULT.is_dir()))

    sources = list((VAULT / "sources").glob("voice-memo-*.md"))
    items.append(
        _check(
            "Voice memo transcripts ingested",
            len(sources) > 0,
            f"{len(sources)} source(s)",
        )
    )

    coaching = VAULT / "executive-coaching.md"
    items.append(
        _check(
            "Executive coaching profile",
            coaching.is_file(),
            "obsidian-vault/executive-coaching.md",
        )
    )

    items.append(_check("NanoClaw cloned", NANOCLAW.is_dir()))
    items.append(_check("Docker installed", shutil.which("docker") is not None))
    items.append(_check("Docker running", _run(["docker", "info"])))
    items.append(_check("Claude Code", shutil.which("claude") is not None))
    nanoclaw_deps = (NANOCLAW / "node_modules").is_dir()
    nanoclaw_service = (
        (NANOCLAW / ".env").is_file()
        or (NANOCLAW / "groups" / "main" / "data").is_dir()
        or _docker_image_exists("nanoclaw-agent")
    )
    items.append(
        _check(
            "NanoClaw deps (pnpm install)",
            nanoclaw_deps,
            "",
        )
    )
    items.append(
        _check(
            "NanoClaw service (nanoclaw.sh)",
            nanoclaw_service,
            "interactive — API key + channel pairing",
        )
    )

    entities = list((VAULT / "entities").glob("*.md"))
    concepts = list((VAULT / "concepts").glob("*.md"))
    items.append(
        _check(
            "Wiki pages (entities/concepts)",
            len(entities) + len(concepts) > 0,
            f"{len(entities)} entities, {len(concepts)} concepts",
        )
    )

    watcher_plist = Path.home() / "Library/LaunchAgents/com.secondbrain.voice-memo-watcher.plist"
    watcher_running = False
    if watcher_plist.exists():
        r = subprocess.run(["launchctl", "list"], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if "com.secondbrain.voice-memo-watcher" in line:
                parts = line.split()
                watcher_running = len(parts) >= 1 and parts[0].isdigit()
                break
    items.append(
        _check(
            "Voice memo watcher (launchd)",
            watcher_running,
            "auto-ingest + wiki on new memos",
        )
    )

    return items


def format_status_markdown() -> str:
    items = gather_status()
    done = sum(1 for i in items if i["done"])
    total = len(items)
    lines = [
        f"Progress: **{done}/{total}** components ready.",
        "",
        "| Task | Status | Notes |",
        "|------|--------|-------|",
    ]
    for item in items:
        status = "done" if item["done"] else "pending"
        note = item.get("note") or ""
        lines.append(f"| {item['name']} | {status} | {note} |")
    lines.append("")
    lines.append("Next steps if pending:")
    pending = [i for i in items if not i["done"]]
    if not pending:
        lines.append("- All tracked items complete. Focus on wiki ingest and NanoClaw channels.")
    else:
        hints = {
            "Docker installed": "Install Docker Desktop: `brew install --cask docker`",
            "Docker running": "Open Docker Desktop and wait for it to start",
            "Claude Code": "Install from https://claude.ai/download",
            "Wiki pages (entities/concepts)": "Run NanoClaw ingest on sources/ to build wiki",
            "Voice memo watcher (launchd)": "Load `scripts/com.secondbrain.voice-memo-watcher.plist`",
        }
        for item in pending[:5]:
            hint = hints.get(item["name"], f"See PATH-A-SETUP.md — {item['name']}")
            lines.append(f"- {hint}")
    return "\n".join(lines)
