#!/usr/bin/env python3
"""
FortiGate Trainer – NSE 4 / FortiOS 7.6 Interactive Study Game
Entry point: main menu, first-run setup, API health, Telegram alerts.
"""
import os
import sys
import time
from pathlib import Path

# Load .env before importing anything that needs environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from rich.align import Align
from rich.columns import Columns
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.text import Text
from rich import box

from game.ui import (
    ORANGE, GREEN, RED, YELLOW, CYAN, WHITE, GREY,
    CHAPTERS, console, clear, print_logo, getch,
    blink_prompt, animated_wipe, horizontal_rule, spinner_task,
    loading_bar, ACHIEVEMENT_BADGES,
)
from game.progress import PlayerProgress, LEVELS, ACHIEVEMENTS
from ai.cache import QuestionCache
from ai.api_health import (
    check_api_key, get_stats, status_label, status_color,
    send_telegram, send_session_start_notification,
)


# ─── API status panel ─────────────────────────────────────────────────────────
def _render_api_panel(api_status: str) -> Panel:
    stats = get_stats()
    s_color = status_color(api_status)
    s_label = status_label(api_status)

    txt = Text()
    txt.append(f"\n  API Key:  ", style=GREY)
    txt.append(f"{s_label}\n", style=f"bold {s_color}")
    txt.append(f"  Tokens ▸ ", style=GREY)
    txt.append(f"session ", style=GREY)
    txt.append(f"{stats.session_tokens:,}", style=f"bold {CYAN}")
    txt.append(f"  total ", style=GREY)
    txt.append(f"{stats.total_tokens:,}\n", style=f"bold {ORANGE}")
    txt.append(f"  In/Out:   ", style=GREY)
    txt.append(f"{stats.total_input_tokens:,}", style=CYAN)
    txt.append(f" / ", style=GREY)
    txt.append(f"{stats.total_output_tokens:,}\n", style=CYAN)

    # Telegram status
    tg_ok = bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))
    txt.append(f"  Telegram: ", style=GREY)
    txt.append(f"{'✔ configured' if tg_ok else '✘ not set'}\n",
               style=f"bold {GREEN if tg_ok else GREY}")

    border = s_color if api_status != "ACTIVE" else ORANGE
    return Panel(txt, title=f"[bold {ORANGE}]API STATUS[/]", border_style=border, box=box.ROUNDED)


