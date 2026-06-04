# Path A Setup — Full Diplomat Stack

Your project lives at `~/Projects/second-brain`. Follow these steps in order.

---

## Phase 0 — Already done

- [x] Project created at `~/Projects/second-brain`
- [x] NanoClaw cloned to `nanoclaw/`
- [x] Mnemon installed on host (`mnemon --version`)
- [x] Ollama + `nomic-embed-text` pulled (local embeddings for Mnemon recall)
- [x] Obsidian vault scaffolded at `obsidian-vault/`

---

## Phase 1 — Prerequisites (you do this once)

### 1. Docker Desktop

NanoClaw runs agents in isolated containers. Install and **start** Docker:

```bash
brew install --cask docker
open -a Docker
```

Wait until the whale icon in the menu bar shows "Docker Desktop is running".

Verify:

```bash
docker info
```

### 2. Claude Code

NanoClaw's installer and skills (`/add-mnemon`, `/add-whatsapp`, etc.) run through Claude Code.

Download: https://claude.ai/download

Verify:

```bash
claude --version
```

### 3. Anthropic API access

You need either:

- A **Claude Pro/Max** subscription (used via Claude Code), or
- An **Anthropic API key** (pay-as-you-go)

NanoClaw routes credentials through [OneCLI](https://github.com/onecli/onecli) so containers never hold raw keys. The installer sets this up.

### 4. Obsidian (optional but recommended)

Install Obsidian: https://obsidian.md

Open vault: **File → Open folder as vault** → select:

```
~/Projects/second-brain/obsidian-vault
```

Install the **Web Clipper** browser extension for mobile/article clipping.

---

## Phase 2 — NanoClaw install (interactive)

```bash
cd ~/Projects/second-brain/nanoclaw
bash nanoclaw.sh
```

The script will:

1. Install Node 20+ and pnpm if missing
2. Register Anthropic credentials via OneCLI
3. Build the agent Docker image
4. Pair your first channel (pick **Telegram** first for easier testing, then add WhatsApp)

If a step fails, the script may hand off to Claude Code to diagnose. You can also run `claude` then `/debug`.

---

## Phase 3 — Memory layer (Mnemon + wiki)

Run these **inside Claude Code** from the `nanoclaw/` directory:

### 3a. Persistent graph memory

```
/add-mnemon
```

This patches the Docker image so every agent invocation:

- Runs semantic **recall** before responding
- **Remembers** new facts after conversations

Rebuild happens automatically. Memory persists in each group's `.claude/mnemon/` mount.

### 3b. Karpathy LLM Wiki (human-readable layer)

```
/add-karpathy-llm-wiki
```

When prompted:

- **Group:** Main group (or dedicated wiki group)
- **Domain:** Your topics (work, research, personal — whatever you ingest)
- **Sources:** URLs, articles, transcripts, voice notes
- **Lint schedule:** Weekly recommended

This creates `wiki/` and `sources/` in your NanoClaw group folder and wires the agent to maintain cross-linked markdown pages.

### 3c. Mount Obsidian vault into the agent

Tell Claude Code to mount your vault (or run `/manage-mounts`):

```
Mount ~/Projects/second-brain/obsidian-vault read-write into the main agent group.
Use it for wiki output (entities/, concepts/, timelines/) and raw sources (sources/).
```

Balakrishnan's Pi uses iCloud + rsync; on Mac you can point Obsidian directly at this folder — no Pi bridge needed until you want 24/7 ingest while the Mac sleeps.

### 3d. Host Mnemon (for Claude Code outside NanoClaw)

Optional but useful when editing the vault locally:

```bash
cd ~/Projects/second-brain/nanoclaw
mnemon setup
```

Start a new Claude Code session — hooks will recall/remember during local work too.

---

## Phase 4 — Channels & multimodal (Balakrishnan's daily use)

Run in Claude Code from `nanoclaw/`:

| Skill | Purpose |
|-------|---------|
| `/add-whatsapp` | Message the assistant from your phone |
| `/add-gmail-tool` | Read/send email |
| `/use-local-whisper` | Transcribe voice notes locally (privacy) |
| `/add-ollama-tool` | Optional: local model tools inside container |

**Security (important):** WhatsApp and email are untrusted input. After setup:

- Enable **sender allowlists** for who can trigger the agent
- Review **mount allowlists** — block `.ssh`, credentials, etc.
- Read `nanoclaw/docs/SECURITY.md`

Test with Telegram before WhatsApp if you want a safer first channel.

---

## Phase 5 — Scheduled briefings

Once the assistant responds on your channel, set up recurring tasks via chat:

```
@Andy every weekday at 9am, run a briefing: check news on [topics], recall relevant mnemon facts, and message me a summary.
```

Balakrishnan uses **bash pre-check scripts** so the LLM only wakes when something changed. Ask Claude Code to add pre-checks for your scheduled tasks after the first week of use.

---

## Phase 6 — Ingest pipeline (articles → memory → wiki)

### Manual (start here)

1. Clip an article with Obsidian Web Clipper → lands in `obsidian-vault/sources/`
2. Message your assistant: "Ingest the new article in sources/ about X"
3. Agent extracts facts → `mnemon remember` → updates wiki pages

### Automated (Mac, optional)

Watch for new files and notify the agent:

```bash
# Install fswatch if needed: brew install fswatch
~/Projects/second-brain/scripts/watch-articles.sh
```

Run via `launchd` for always-on watching (see `scripts/com.secondbrain.article-watcher.plist`).

---

## Phase 7 — Move to Raspberry Pi (optional, true Path A)

Balakrishnan runs 24/7 on a **Pi 5 (~$80)**. Move when Mac setup works:

1. Flash Raspberry Pi OS 64-bit on Pi 5
2. Install Docker, clone this repo, run `bash nanoclaw.sh` on the Pi
3. Copy `groups/` and Mnemon data from Mac
4. Set up iCloud + rsync bridge if you clip articles on iOS (see gist `docs/obsidian-setup/` pattern)

---

## Verify everything works

```bash
# Mnemon on host
mnemon recall "test" --limit 3

# Ollama embeddings
curl -s http://localhost:11434/api/tags | grep nomic-embed-text

# Docker
docker ps

# NanoClaw service (after install)
cd ~/Projects/second-brain/nanoclaw && source setup/lib/install-slug.sh 2>/dev/null; echo "Check launchctl/systemctl status manually"
```

**Memory test:** Tell the assistant a unique fact ("My project codename is Aurora-7"). Start a new session. Ask "What's my project codename?" — it should recall without you repeating it.

**Wiki test:** Drop a short article in `obsidian-vault/sources/`. Ask the agent to ingest it. Check `obsidian-vault/entities/` or group `wiki/` for new pages.

---

## Costs (rough)

| Item | Cost |
|------|------|
| Mac Path A | $0 hardware (uses your Mac) |
| Pi Path A | ~$80 Pi 5 + power |
| Claude API | ~$5–20/month depending on usage |
| Ollama embeddings | Free (local) |

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `docker: command not found` | Install Docker Desktop, wait for it to start |
| `claude: command not found` | Install Claude Code from anthropic.com |
| Mnemon recall empty | Run a conversation first; check `mnemon status` |
| Memory not persisting in NanoClaw | Re-run `/add-mnemon`, rebuild image, check container mounts |
| WhatsApp won't pair | Use `/add-whatsapp` QR flow; check Baileys logs |

For NanoClaw issues: `claude` → `/debug`
