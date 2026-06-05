#!/usr/bin/env python3
"""Apple Voice Memos helper — list, transcribe, rename.

Reads Apple's on-device transcripts from the tsrp atom inside .m4a/.qta files.
Adapted from pedramamini's CC0 gist (voice-memos-to-journal).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

RECORDINGS_DIR = Path(
    os.path.expanduser(
        "~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings"
    )
)
DB_PATH = RECORDINGS_DIR / "CloudRecordings.db"
BACKUP_DIR = RECORDINGS_DIR / ".claude-backups"
CORE_DATA_EPOCH_OFFSET = 978307200
AUDIO_EXTS = (".m4a", ".qta")
_TRANSCRIPT_SENTINEL = b'{"attributedString":'


def zdate_to_iso(z: float | None) -> str:
    if z is None:
        return ""
    return dt.datetime.fromtimestamp(
        z + CORE_DATA_EPOCH_OFFSET, tz=dt.timezone.utc
    ).isoformat(timespec="seconds")


def iso_to_zdate(s: str) -> float:
    parsed = dt.datetime.fromisoformat(s)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.timestamp() - CORE_DATA_EPOCH_OFFSET


def resolve_audio_path(zpath: str | None) -> Path | None:
    if not zpath:
        return None
    direct = RECORDINGS_DIR / zpath
    if direct.exists():
        return direct
    stem = Path(zpath).stem
    for ext in AUDIO_EXTS:
        candidate = RECORDINGS_DIR / f"{stem}{ext}"
        if candidate.exists():
            return candidate
    return None


def read_native_transcript(audio_path: Path) -> dict | None:
    try:
        data = audio_path.read_bytes()
    except OSError:
        return None
    i = 0
    while True:
        i = data.find(_TRANSCRIPT_SENTINEL, i)
        if i < 0:
            return None
        depth = 0
        in_str = False
        escape = False
        for j in range(i, len(data)):
            b = data[j]
            if in_str:
                if escape:
                    escape = False
                elif b == 0x5C:
                    escape = True
                elif b == 0x22:
                    in_str = False
                continue
            if b == 0x22:
                in_str = True
            elif b == 0x7B:
                depth += 1
            elif b == 0x7D:
                depth -= 1
                if depth == 0:
                    candidate = data[i : j + 1]
                    try:
                        return json.loads(candidate)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        break
        i += len(_TRANSCRIPT_SENTINEL)


def native_transcript_as_text(parsed: dict) -> str:
    attributed = parsed.get("attributedString")
    if isinstance(attributed, list):
        return "".join(item for item in attributed if isinstance(item, str))
    if isinstance(attributed, dict):
        runs = attributed.get("runs", [])
        return "".join(runs[::2])
    return ""


def voice_memos_running() -> bool:
    r = subprocess.run(["pgrep", "-x", "VoiceMemos"], capture_output=True, text=True)
    return r.returncode == 0


def quit_voice_memos(timeout_s: float = 5.0) -> None:
    if not voice_memos_running():
        return
    subprocess.run(
        ["osascript", "-e", 'tell application "Voice Memos" to quit'],
        check=False,
    )
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if not voice_memos_running():
            return
        time.sleep(0.25)
    raise RuntimeError(
        "Voice Memos is still running after quit request; refusing to write."
    )


def ensure_app_closed() -> None:
    if voice_memos_running():
        raise RuntimeError(
            "Voice Memos is running. Quit it first or use --quit-app."
        )


def snapshot(extra_files: list[Path] | None = None) -> Path:
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
    dest = BACKUP_DIR / stamp
    dest.mkdir(parents=True, exist_ok=True)
    for name in (
        "CloudRecordings.db",
        "CloudRecordings.db-wal",
        "CloudRecordings.db-shm",
    ):
        src = RECORDINGS_DIR / name
        if src.exists():
            shutil.copy2(src, dest / name)
    for p in extra_files or []:
        if p and p.exists():
            shutil.copy2(p, dest / p.name)
    return dest


def connect(readonly: bool = True) -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"CloudRecordings.db not found at {DB_PATH}")
    try:
        if readonly:
            uri = f"file:{DB_PATH}?mode=ro"
            conn = sqlite3.connect(uri, uri=True)
        else:
            conn = sqlite3.connect(str(DB_PATH))
            conn.execute("PRAGMA foreign_keys=ON;")
    except sqlite3.OperationalError as e:
        raise PermissionError(
            f"Cannot open Voice Memos database ({DB_PATH}). "
            "Grant Full Disk Access to Terminal or your launchd job in "
            "System Settings → Privacy & Security → Full Disk Access."
        ) from e
    conn.row_factory = sqlite3.Row
    return conn


def list_memos(
    *,
    since: str | None = None,
    limit: int = 50,
    folder: str | None = None,
) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if since:
        clauses.append("r.ZDATE >= ?")
        params.append(iso_to_zdate(since))
    if folder:
        clauses.append("f.ZENCRYPTEDNAME = ?")
        params.append(folder)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT r.Z_PK AS id,
               r.ZDATE AS zdate,
               r.ZDURATION AS duration,
               COALESCE(r.ZENCRYPTEDTITLE, r.ZCUSTOMLABEL) AS title,
               r.ZPATH AS path,
               f.ZENCRYPTEDNAME AS folder
        FROM ZCLOUDRECORDING r
        LEFT JOIN ZFOLDER f ON r.ZFOLDER = f.Z_PK
        {where}
        ORDER BY r.ZDATE DESC
        LIMIT ?
    """
    params.append(limit)
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    for r in rows:
        r["created_utc"] = zdate_to_iso(r.pop("zdate"))
        r["duration_s"] = round(r.pop("duration") or 0.0, 2)
        resolved = resolve_audio_path(r["path"])
        r["resolved_path"] = str(resolved) if resolved else None
    return rows