# ─── First-run setup ──────────────────────────────────────────────────────────
def run_first_time_setup(player: PlayerProgress, cache: QuestionCache):
    from ai.generator import pdf_exists, get_or_generate_questions_with_fallback
    from ai.generator import get_or_generate_scenarios

    clear()
    print_logo()
    horizontal_rule()

    console.print(Panel(
        Text(
            "\n  Welcome to FortiGate Trainer!\n\n"
            "  First launch detected. Setting up your training environment...\n"
            "  This will generate your question bank using the Anthropic API.\n"
            "  (This only happens once — questions are cached locally.)\n",
            style=WHITE,
        ),
        title=f"[bold {ORANGE}]FIRST-TIME SETUP[/]",
        border_style=ORANGE,
        box=box.DOUBLE_EDGE,
        padding=(0, 2),
    ))
    console.print()

    # PDF check
    if not pdf_exists():
        console.print(f"  [{RED}]✘ PDF not found[/]  [{GREY}]({os.getenv('PDF_PATH', './FortiGate_7_6_Administrator_Study_Guide-Online__1_.pdf')})[/]")
        console.print(f"  [{YELLOW}]  Using built-in question bank as fallback.[/]\n")
        time.sleep(1)
    else:
        console.print(f"  [{GREEN}]✔ PDF found[/]")

    # API key check
    console.print(f"  [{GREY}]Checking API key...[/]", end=" ")
    api_status = check_api_key(force=True)
    s_color = status_color(api_status)
    console.print(f"[bold {s_color}]{status_label(api_status)}[/]")

    if api_status == "INVALID":
        console.print(f"  [{RED}]  Key is invalid. Check ANTHROPIC_API_KEY in .env[/]")
        console.print(f"  [{YELLOW}]  Falling back to built-in questions.[/]\n")
        time.sleep(1.5)
        player.first_run = False
        player.save()
        blink_prompt()
        return

    if api_status == "NO_CREDS":
        console.print(f"  [{ORANGE}]  No API credits — falling back to built-in questions.[/]")
        console.print(f"  [{GREY}]  Add credits at console.anthropic.com/settings/billing[/]\n")
        time.sleep(1.5)
    elif api_status == "OFFLINE":
        console.print(f"  [{YELLOW}]  API offline — falling back to built-in questions.[/]\n")
        time.sleep(1)

    if api_status == "ACTIVE":
        console.print()
        console.print(f"  [{ORANGE}]Generating question bank for all 15 chapters...[/]")
        console.print(f"  [{GREY}](This may take 3-5 minutes)[/]\n")

        success = 0
        fail = 0

        with Progress(
            SpinnerColumn(spinner_name="dots", style=f"bold {ORANGE}"),
            TextColumn("[{task.description}]"),
            BarColumn(bar_width=30, style=ORANGE, complete_style=GREEN),
            TextColumn("[{task.completed}/{task.total}]"),
            console=console,
            transient=False,
        ) as prog:
            overall = prog.add_task(f"[{ORANGE}]Chapters", total=15)
            for ch in range(1, 16):
                ch_name = CHAPTERS.get(ch, f"Chapter {ch}")
                prog.update(overall, description=f"[{ORANGE}]Ch{ch:02d}: {ch_name[:28]}")
                qs, src = get_or_generate_questions_with_fallback(ch, cache)
                if qs:
                    success += 1
                else:
                    fail += 1
                prog.advance(overall)

            prog.update(overall, description=f"[{CYAN}]Scenarios...")
            try:
                get_or_generate_scenarios(cache)
            except Exception:
                pass

        console.print()
        console.print(f"  [{GREEN}]✔ Setup complete! {success} chapters ready.[/]")
        if fail:
            console.print(f"  [{YELLOW}]  {fail} chapters used built-in fallback.[/]")
    else:
        # Pre-load built-in questions into cache
        console.print(f"\n  [{ORANGE}]Pre-loading built-in question bank...[/]")
        with Progress(
            SpinnerColumn(spinner_name="dots", style=f"bold {ORANGE}"),
            TextColumn("[{task.description}]"),
            BarColumn(bar_width=30, style=ORANGE, complete_style=GREEN),
            console=console, transient=True,
        ) as prog:
            t = prog.add_task(f"[{ORANGE}]Loading...", total=15)
            for ch in range(1, 16):
                get_or_generate_questions_with_fallback(ch, cache)
                prog.advance(t)
        console.print(f"  [{GREEN}]✔ Built-in questions loaded for all 15 chapters.[/]")

    player.first_run = False
    player.save()
    console.print()
    blink_prompt("  Press any key to start training...")


# ─── XP progress bar ──────────────────────────────────────────────────────────
def _xp_bar(player: PlayerProgress, width: int = 28) -> Text:
    pct = player.level_progress_pct()
    filled = int(pct * width)
    bar = "█" * filled + "░" * (width - filled)
    lvl_idx = player.get_level_index()
    next_xp = player.xp_to_next_level()
    txt = Text()
    txt.append(f"  LVL {lvl_idx+1} ", style=f"bold {ORANGE}")
    txt.append(f"{player.get_level_name()}", style=f"bold {WHITE}")
    txt.append(f"  [{bar}]", style=f"bold {ORANGE}")
    txt.append(f"  {player.xp:,} XP", style=CYAN)
    if next_xp > 0:
        txt.append(f"  (+{next_xp:,} to next)", style=GREY)
    return txt


