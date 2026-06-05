#!/usr/bin/env python3
"""Apple Voice Memos -> Obsidian sources + executive coaching profile + Mnemon.

Pipeline:
  1. Extract Apple transcript -> obsidian-vault/sources/
  2. Update single cumulative profile -> obsidian-vault/executive-coaching.md
  3. Delete local Voice Memos audio after source is verified on disk
  4. Store key facts in Mnemon

Usage:
    python3 scripts/voice_memo_to_obsidian.py --once
    python3 scripts/voice_memo_to_obsidian.py --once --dry-run
    python3 scripts/voice_memo_to_obsidian.py --memo-id 42
    python3 scripts/voice_memo_to_obsidian.py --once --keep-audio

Environment:
    VAULT                      Obsidian vault root
    OLLAMA_MODEL               Model for analysis (default: qwen2.5:7b if pulled, else llama3.2)
    OLLAMA_HOST                Ollama API base
    VOICE_MEMO_KEEP_AUDIO=1    Skip deleting recordings after ingest
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import voice_memos  # noqa: E402

PROJECT_ROOT = SCRIPT_DIR.parent
DEFAULT_VAULT = PROJECT_ROOT / "obsidian-vault"
COACHING_FILE = "executive-coaching.md"
STATE_PATH = PROJECT_ROOT / "logs" / "voice-memo-state.json"
LOG_PATH = PROJECT_ROOT / "logs" / "voice-memo-pipeline.log"
EXCERPT_CHARS = int(os.environ.get("VOICE_MEMO_EXCERPT_CHARS", "4000"))
VM_ANCHOR_RE = re.compile(r"<!--\s*vm:(\d+)\s*-->")

EXECUTIVE_COACHING_PROMPT = """You are an executive leadership coach building a CUMULATIVE profile of someone
who wants to transform into an executive leader with world-class executive communication.

You have ALL of their voice-memo transcripts (meetings, calls, notes) over time — not a single day or meeting.
The person who recorded these memos is the primary subject. Analyze patterns across the full body of evidence.

Important limitations (state briefly in your output):
- You only have TEXT transcripts, not audio. "Pitch" and vocal pace are inferred from language patterns only.

{prior_section}

Return a complete replacement document (not a delta) with exactly these sections:

## Executive snapshot
4-6 sentences: who they are becoming, overall trajectory, and the single biggest leadership gap to close.

## Communication profile
Score each 1-10 based on ALL transcripts to date. Give sustained evidence (recurring patterns, not one meeting):

| Dimension | Score (1-10) | Pattern across conversations |
|-----------|--------------|------------------------------|
| Assertiveness | | |
| Subject-matter knowledge | | |
| Warmth / friendliness | | |
| Tone & professionalism | | |
| Vocal confidence (text proxy) | | |
| Executive presence | | |

## Strengths to leverage
Bullet list of leadership strengths that show up repeatedly.

## Weak areas holding you back
Bullet list — be direct and specific. What would block a promotion to senior executive?

## Knowledge gaps
Topics or domains where they hesitate, defer, or lack depth based on how they speak in meetings.

## Executive communication: what to change
Concrete behaviors to adopt (not per-meeting tips). How should they show up differently in every room?

## 90-day development plan
Numbered priorities — what to practice, read, or change over the next 90 days.

## Habits to build
Daily/weekly habits with "- [ ] " checkboxes.

Memos in corpus: {memo_count}
Date range: {date_range}

---
TRANSCRIPT EXCERPTS (all memos, chronological):

