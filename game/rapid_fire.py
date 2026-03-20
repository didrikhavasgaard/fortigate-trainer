"""Rapid Fire Mode – 60-second timed quiz with leaderboard."""
import queue
import random
import threading
import time
from typing import List, Optional

from rich.align import Align
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from .ui import (
    ORANGE, GREEN, RED, YELLOW, CYAN, WHITE, GREY,
    CHAPTERS, console, clear, print_logo, getch,
    render_question, render_answer_result, blink_prompt,
    animated_wipe, horizontal_rule, spinner_task,
)
from .progress import PlayerProgress

INITIAL_TIME = 60
CORRECT_BONUS = 3
WRONG_PENALTY = 2


# ─── Timer state (thread-safe) ─────────────────────────────────────────────────
class GameTimer:
    def __init__(self, initial: int = INITIAL_TIME):
        self._lock = threading.Lock()
        self.time_left = initial
        self.running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        self.running = True
        self._thread = threading.Thread(target=self._tick, daemon=True)
        self._thread.start()

    def _tick(self):
        while self.running:
            time.sleep(1)
            with self._lock:
                if self.time_left > 0:
                    self.time_left -= 1
                else:
                    self.running = False

    def add(self, secs: int):
        with self._lock:
            self.time_left = min(self.time_left + secs, 99)

    def sub(self, secs: int):
        with self._lock:
            self.time_left = max(0, self.time_left - secs)

    def get(self) -> int:
        with self._lock:
            return self.time_left

    def is_alive(self) -> bool:
        with self._lock:
            return self.running and self.time_left > 0

    def stop(self):
        self.running = False


# ─── Display helpers ───────────────────────────────────────────────────────────
def _timer_panel(time_left: int) -> Panel:
    if time_left > 15:
        color = GREEN
    elif time_left > 5:
        color = YELLOW
    else:
        color = RED

    big = f"\n  {'⏱'} {time_left:02d}s\n"
    return Panel(
        Align.center(Text(big, style=f"bold {color}")),
        border_style=color,
        box=box.HEAVY,
        padding=(0, 1),
    )


def _score_panel(score: int, streak: int, total_q: int) -> Panel:
    txt = Text()
    txt.append(f"\n  Score:   ", style=GREY)
    txt.append(f"{score}\n", style=f"bold {ORANGE}")
    txt.append(f"  Streak:  ", style=GREY)
    txt.append(f"{streak}\n", style=f"bold {YELLOW}")
    txt.append(f"  Total Q: ", style=GREY)
    txt.append(f"{total_q}\n", style=f"bold {CYAN}")
    return Panel(txt, title=f"[bold {ORANGE}]STATS[/]", border_style=ORANGE, box=box.ROUNDED)


# ─── Leaderboard ──────────────────────────────────────────────────────────────
def show_leaderboard(player: PlayerProgress):
    clear()
    print_logo()
    horizontal_rule()

    table = Table(
        title=f"[bold {ORANGE}]RAPID FIRE LEADERBOARD[/]",
        box=box.DOUBLE_EDGE,
        border_style=ORANGE,
        expand=False,
        show_lines=True,
    )
    table.add_column("#",     style=f"bold {ORANGE}", width=4, justify="right")
    table.add_column("Name",  style=WHITE, min_width=10)
    table.add_column("Score", style=f"bold {GREEN}", justify="right", min_width=8)

    board = player.rapid_fire_leaderboard or []
    if not board:
        table.add_row("-", "No scores yet", "0")
    else:
        for i, entry in enumerate(board[:10], 1):
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i}.")
            table.add_row(medal, entry.get("name", "?"), str(entry.get("score", 0)))

    console.print(Align.center(table))
    console.print()
    console.print(f"  [{ORANGE}]Personal Best: {player.rapid_fire_high_score}[/]")
    console.print()
    blink_prompt()


# ─── Game over screen ──────────────────────────────────────────────────────────
def show_game_over(score: int, correct: int, total: int, is_new_high: bool, player: PlayerProgress):
    clear()
    print_logo()

    go_art = """
  ░██████╗░░█████╗░███╗░░░███╗███████╗  ░█████╗░██╗░░░██╗███████╗██████╗░
  ██╔════╝░██╔══██╗████╗░████║██╔════╝  ██╔══██╗██║░░░██║██╔════╝██╔══██╗
  ██║░░██╗░███████║██╔████╔██║█████╗░░  ██║░░██║╚██╗░██╔╝█████╗░░██████╔╝
  ██║░░╚██╗██╔══██║██║╚██╔╝██║██╔══╝░░  ██║░░██║░╚████╔╝░██╔══╝░░██╔══██╗
  ╚██████╔╝██║░░██║██║░╚═╝░██║███████╗  ╚█████╔╝░░╚██╔╝░░███████╗██║░░██║
  ░╚═════╝░╚═╝░░╚═╝╚═╝░░░░╚═╝╚══════╝  ░╚════╝░░░░╚═╝░░░╚══════╝╚═╝░░╚═╝"""

    console.print(Align.center(f"[bold {RED}]{go_art}[/]"))
    console.print()

    result_text = Text()
    result_text.append(f"\n  Final Score:  ", style=GREY)
    result_text.append(f"{score}\n", style=f"bold {ORANGE}")
    result_text.append(f"  Correct:      ", style=GREY)
    result_text.append(f"{correct}/{total}\n", style=f"bold {GREEN}")
    if is_new_high:
        result_text.append(f"\n  ★  NEW HIGH SCORE!  ★\n", style=f"bold {YELLOW}")

    console.print(Panel(
        result_text,
        title=f"[bold {ORANGE}]RAPID FIRE RESULTS[/]",
        border_style=ORANGE,
        box=box.DOUBLE_EDGE,
        padding=(0, 2),
    ))
    console.print()

    console.print(f"  [{GREY}]Press [bold {WHITE}]L[/] to see leaderboard or any other key to continue:[/] ", end="")
    key = getch().upper()
    console.print()
    if key == "L":
        show_leaderboard(player)


