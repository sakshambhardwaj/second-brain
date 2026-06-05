# Second Brain (Path A)

Replication of Dr. Vivian Balakrishnan's **NanoClaw + Mnemon + Obsidian** stack.

| Component | Location | Status |
|-----------|----------|--------|
| NanoClaw | `nanoclaw/` | Deps installed — **finish `bash nanoclaw.sh`** (API + channel) |
| Mnemon (host) | Homebrew | Installed + hooks in `nanoclaw/.claude/` |
| Ollama | `qwen2.5:7b` + embeddings | Pulled |
| Obsidian vault | `obsidian-vault/` | Live — sources, wiki, executive coaching |
| Voice pipeline | `scripts/` | Running via launchd watcher |
| Docker Desktop | — | Installed & running |
| Claude Code | — | Installed (`claude --version`) |

## Quick start

**Done locally:** voice memo → Obsidian ingest, executive coaching profile, wiki entities/concepts, Mnemon hooks, launchd watcher.

**You finish (one interactive session):**

1. From `nanoclaw/` run: `bash nanoclaw.sh` (Anthropic API + pair Telegram/WhatsApp)
2. In Claude Code inside `nanoclaw/`, run these skills in order:
   - `/add-mnemon`
   - `/add-karpathy-llm-wiki`
   - `/add-whatsapp` (or `/add-telegram` to test first)
   - `/add-gmail-tool`
   - `/use-local-whisper` or `/add-voice-transcription`

## Architecture

```
obsidian-vault/sources/  ──►  ingest  ──►  mnemon graph  ──►  wiki pages
       ▲                                              │
       └──────────── rsync / iCloud bridge ───────────┘

WhatsApp / Gmail / Web  ──►  NanoClaw (Docker)  ──►  auto-recall + agent
```

Reference: [Balakrishnan gist](https://gist.github.com/VivianBalakrishnan/a7d4eec3833baee4971a0ee54b08f322)