def get_transcript(memo_id: int, *, native_only: bool = True) -> str | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT ZPATH FROM ZCLOUDRECORDING WHERE Z_PK=?", (memo_id,)
        ).fetchone()
    if not row:
        return None
    src = resolve_audio_path(row["ZPATH"])
    if not src:
        return None
    parsed = read_native_transcript(src)
    if parsed:
        return native_transcript_as_text(parsed).strip() or None
    if native_only:
        return None
    return _whisper_fallback(src)


def _whisper_fallback(src: Path) -> str | None:
    whisperkit = shutil.which("whisperkit-cli") or "/opt/homebrew/bin/whisperkit-cli"
    if Path(whisperkit).is_file():
        r = subprocess.run(
            [whisperkit, "transcribe", "--audio-path", str(src)],
            capture_output=True,
            text=True,
        )
        text = r.stdout.strip()
        if r.returncode == 0 and text and not text.startswith("Error "):
            return text
    whisper_py = shutil.which("whisper")
    if whisper_py:
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run(
                [
                    whisper_py,
                    str(src),
                    "--model",
                    "base.en",
                    "--output_format",
                    "txt",
                    "--output_dir",
                    td,
                ],
                capture_output=True,
                text=True,
            )
            if r.returncode == 0:
                txt = next(Path(td).glob("*.txt"), None)
                if txt:
                    return txt.read_text().strip()
    return None


def cmd_list(args: argparse.Namespace) -> int:
    rows = list_memos(since=args.since, limit=args.limit, folder=args.folder)
    if args.json:
        json.dump(rows, sys.stdout, indent=2, default=str)
        print()
    else:
        for r in rows:
            print(
                f"[{r['id']:>4}] {r['created_utc']}  "
                f"{r['duration_s']:>6.1f}s  "
                f"{(r['folder'] or '-'):<20}  "
                f"{r['title'] or '<default>'}"
            )
    return 0


def cmd_transcribe(args: argparse.Namespace) -> int:
    text = get_transcript(args.id, native_only=args.native_only)
    if not text:
        print(f"No transcript for id={args.id}", file=sys.stderr)
        return 1
    print(text)
    return 0