# ─── Main rapid fire loop ──────────────────────────────────────────────────────
def run_rapid_fire(player: PlayerProgress, cache):
    clear()
    print_logo()

    # Gather all unlocked questions
    unlocked = [ch for ch in range(1, 16) if player.is_chapter_unlocked(ch)]
    all_questions: List[dict] = []

    spinner_task("Loading question bank...", 0.6)
    from ai.generator import get_or_generate_questions_with_fallback
    for ch in unlocked:
        try:
            qs, _ = get_or_generate_questions_with_fallback(ch, cache)
            all_questions.extend(qs)
        except Exception:
            pass

    if not all_questions:
        console.print(f"[bold {RED}]No questions available. Complete at least one mission first.[/]")
        time.sleep(2)
        return

    # Countdown before start
    for n in [3, 2, 1]:
        clear()
        console.print(Align.center(
            Text(f"\n\n\n  {n}...", style=f"bold {ORANGE}")
        ))
        time.sleep(0.8)
    clear()

    # Game state
    timer = GameTimer(INITIAL_TIME)
    score = 0
    correct_count = 0
    total_questions = 0
    streak = 0
    input_q: queue.Queue = queue.Queue()

    def _read_input():
        while True:
            try:
                ch = getch()
                input_q.put(ch)
            except Exception:
                break

    input_thread = threading.Thread(target=_read_input, daemon=True)
    input_thread.start()

    # Build question pool (shuffle)
    pool = all_questions.copy()
    random.shuffle(pool)
    pool_idx = 0

    def _next_question():
        nonlocal pool_idx
        if pool_idx >= len(pool):
            pool_idx = 0
            random.shuffle(pool)
        q = pool[pool_idx]
        pool_idx += 1
        return q

    current_q = _next_question()
    answer_pending = True
    last_result: Optional[str] = None  # "correct" | "wrong"
    result_until = 0.0

    timer.start()

    layout = Layout()
    layout.split_row(
        Layout(name="left", ratio=1),
        Layout(name="right", ratio=3),
    )

    def _build_display():
        t = timer.get()
        layout["left"].update(
            Panel(
                Text(""),
                renderable=_score_panel(score, streak, total_questions),
            )
        )
        layout["left"].update(_score_panel(score, streak, total_questions))
        layout["right"].update(render_question(
            current_q,
            total_questions + 1,
            total_questions + 1,
            CHAPTERS.get(current_q.get("chapter_num", 1), ""),
            time_left=t,
            score=score,
        ))
        return layout

    with Live(console=console, refresh_per_second=4, screen=False) as live:
        while timer.is_alive():
            t = timer.get()

            # Show result flash briefly
            if last_result and time.time() < result_until:
                if last_result == "correct":
                    live.update(Panel(
                        Align.center(Text("\n  ✔  CORRECT  +3s\n", style=f"bold {GREEN}")),
                        border_style=GREEN, box=box.DOUBLE_EDGE,
                    ))
                else:
                    live.update(Panel(
                        Align.center(Text(f"\n  ✘  WRONG  -{WRONG_PENALTY}s\n", style=f"bold {RED}")),
                        border_style=RED, box=box.DOUBLE_EDGE,
                    ))
            else:
                last_result = None
                # Build main display
                q_panel = render_question(
                    current_q,
                    total_questions + 1,
                    total_questions + 1,
                    "",
                    time_left=t,
                    score=score,
                )
                live.update(q_panel)

            # Check for input
            try:
                key = input_q.get_nowait().upper()
                if key in ("\x03", "\x04", "Q"):
                    timer.stop()
                    break
                if answer_pending and key in ("A", "B", "C", "D"):
                    answer_pending = False
                    total_questions += 1
                    is_correct = key == current_q.get("correct", "").upper()

                    if is_correct:
                        correct_count += 1
                        streak += 1
                        score += 10 + (streak * 2)
                        timer.add(CORRECT_BONUS)
                        last_result = "correct"
                        console.bell()
                    else:
                        streak = 0
                        timer.sub(WRONG_PENALTY)
                        last_result = "wrong"

                    result_until = time.time() + 0.7
                    current_q = _next_question()
                    answer_pending = True
            except queue.Empty:
                pass

            time.sleep(0.1)

    timer.stop()

    # Score outcome
    is_new_high = score > player.rapid_fire_high_score
    player.record_rapid_fire(score)
    player.add_xp(score // 2)
    player.save()

    animated_wipe(0.3)
    show_game_over(score, correct_count, total_questions, is_new_high, player)
