# Second Brain (Path A)

Replication of Dr. Vivian Balakrishnan's **NanoClaw + Mnemon + Obsidian** stack.

| Component | Location | Status |
|-----------|----------|--------|
| NanoClaw | `nanoclaw/` | Cloned — run installer next |
| Mnemon (host) | Homebrew | Installed (`0.1.13`) |
| Ollama embeddings | `nomic-embed-text` | Pulled |
| Obsidian vault | `obsidian-vault/` | Scaffolded |
| Docker Desktop | — | **Required — not installed yet** |
| Claude Code | — | **Required — not installed yet** |

## Quick start

1. Read **[PATH-A-SETUP.md](./PATH-A-SETUP.md)** — full checklist in order.
2. Install Docker Desktop + Claude Code (Step 1 in that doc).
3. From `nanoclaw/` run: `bash nanoclaw.sh`
4. In Claude Code inside `nanoclaw/`, run these skills in order:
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