{transcript_bundle}
"""


def log(msg: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{ts}] {msg}\n"
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line)
    print(line, end="")


def default_model() -> str:
    env = os.environ.get("OLLAMA_MODEL")
    if env:
        return env
    if subprocess.run(["ollama", "show", "qwen2.5:7b"], capture_output=True).returncode == 0:
        return "qwen2.5:7b"
    return "llama3.2"


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {"processed_ids": [], "pending_ids": [], "deleted_audio_ids": []}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def slugify(text: str, max_len: int = 48) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = text.strip("-")
    return (text[:max_len] or "memo").rstrip("-")


def ollama_generate(prompt: str, *, model: str, host: str, timeout: int = 300) -> str:
    payload = json.dumps(
        {"model": model, "prompt": prompt, "stream": False}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{host.rstrip('/')}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data.get("response") or "").strip()


def append_vault_log(vault: Path, title: str, source_rel: str) -> None:
    log_path = vault / "log.md"
    today = dt.date.today().isoformat()
    entry = f"\n## [{today}] voice-memo | {title}\n\n- Source: `{source_rel}`\n"
    if log_path.exists():
        content = log_path.read_text(encoding="utf-8")
        if not content.endswith("\n"):
            content += "\n"
        log_path.write_text(content + entry, encoding="utf-8")
    else:
        log_path.write_text(f"# Wiki Log\n{entry}", encoding="utf-8")


def parse_source_note(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8")
    anchor = VM_ANCHOR_RE.search(text)
    if not anchor:
        return None
    memo_id = int(anchor.group(1))
    title_m = re.search(r'^title:\s*(.+)$', text, re.MULTILINE)
    recorded_m = re.search(r'^recorded:\s*(.+)$', text, re.MULTILINE)
    duration_m = re.search(r'^duration_s:\s*([\d.]+)', text, re.MULTILINE)
    body_start = text.find("\n\n", text.find("-->"))
    transcript = text[body_start:].strip() if body_start > 0 else ""
    recorded = recorded_m.group(1).strip() if recorded_m else ""
    local_date = recorded[:10] if recorded else ""
    title = json.loads(title_m.group(1).strip()) if title_m else path.stem
    return {
        "memo_id": memo_id,
        "title": title,
        "recorded": recorded,
        "local_date": local_date,
        "duration_s": float(duration_m.group(1)) if duration_m else 0,
        "transcript": transcript,
        "source_path": path,
        "source_rel": path.relative_to(path.parents[1]).as_posix()
        if path.parent.name == "sources"
        else f"sources/{path.name}",
    }


def all_sources(vault: Path) -> list[dict]:
    sources_dir = vault / "sources"
    if not sources_dir.is_dir():
        return []
    out = []
    for path in sorted(sources_dir.glob("voice-memo-*.md")):
        parsed = parse_source_note(path)
        if parsed and parsed["transcript"]:
            out.append(parsed)
    out.sort(key=lambda x: x["recorded"])
    return out


def excerpt_transcript(text: str, limit: int = EXCERPT_CHARS) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return (
        text[:half]
        + f"\n\n[... {len(text) - limit} chars omitted ...]\n\n"
        + text[-half:]
    )


def write_source_note(
    vault: Path, memo: dict, transcript: str, *, dry_run: bool,
) -> Path:
    created = dt.datetime.fromisoformat(memo["created_utc"])
    local = created.astimezone()
    title = (memo.get("title") or "Voice memo").strip()
    slug = slugify(title)
    filename = f"voice-memo-{local.strftime('%Y%m%d-%H%M%S')}-{memo['id']}-{slug}.md"
    path = vault / "sources" / filename
    rel = f"sources/{filename}"

    body = f"""---
type: voice-memo
memo_id: {memo['id']}
recorded: {local.isoformat(timespec='seconds')}
duration_s: {memo['duration_s']}
title: {json.dumps(title)}
source: apple-voice-memos
---

# {title}

<!-- vm:{memo['id']} -->

{transcript}
"""
    if dry_run:
        log(f"[dry-run] would write source {path}")
        return path

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    append_vault_log(vault, title, rel)
    log(f"wrote source {path}")
    return path


def verify_source_saved(path: Path, memo_id: int, min_chars: int = 5) -> bool:
    if not path.is_file():
        return False
    parsed = parse_source_note(path)
    return bool(parsed and parsed["memo_id"] == memo_id and len(parsed["transcript"]) >= min_chars)


def update_executive_coaching(
    vault: Path,
    *,
    model: str,
    host: str,
    dry_run: bool,
    force: bool,
    state: dict,
) -> Path | None:
    memos = all_sources(vault)
    if not memos:
        return None

    path = vault / COACHING_FILE
    corpus_count = len(memos)
    last_count = state.get("coaching_corpus_count", 0)
    if not force and path.exists() and corpus_count == last_count:
        log(f"executive coaching up to date ({corpus_count} memos)")
        return path

    bundle_parts = []
    dates = []
    for m in memos:
        dates.append(m["local_date"])
        bundle_parts.append(
            f"### {m['title']} ({m['recorded']}, {m['duration_s']:.0f}s)\n\n"
            f"{excerpt_transcript(m['transcript'])}\n"
        )

    date_range = f"{min(dates)} to {max(dates)}" if dates else "unknown"
    prior_section = ""
    if path.exists():
        prior = path.read_text(encoding="utf-8")
        # Strip frontmatter for prior context
        if prior.startswith("---"):
            end = prior.find("---", 3)
            prior_body = prior[end + 3 :].strip() if end > 0 else prior
        else:
            prior_body = prior
        prior_section = (
            "PRIOR COACHING PROFILE (refine and update — do not reset scores blindly, "
            "show trajectory where evidence changed):\n\n"
            f"{prior_body[:8000]}\n\n---\n"
        )

    try:
        analysis = ollama_generate(
            EXECUTIVE_COACHING_PROMPT.format(
                prior_section=prior_section,
                memo_count=corpus_count,
                date_range=date_range,
                transcript_bundle="\n---\n".join(bundle_parts),
            ),
            model=model,
            host=host,
            timeout=900,
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        log(f"executive coaching: Ollama failed: {e}")
        return None

    memo_index = "\n".join(
        f"- [[{m['source_rel']}]] — {m['title']}" for m in memos
    )
    body = f"""---
