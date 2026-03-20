# FortiGate Trainer

**Interactive terminal study game for the Fortinet NSE 4 / FortiOS 7.6 exam.**

Reads directly from the official study guide PDF and uses the Anthropic Claude API to generate dynamic, AI-powered study content.

---

## Features

| Mode | Description |
|------|-------------|
| **Mission Mode** | Chapter-by-chapter campaign with XP, grades (S/A/B/C/F), and chapter unlocks |
| **Rapid Fire** | 60-second countdown with live timer — correct answers add time, wrong ones subtract |
| **Scenario Mode** | Multi-step CLI troubleshooting challenges with branching logic |
| **Flashcard Mode** | Spaced repetition flashcards with Y/N sorting and weak-area summary |
| **Exam Simulator** | Full 30-question mock exam, 45-minute timer, chapter breakdown, pass/fail at 72% |

**Progression system:** XP → Levels (Trainee → NSE4 Ready) + 6 achievement badges.

---

## Setup

### 1. Clone / place the PDF

```
fortigate-trainer/
├── FortiGate_7_6_Administrator_Study_Guide-Online__1_.pdf   ← place here
├── main.py
└── ...
```

Or set a custom path in `.env`:
```
PDF_PATH=/path/to/FortiGate_7_6_Administrator_Study_Guide-Online__1_.pdf
```

### 2. Create virtual environment

```bash
cd fortigate-trainer
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure API key

```bash
cp .env.example .env
# Edit .env and set your ANTHROPIC_API_KEY
```

### 4. Run

```bash
python main.py
```

On first launch, the trainer will automatically extract chapter text from the PDF and generate a question bank (~20 questions per chapter, 5 scenarios, 15 flashcards per chapter). This takes **3-5 minutes** and only happens once — questions are cached in `data/questions_cache.json`.

---

## Requirements

- Python 3.9+
- Terminal with 256-color support (macOS Terminal, iTerm2, Windows Terminal, most Linux terminals)
- `ANTHROPIC_API_KEY` environment variable

## Files

```
fortigate-trainer/
├── main.py                     # Entry point, main menu, first-run setup
├── game/
│   ├── mission.py              # Mission mode (chapter campaigns)
│   ├── rapid_fire.py           # Rapid fire timed mode
│   ├── scenario.py             # Scenario troubleshooting mode
│   ├── flashcard.py            # Flashcard spaced repetition mode
│   ├── exam.py                 # Exam simulator
│   ├── progress.py             # XP, levels, achievements, save/load
│   └── ui.py                   # Rich UI components, colors, ASCII art
├── ai/
│   ├── generator.py            # Claude API calls + PDF extraction
│   └── cache.py                # Question caching to JSON
├── data/
│   ├── progress.json           # Player save data (auto-created)
│   └── questions_cache.json    # Cached AI questions (auto-created)
├── requirements.txt
├── .env.example
└── README.md
```

## Easter Egg

On the main menu, type exactly: `diagnose debug reset`

---

## Tips

- Start with **Mission Mode** — Chapter 1 unlocks first, then each completed chapter unlocks the next.
- Use **Flashcard Mode** to memorize key terms before attempting the **Exam Simulator**.
- **Scenario Mode** pulls from Chapter 15 (Diagnostics) — great for learning the `diagnose debug flow` workflow.
- Press **G** on the main menu to pre-generate all content before going offline.
- All questions reference FortiOS 7.6 specifics — CLI commands, defaults, and behavior.

---

*Powered by Anthropic Claude · Built with Rich · Not affiliated with Fortinet*