def delete_recording(memo_id: int, *, quit_app: bool = True) -> dict:
    """Remove local audio files after transcript is archived. Frees disk space.

    Apple's Core Data SQLite triggers block DELETE on ZCLOUDRECORDING, so we
  unlink the .m4a/.qta files and clear ZPATH instead of removing the DB row.
    """
    if quit_app:
        quit_voice_memos()
    else:
        ensure_app_closed()

    with connect() as conn:
        row = conn.execute(
            "SELECT ZPATH FROM ZCLOUDRECORDING WHERE Z_PK=?", (memo_id,)
        ).fetchone()
    if not row:
        raise ValueError(f"No recording with id={memo_id}")

    zpath = row["ZPATH"]
    if not zpath:
        return {"memo_id": memo_id, "bytes_freed": 0, "backup": "", "skipped": "already cleared"}

    audio = resolve_audio_path(zpath)
    stem = Path(zpath).stem
    waveform = RECORDINGS_DIR / f"{stem}-track0.waveform"
    composition = RECORDINGS_DIR / f"{stem}.composition"

    to_remove = [p for p in (audio, waveform) if p and p.exists()]
    snapshot_dir = snapshot(extra_files=to_remove)

    bytes_freed = 0
    for p in to_remove:
        bytes_freed += p.stat().st_size
        p.unlink()
    if composition.exists():
        bytes_freed += sum(f.stat().st_size for f in composition.rglob("*") if f.is_file())
        shutil.rmtree(composition)

    with connect(readonly=False) as conn:
        conn.execute(
            "UPDATE ZCLOUDRECORDING SET ZPATH = '', ZDURATION = 0, ZLOCALDURATION = 0 "
            "WHERE Z_PK = ?",
            (memo_id,),
        )
        conn.commit()

    return {
        "memo_id": memo_id,
        "bytes_freed": bytes_freed,
        "backup": str(snapshot_dir),
    }


def cmd_delete(args: argparse.Namespace) -> int:
    try:
        result = delete_recording(args.id, quit_app=args.quit_app)
    except (RuntimeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    mb = result["bytes_freed"] / (1024 * 1024)
    print(
        f"Deleted memo id={result['memo_id']} "
        f"({mb:.1f} MB freed, backup: {result['backup']})"
    )
    return 0


def cmd_rename(args: argparse.Namespace) -> int:
    if args.quit_app:
        quit_voice_memos()
    else:
        ensure_app_closed()
    snapshot_dir = snapshot()
    with connect(readonly=False) as conn:
        cur = conn.execute(
            "UPDATE ZCLOUDRECORDING "
            "SET ZENCRYPTEDTITLE=?, "
            "    ZCUSTOMLABEL=COALESCE(ZCUSTOMLABEL, ?), "
            "    ZCUSTOMLABELFORSORTING=? "
            "WHERE Z_PK=?",
            (args.title, args.title, args.title.lower(), args.id),
        )
        conn.commit()
        if cur.rowcount == 0:
            print(f"No recording with id={args.id}", file=sys.stderr)
            return 1
    print(f"Renamed id={args.id} -> {args.title!r} (backup: {snapshot_dir})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Apple Voice Memos helper")
    sub = p.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("list", help="List recordings")
    pl.add_argument("--limit", type=int, default=25)
    pl.add_argument("--since", help="ISO date/datetime lower bound")
    pl.add_argument("--folder")
    pl.add_argument("--json", action="store_true")
    pl.set_defaults(func=cmd_list)

    pt = sub.add_parser("transcribe", help="Print transcript text")
    pt.add_argument("id", type=int)
    pt.add_argument("--native-only", action="store_true", default=True)
    pt.set_defaults(func=cmd_transcribe)

    pr = sub.add_parser("rename", help="Rename a recording")
    pr.add_argument("id", type=int)
    pr.add_argument("title")
    pr.add_argument("--quit-app", action="store_true")
    pr.set_defaults(func=cmd_rename)

    pd = sub.add_parser("delete", help="Delete recording audio + DB entry")
    pd.add_argument("id", type=int)
    pd.add_argument("--quit-app", action="store_true", default=True)
    pd.set_defaults(func=cmd_delete)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not DB_PATH.exists():
        print(f"CloudRecordings.db not found at {DB_PATH}", file=sys.stderr)
        return 2
    try:
        return args.func(args)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
