"""Flashcard Mode – spaced repetition study with Y/N sorting."""
import random
import time
from datetime import datetime, timedelta
from typing import List, Optional

from rich.align import Align
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from .ui import (
    ORANGE, GREEN, RED, YELLOW, CYAN, WHITE, GREY,
    CHAPTERS, console, clear, print_logo, getch,
    blink_prompt, animated_wipe, horizontal_rule, spinner_task,
)
from .progress import PlayerProgress


# ─── Spaced repetition helpers ────────────────────────────────────────────────
def _is_due(stats: dict) -> bool:
    """Return True if a card is due for review."""
    review_at = stats.get("review_at")
    if not review_at:
        return True
    try:
        return datetime.fromisoformat(review_at) <= datetime.now()
    except Exception:
        return True


def _next_review(knew_it: bool, stats: dict) -> str:
    """Calculate next review datetime using simple spaced repetition."""
    intervals = stats.get("intervals", [1, 2, 4, 8, 16])  # days
    idx = stats.get("interval_idx", 0)

    if knew_it:
        idx = min(idx + 1, len(intervals) - 1)
        days = intervals[idx]
    else:
        idx = 0
        days = 1

    next_dt = datetime.now() + timedelta(days=days)
    return next_dt.isoformat(), idx


# ─── Card display ─────────────────────────────────────────────────────────────
def _render_card_front(term: str, card_num: int, total: int, category: str = "") -> Panel:
    txt = Text()
    txt.append("\n\n", style="")
    txt.append(f"  {term}\n\n", style=f"bold {ORANGE}", justify="center")
    if category:
        txt.append(f"  [{category}]\n\n", style=f"dim {GREY}")

    txt.append(
        "  Press [SPACE] to reveal definition\n"
        "  Press [S] to skip  |  [Q] to quit\n",
        style=f"dim {GREY}",
    )

    return Panel(
        Align.center(txt),
        title=f"[bold {ORANGE}]FLASHCARD {card_num}/{total}[/]",
        subtitle=f"[{GREY}]FRONT[/]",
        border_style=ORANGE,
        box=box.DOUBLE_EDGE,
        padding=(2, 4),
    )


def _render_card_back(term: str, definition: str, card_num: int, total: int) -> Panel:
    txt = Text()
    txt.append(f"\n  {term}\n\n", style=f"bold {ORANGE}")

    # Word-wrap definition
    words = definition.split()
    line = "  "
    for w in words:
        if len(line) + len(w) + 1 > 72:
            txt.append(line + "\n", style=WHITE)
            line = "  " + w + " "
        else:
            line += w + " "
    if line.strip():
        txt.append(line + "\n", style=WHITE)

    txt.append(
        "\n"
        f"  [{GREEN}][Y][/] I knew it  |  [{RED}][N][/] Review again  |  [{GREY}][S][/] Skip\n",
        style="",
    )

    return Panel(
        txt,
        title=f"[bold {CYAN}]FLASHCARD {card_num}/{total}[/]",
        subtitle=f"[{CYAN}]DEFINITION[/]",
        border_style=CYAN,
        box=box.DOUBLE_EDGE,
        padding=(1, 2),
    )


# ─── Session summary ──────────────────────────────────────────────────────────
def _show_summary(known: List[str], unknown: List[str], xp_earned: int):
    clear()
    print_logo()

    txt = Text()
    txt.append("\n  SESSION COMPLETE\n\n", style=f"bold {ORANGE}")
    txt.append(f"  Known:    ", style=GREY)
    txt.append(f"{len(known)}\n", style=f"bold {GREEN}")
    txt.append(f"  Review:   ", style=GREY)
    txt.append(f"{len(unknown)}\n", style=f"bold {RED}")
    txt.append(f"  XP:       ", style=GREY)
    txt.append(f"+{xp_earned}\n", style=f"bold {ORANGE}")

    if unknown:
        txt.append(f"\n  WEAK AREAS (terms to review):\n\n", style=f"bold {YELLOW}")
        for term in unknown[:10]:
            txt.append(f"  • {term}\n", style=RED)
        if len(unknown) > 10:
            txt.append(f"  ... and {len(unknown)-10} more\n", style=GREY)

    console.print(Panel(txt, border_style=ORANGE, box=box.DOUBLE_EDGE, padding=(0, 2)))
    console.print()
    blink_prompt()


