# yt-coding â€” Code-Only Video Director Workspace

Folder-wise workspace for researching, scripting, coding, and rendering **Instagram Reels**, **YouTube Shorts**, and **YouTube** videos without AI image/video generators or paid APIs.

## Directory Layout

```text
yt-coding/
â”œâ”€â”€ AGENTS.md                        # Enforces folder isolation & code-only director rules
â”œâ”€â”€ .agents/skills/ig-yt-rnd/        # Instagram & YouTube topic/reference R&D skill
â”œâ”€â”€ _template/                       # Clean blueprint copied for every new video
â”œâ”€â”€ scripts/new_video.ps1            # Scaffolds videos/<YYYY-MM-DD_slug>/
â””â”€â”€ videos/                          # One isolated folder per video project
```

## Quick Start

1. Open `D:\rudy youtube\yt coding` as your active workspace in Antigravity.
2. Create an isolated folder for a new video (or ask the agent to create one):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "./scripts/new_video.ps1" -Slug "my-topic" -Platform instagram -Topic "Your topic" -Reference "https://..."
   ```
3. Give the agent your reference video (file or link), topic, and target platform (`instagram`, `youtube-shorts`, or `youtube`).
4. On first run, the agent checks installed tools (`check_env.ps1`) and asks approval before installing anything missing.
5. After reference breakdown + R&D + 5 weaknesses + script/shot plan, the agent pauses for your approval before generating voiceover and shot code.