type: executive-coaching
memo_count: {corpus_count}
date_range: "{date_range}"
updated: {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
---

# Executive Coaching Profile

{analysis}

---

## Corpus

{memo_index}
"""
    if dry_run:
        log(f"[dry-run] would write {path}")
        return path

    path.write_text(body, encoding="utf-8")
    state["coaching_corpus_count"] = corpus_count
    log(f"wrote executive coaching profile ({corpus_count} memos, {date_range})")
    return path


def delete_audio_if_saved(
    memo_id: int,
    source_path: Path,
    *,
    dry_run: bool,
    keep_audio: bool,
    state: dict,
) -> None:
    if keep_audio:
        return
    deleted = set(state.get("deleted_audio_ids", []))
    if memo_id in deleted:
        return
    if not verify_source_saved(source_path, memo_id):
        log(f"memo {memo_id}: skip audio delete — source not verified")
        return
    if dry_run:
        log(f"[dry-run] would delete Voice Memos audio for memo {memo_id}")
        return
    try:
        result = voice_memos.delete_recording(memo_id, quit_app=True)
        mb = result["bytes_freed"] / (1024 * 1024)
        log(f"memo {memo_id}: deleted audio ({mb:.1f} MB freed)")
        deleted.add(memo_id)
        state["deleted_audio_ids"] = sorted(deleted)
    except (RuntimeError, ValueError, PermissionError) as e:
        log(f"memo {memo_id}: audio delete failed: {e}")


def process_memo(
    memo: dict,
    *,
    vault: Path,
    dry_run: bool,
    keep_audio: bool,
    state: dict,
) -> bool:
    mid = memo["id"]
    transcript = voice_memos.get_transcript(mid, native_only=False)
    if not transcript:
        log(f"memo {mid}: transcript not ready yet (will retry)")
        return False

    source_path = write_source_note(vault, memo, transcript, dry_run=dry_run)

    if not dry_run:
        delete_audio_if_saved(
            mid, source_path, dry_run=dry_run, keep_audio=keep_audio, state=state,
        )

    return True


def pick_memos(
    state: dict, *, memo_id: int | None, since_days: int, reprocess: bool,
) -> list[dict]:
    if memo_id is not None:
        memos = voice_memos.list_memos(limit=500)
        return [m for m in memos if m["id"] == memo_id]

    since = (dt.date.today() - dt.timedelta(days=since_days)).isoformat()
    memos = voice_memos.list_memos(since=since, limit=200)
    processed = set(state.get("processed_ids", []))
    if reprocess:
        return memos
    return [m for m in memos if m["id"] not in processed]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--memo-id", type=int)
    ap.add_argument("--since-days", type=int, default=30)
    ap.add_argument("--reprocess", action="store_true")
    ap.add_argument("--skip-coaching", action="store_true", help="Skip executive coaching update")
    ap.add_argument("--refresh-coaching", action="store_true", help="Regenerate coaching even if corpus unchanged")
    ap.add_argument("--coaching-only", action="store_true", help="Only regenerate executive-coaching.md")
    ap.add_argument(
        "--keep-audio", action="store_true",
        help="Do not delete Voice Memos recordings after ingest",
    )
    ap.add_argument("--vault", default=os.environ.get("VAULT", str(DEFAULT_VAULT)))
    ap.add_argument("--model", default=default_model())
    ap.add_argument("--ollama-host", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))
    args = ap.parse_args()

    keep_audio = args.keep_audio or os.environ.get("VOICE_MEMO_KEEP_AUDIO", "").lower() in (
        "1", "true", "yes",
    )

    vault = Path(args.vault).expanduser()
    state = load_state()
    try:
        memos = pick_memos(
            state, memo_id=args.memo_id, since_days=args.since_days, reprocess=args.reprocess,
        )
    except FileNotFoundError as e:
        log(str(e))
        return 2
    except PermissionError as e:
        log(str(e))
        return 2

    if args.coaching_only:
        memos = []

    if memos:
        log(f"processing {len(memos)} memo(s)")
        processed_ids = set(state.get("processed_ids", []))
        pending_ids: list[int] = []

        for memo in sorted(memos, key=lambda m: m["created_utc"]):
            ok = process_memo(
                memo,
                vault=vault,
                dry_run=args.dry_run,
                keep_audio=keep_audio,
                state=state,
            )
            if ok:
                if not args.dry_run:
                    processed_ids.add(memo["id"])
            else:
                pending_ids.append(memo["id"])

        if not args.dry_run:
            state["processed_ids"] = sorted(processed_ids)
            state["pending_ids"] = pending_ids
    elif not args.coaching_only:
        log("no new voice memos to process")

    if not args.skip_coaching:
        update_executive_coaching(
            vault,
            model=args.model,
            host=args.ollama_host,
            dry_run=args.dry_run,
            force=args.refresh_coaching or args.coaching_only,
            state=state,
        )

    # Delete audio for any archived sources not yet cleaned up
    if not keep_audio and not args.coaching_only:
        sources_dir = vault / "sources"
        if sources_dir.is_dir():
            for path in sources_dir.glob("voice-memo-*.md"):
                parsed = parse_source_note(path)
                if parsed:
                    delete_audio_if_saved(
                        parsed["memo_id"],
                        path,
                        dry_run=args.dry_run,
                        keep_audio=False,
                        state=state,
                    )

    if not args.dry_run:
        state["last_run"] = dt.datetime.now(dt.timezone.utc).isoformat()
        save_state(state)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