# ─── Achievements panel ───────────────────────────────────────────────────────
def _render_achievements(player: PlayerProgress) -> Panel:
    if not player.achievements:
        txt = Text("  No achievements yet. Start training!\n", style=GREY)
    else:
        txt = Text("\n")
        for key, info in ACHIEVEMENTS.items():
            if key in player.achievements:
                txt.append(f"  {info['icon']}  ", style=f"bold {ORANGE}")
                txt.append(f"{info['name']}\n", style=f"bold {WHITE}")
            else:
                txt.append(f"  ·  ", style=GREY)
                txt.append(f"{info['name']}\n", style=GREY)
    return Panel(txt, title=f"[bold {ORANGE}]ACHIEVEMENTS[/]", border_style=ORANGE, box=box.ROUNDED)


# ─── Stats panel ──────────────────────────────────────────────────────────────
def _render_stats(player: PlayerProgress) -> Panel:
    txt = Text()
    txt.append(f"\n  Missions:  ", style=GREY)
    txt.append(f"{len(player.completed_chapters)}/15\n", style=f"bold {ORANGE}")
    txt.append(f"  Hi-Score:  ", style=GREY)
    txt.append(f"{player.rapid_fire_high_score:,}\n", style=f"bold {GREEN}")
    txt.append(f"  Exam Best: ", style=GREY)
    txt.append(f"{int(player.exam_best_pct * 100)}%\n", style=f"bold {CYAN}")
    txt.append(f"  Scenarios: ", style=GREY)
    txt.append(f"{player.scenario_completed}\n", style=f"bold {YELLOW}")
    return Panel(txt, title=f"[bold {ORANGE}]STATS[/]", border_style=ORANGE, box=box.ROUNDED)


# ─── Easter egg ───────────────────────────────────────────────────────────────
def _easter_egg(player: PlayerProgress, cache: QuestionCache):
    clear()
    print_logo()
    horizontal_rule()

    stats = get_stats()
    api_status = stats.last_check_status

    debug_lines = [
        ("diagnose debug reset", WHITE),
        ("", WHITE),
        ("FortiGate Training Module v7.6", ORANGE),
        ("", WHITE),
        ("[system] Loading player profile...", CYAN),
        (f"[system] Player XP: {player.xp:,}", GREEN),
        (f"[system] Level: {player.get_level_name()} ({player.get_level_index()+1})", GREEN),
        (f"[system] Missions completed: {len(player.completed_chapters)}/15", GREEN),
        (f"[system] High score (rapid fire): {player.rapid_fire_high_score:,}", GREEN),
        (f"[system] Scenarios solved: {player.scenario_completed}", GREEN),
        (f"[system] Exam best: {int(player.exam_best_pct*100)}%", GREEN),
        ("", WHITE),
        (f"[system] API key status: {status_label(api_status)}", status_color(api_status)),
        (f"[system] Total tokens used: {stats.total_tokens:,}", CYAN),
        (f"[system] Session tokens: {stats.session_tokens:,}", CYAN),
        (f"[system] Input tokens: {stats.total_input_tokens:,}", CYAN),
        (f"[system] Output tokens: {stats.total_output_tokens:,}", CYAN),
        (f"[system] Billing errors: {stats.billing_error_count}", RED if stats.billing_error_count else GREY),
        ("", WHITE),
        ("[system] Achievements:", YELLOW),
    ]

    for key in player.achievements:
        info = ACHIEVEMENTS.get(key, {})
        debug_lines.append((f"  [✔] {info.get('name','')}", YELLOW))
    for key in ACHIEVEMENTS:
        if key not in player.achievements:
            info = ACHIEVEMENTS.get(key, {})
            debug_lines.append((f"  [ ] {info.get('name','')} — {info.get('desc','')}", GREY))

    debug_lines += [("", WHITE), ("[system] Cache status:", CYAN)]
    for ch in range(1, 16):
        cached = cache.has_questions(ch)
        debug_lines.append((
            f"  ch{ch:02d}: {'[cached]' if cached else '[not generated]'}",
            GREEN if cached else GREY,
        ))

    debug_lines += [
        ("", WHITE),
        ("[system] Telegram:", CYAN),
        (f"  Bot configured: {'yes' if os.getenv('TELEGRAM_BOT_TOKEN') else 'no'}",
         GREEN if os.getenv("TELEGRAM_BOT_TOKEN") else GREY),
        (f"  Last alert sent: {_ts_fmt(stats.last_telegram_ts)}", GREY),
        ("", WHITE),
        ("[system] End of debug output.", ORANGE),
        ("diagnose debug disable", WHITE),
    ]

    for line, color in debug_lines:
        console.print(f"[{color}]{line}[/]")
        time.sleep(0.035)

    console.print()
    blink_prompt()