# ─── Chapter selection ────────────────────────────────────────────────────────
def _select_chapter(player: PlayerProgress) -> Optional[int]:
    clear()
    print_logo()
    horizontal_rule()

    console.print(f"  [{ORANGE}]Select chapter for flashcards:[/]\n")
    unlocked = [ch for ch in range(1, 16) if player.is_chapter_unlocked(ch)]
    for ch in unlocked:
        console.print(f"  [{ORANGE}]{ch:2d}[/]  [{WHITE}]{CHAPTERS.get(ch, '')}[/]")
    console.print(f"  [{ORANGE}] 0[/]  [{WHITE}]Mixed (random from all)[/]")
    console.print()
    console.print(f"  [{GREY}]Enter chapter (0-15):[/] ", end="")
    try:
        n = int(input("").strip())
        if 0 <= n <= 15:
            return n
    except (ValueError, EOFError):
        pass
    return None


# ─── Main flashcard session ───────────────────────────────────────────────────
def run_flashcard_mode(player: PlayerProgress, cache):
    from ai.generator import get_or_generate_flashcards

    choice = _select_chapter(player)
    if choice is None:
        return

    spinner_task("Loading flashcards...", 0.5)

    try:
        if choice == 0:
            cards = []
            for ch in range(1, 16):
                if player.is_chapter_unlocked(ch):
                    ch_cards = get_or_generate_flashcards(ch, cache)
                    for c in ch_cards:
                        c["chapter_num"] = ch
                    cards.extend(ch_cards)
        else:
            cards = get_or_generate_flashcards(choice, cache)
            for c in cards:
                c["chapter_num"] = choice
    except Exception as e:
        console.print(f"[bold {RED}]Error loading flashcards: {e}[/]")
        blink_prompt()
        return

    if not cards:
        console.print(f"[bold {RED}]No flashcards available.[/]")
        blink_prompt()
        return

    # Prioritise due cards using spaced repetition
    def _priority(card: dict) -> int:
        term = card.get("term", "")
        stats = player.flashcard_stats.get(term, {})
        if _is_due(stats):
            return 0  # due first
        return 1       # not due

    cards.sort(key=_priority)
    random.shuffle(cards[:max(1, len(cards) // 2)])  # shuffle the due cards

    known: List[str] = []
    unknown: List[str] = []
    xp_earned = 0

    for i, card in enumerate(cards):
        term = card.get("term", "?")
        definition = card.get("definition", "No definition available.")
        category = card.get("category", "")

        # Front of card
        clear()
        console.print(_render_card_front(term, i + 1, len(cards), category))

        # Wait for SPACE, S, or Q
        while True:
            key = getch().lower()
            if key == " ":
                break
            if key == "s":
                break
            if key in ("q", "\x03"):
                player.flashcard_stats  # save progress so far
                _show_summary(known, unknown, xp_earned)
                player.save()
                return

        if key == "s":
            continue

        # Back of card (flip animation – just replace content)
        clear()
        console.print(_render_card_back(term, definition, i + 1, len(cards)))

        # Y / N response
        while True:
            key = getch().lower()
            if key in ("y", "n", "s", "q", "\x03"):
                break

        if key in ("q", "\x03"):
            break
        if key == "s":
            continue

        knew_it = key == "y"
        stats = player.flashcard_stats.get(term, {})
        next_review, new_idx = _next_review(knew_it, stats)
        player.flashcard_stats[term] = {
            "review_at": next_review,
            "interval_idx": new_idx,
            "intervals": stats.get("intervals", [1, 2, 4, 8, 16]),
        }

        if knew_it:
            known.append(term)
            xp_earned += 5
            console.print(f"  [{GREEN}]✔ Marked as known[/]")
            console.bell()
        else:
            unknown.append(term)
            console.print(f"  [{RED}]✘ Will review sooner[/]")

        time.sleep(0.4)

    player.add_xp(xp_earned)
    player.save()
    animated_wipe(0.3)
    _show_summary(known, unknown, xp_earned)