def _ts_fmt(ts: float) -> str:
    if ts == 0:
        return "never"
    import datetime
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


# ─── Main menu ────────────────────────────────────────────────────────────────
MENU_OPTIONS = [
    ("1", "MISSION MODE",      "Chapter campaigns — earn XP, unlock chapters"),
    ("2", "LAB MODE",          "Hands-on lab walkthroughs from the lab guide"),
    ("3", "RAPID FIRE",        "60-second timed quiz — beat the clock!"),
    ("4", "SCENARIO MODE",     "Real-world troubleshooting challenges"),
    ("5", "FLASHCARDS",        "Spaced repetition study sessions"),
    ("6", "EXAM SIMULATOR",    "30Q mock exam — pass at 72%"),
    ("G", "GENERATE CONTENT",  "Pre-generate / refresh question bank"),
    ("K", "API STATUS",        "Check key health & token usage"),
    ("Q", "QUIT",              "Exit the trainer"),
]


def _render_menu(player: PlayerProgress, api_status: str) -> None:
    clear()
    from game.ui import FORTIGATE_LOGO
    console.print(f"[bold {ORANGE}]{FORTIGATE_LOGO}[/]")
    console.print()
    console.print(_xp_bar(player))
    console.print()
    horizontal_rule()
    console.print()

    for key, name, desc in MENU_OPTIONS:
        console.print(
            f"  [{ORANGE}][{key}][/]  [bold {WHITE}]{name:<22}[/]  [{GREY}]{desc}[/]"
        )

    console.print()
    horizontal_rule()
    console.print()

    # Three-column panel row
    console.print(Columns([
        _render_stats(player),
        _render_achievements(player),
        _render_api_panel(api_status),
    ], equal=True))

    console.print()
    console.print(f"  [{GREY}]Tip: type [bold {WHITE}]diagnose debug reset[/] for a hidden status dump.[/]")
    console.print()


# ─── API status screen ────────────────────────────────────────────────────────
def show_api_status(cache: QuestionCache) -> str:
    clear()
    print_logo()
    horizontal_rule()

    console.print(f"  [{ORANGE}]Checking API key health...[/]\n")
    status = check_api_key(force=True)
    stats = get_stats()
    s_color = status_color(status)

    txt = Text()
    txt.append(f"\n  Status:         ", style=GREY)
    txt.append(f"{status_label(status)}\n", style=f"bold {s_color}")
    txt.append(f"\n  TOKEN USAGE\n", style=f"bold {ORANGE}")
    txt.append(f"  Session tokens: ", style=GREY)
    txt.append(f"{stats.session_tokens:,}\n", style=f"bold {CYAN}")
    txt.append(f"  Total tokens:   ", style=GREY)
    txt.append(f"{stats.total_tokens:,}\n", style=f"bold {ORANGE}")
    txt.append(f"  Input tokens:   ", style=GREY)
    txt.append(f"{stats.total_input_tokens:,}\n", style=CYAN)
    txt.append(f"  Output tokens:  ", style=GREY)
    txt.append(f"{stats.total_output_tokens:,}\n", style=CYAN)
    txt.append(f"\n  BILLING\n", style=f"bold {ORANGE}")
    txt.append(f"  Billing errors: ", style=GREY)
    err_color = RED if stats.billing_error_count > 0 else GREEN
    txt.append(f"{stats.billing_error_count}\n", style=f"bold {err_color}")
    txt.append(f"  Alert threshold:", style=GREY)
    txt.append(f"  {stats.last_alert_threshold:,} tokens hit\n", style=GREY)

    if status == "NO_CREDS":
        txt.append(f"\n  ➡  Top up at console.anthropic.com/settings/billing\n", style=f"bold {YELLOW}")
        txt.append(f"     Built-in questions are active as fallback.\n", style=GREY)
    elif status == "INVALID":
        txt.append(f"\n  ➡  Check ANTHROPIC_API_KEY in your .env file.\n", style=f"bold {RED}")
    elif status == "ACTIVE":
        txt.append(f"\n  ✔  Key is valid and credits are available.\n", style=f"bold {GREEN}")

    txt.append(f"\n  TELEGRAM\n", style=f"bold {ORANGE}")
    tg = bool(os.getenv("TELEGRAM_BOT_TOKEN"))
    txt.append(f"  Bot token:      ", style=GREY)
    txt.append(f"{'✔ set' if tg else '✘ not set'}\n", style=f"bold {GREEN if tg else GREY}")
    txt.append(f"  Last alert:     ", style=GREY)
    txt.append(f"{_ts_fmt(stats.last_telegram_ts)}\n", style=GREY)

    console.print(Panel(txt, title=f"[bold {ORANGE}]ANTHROPIC API HEALTH[/]",
                        border_style=s_color, box=box.DOUBLE_EDGE, padding=(0, 2)))

    # Cache summary
    cached_count = len(cache.chapters_with_questions())
    console.print(f"\n  [{GREY}]Question cache: [{GREEN if cached_count == 15 else YELLOW}]{cached_count}/15 chapters[/] cached[/]")
    console.print()

    # Option to send test Telegram message
    console.print(f"  [{ORANGE}][T][/] Send test Telegram message  [{ORANGE}][Enter][/] Back")
    console.print()
    console.print(f"  [{GREY}]Choice:[/] ", end="")
    key = getch().upper()
    console.print(f"[bold {CYAN}]{key}[/]")

    if key == "T":
        ok = send_telegram(
            f"🔑 <b>FortiGate Trainer – Test Message</b>\n\n"
            f"API Status: <b>{status_label(status)}</b>\n"
            f"Total tokens: <b>{stats.total_tokens:,}</b>",
            force=True
        )
        console.print(
            f"  [{GREEN}]✔ Telegram message sent![/]" if ok
            else f"  [{RED}]✘ Failed — check TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env[/]"
        )
        time.sleep(1.5)

    return status


# ─── Generate content menu ────────────────────────────────────────────────────
def run_generate_menu(cache: QuestionCache):
    from ai.generator import get_or_generate_questions_with_fallback, get_or_generate_scenarios

    clear()
    print_logo()
    horizontal_rule()

    console.print(f"  [{ORANGE}]GENERATE / REFRESH CONTENT[/]\n")
    console.print(f"  [{ORANGE}][A][/]  [{WHITE}]Generate ALL chapters (Claude API)[/]")
    console.print(f"  [{ORANGE}][S][/]  [{WHITE}]Generate scenarios only[/]")
    console.print(f"  [{ORANGE}][C][/]  [{WHITE}]Clear cache (force regeneration)[/]")
    console.print(f"  [{ORANGE}][0][/]  [{WHITE}]Back[/]")
    console.print()
    console.print(f"  [{GREY}]Enter choice:[/] ", end="")

    key = getch().upper()
    console.print(f"[bold {CYAN}]{key}[/]")

    if key == "0":
        return

    if key == "C":
        cache.clear_all()
        console.print(f"  [{GREEN}]Cache cleared.[/]")
        time.sleep(1)
        return

    if key in ("A", "S"):
        if key == "A":
            with Progress(
                SpinnerColumn(spinner_name="dots", style=f"bold {ORANGE}"),
                TextColumn("[{task.description}]"),
                BarColumn(bar_width=30, style=ORANGE, complete_style=GREEN),
                TextColumn("[{task.completed}/{task.total}]"),
                console=console,
            ) as prog:
                task = prog.add_task(f"[{ORANGE}]Generating...", total=15)
                for ch in range(1, 16):
                    prog.update(task, description=f"[{ORANGE}]Ch{ch:02d}: {CHAPTERS.get(ch,'')[:25]}")
                    qs, src = get_or_generate_questions_with_fallback(ch, cache)
                    color = GREEN if src == "claude" else (YELLOW if src == "cache" else GREY)
                    prog.advance(task)

        console.print(f"\n  [{CYAN}]Generating scenarios...[/]")
        try:
            get_or_generate_scenarios(cache, force=True)
            console.print(f"  [{GREEN}]✔ Scenarios ready.[/]")
        except Exception as e:
            console.print(f"  [{RED}]Scenario error: {e}[/]")

        stats = get_stats()
        console.print(f"\n  [{GREY}]Session tokens used: [{CYAN}]{stats.session_tokens:,}[/][/]")

    console.print()
    blink_prompt()


# ─── Entry point ──────────────────────────────────────────────────────────────
def main():
    player = PlayerProgress.load()
    cache = QuestionCache()

    # First-run setup
    if player.first_run:
        run_first_time_setup(player, cache)

    # Background API key check (don't block startup)
    api_status = get_stats().last_check_status
    if api_status == "UNKNOWN":
        spinner_task("Checking API key...", 0.3)
        api_status = check_api_key()

    # Session start Telegram notification
    send_session_start_notification(player.get_level_name(), player.xp)

    while True:
        _render_menu(player, api_status)
        console.print(f"  [{GREY}]Enter option:[/] ", end="")

        line = input("").strip()

        # Easter egg
        if line.lower() == "diagnose debug reset":
            _easter_egg(player, cache)
            player = PlayerProgress.load()
            continue

        key = line[:1].upper() if line else ""

        if key == "1":
            from game.mission import run_mission, show_chapter_select
            chapter = show_chapter_select(player, cache)
            if chapter:
                run_mission(chapter, player, cache)

        elif key == "2":
            from game.lab_mode import run_lab_mode
            run_lab_mode(player, cache)

        elif key == "3":
            from game.rapid_fire import run_rapid_fire
            run_rapid_fire(player, cache)

        elif key == "4":
            from game.scenario import run_scenario_mode
            run_scenario_mode(player, cache)

        elif key == "5":
            from game.flashcard import run_flashcard_mode
            run_flashcard_mode(player, cache)

        elif key == "6":
            from game.exam import run_exam
            run_exam(player, cache)

        elif key == "G":
            run_generate_menu(cache)

        elif key == "K":
            api_status = show_api_status(cache)

        elif key in ("Q", "\x03", "\x04"):
            stats = get_stats()
            send_telegram(
                f"👋 <b>FortiGate Trainer – Session Ended</b>\n\n"
                f"Player: <b>{player.get_level_name()}</b> ({player.xp:,} XP)\n"
                f"Session tokens: <b>{stats.session_tokens:,}</b>\n"
                f"Cumulative tokens: <b>{stats.total_tokens:,}</b>"
            )
            clear()
            console.print(f"\n  [{ORANGE}]FortiGate Trainer – Stay certified. Keep learning.[/]\n")
            sys.exit(0)

        # Refresh API status and player data after each mode
        api_status = get_stats().last_check_status or api_status
        player = PlayerProgress.load()


if __name__ == "__main__":
    main()
