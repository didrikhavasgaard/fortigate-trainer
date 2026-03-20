"""Exam Simulator – 30-question mock NSE4 exam with 45-minute timer."""
import random
import threading
import time
from typing import List, Optional

from rich.align import Align
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TextColumn
from rich.table import Table
from rich.text import Text
from rich import box

from .ui import (
    ORANGE, GREEN, RED, YELLOW, CYAN, WHITE, GREY,
    CHAPTERS, console, clear, print_logo, getch,
    blink_prompt, animated_wipe, horizontal_rule, spinner_task,
    grade_from_score, grade_color, GRADE_ART,
)
from .progress import PlayerProgress

EXAM_QUESTIONS = 30
EXAM_MINUTES = 45
PASS_PCT = 0.72

# Chapter weights for question sampling (mirrors real NSE4 topic weighting)
CHAPTER_WEIGHTS = {
    1:  8,   # System and Network Settings
    2:  12,  # Firewall Policies and NAT
    3:  7,   # Routing
    4:  6,   # Firewall Authentication
    5:  5,   # FSSO
    6:  5,   # Certificates
    7:  6,   # Antivirus
    8:  6,   # Web Filtering
    9:  7,   # IPS and App Control
    10: 8,   # SSL VPN
    11: 8,   # IPsec VPN
    12: 6,   # SD-WAN
    13: 5,   # Security Fabric
    14: 6,   # High Availability
    15: 5,   # Diagnostics
}


# ─── Exam timer (thread-safe) ─────────────────────────────────────────────────
class ExamTimer:
    def __init__(self, minutes: int = EXAM_MINUTES):
        self._lock = threading.Lock()
        self.seconds_left = minutes * 60
        self.running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        self.running = True
        self._thread = threading.Thread(target=self._tick, daemon=True)
        self._thread.start()

    def _tick(self):
        while self.running and self.seconds_left > 0:
            time.sleep(1)
            with self._lock:
                self.seconds_left = max(0, self.seconds_left - 1)
        self.running = False

    def get(self) -> int:
        with self._lock:
            return self.seconds_left

    def is_alive(self) -> bool:
        with self._lock:
            return self.running and self.seconds_left > 0

    def stop(self):
        self.running = False

    def fmt(self) -> str:
        t = self.get()
        m, s = divmod(t, 60)
        return f"{m:02d}:{s:02d}"

    def color(self) -> str:
        t = self.get()
        if t > 600:
            return GREEN
        if t > 180:
            return YELLOW
        return RED


# ─── Build weighted question pool ─────────────────────────────────────────────
def _build_exam_pool(cache, player: PlayerProgress) -> List[dict]:
    all_qs: dict[int, List[dict]] = {}
    for ch in range(1, 16):
        if cache.has_questions(ch):
            qs = cache.get_questions(ch)
            for q in qs:
                q["_chapter"] = ch
            all_qs[ch] = qs

    if not all_qs:
        return []

    # Weight-based sampling
    pool = []
    total_weight = sum(CHAPTER_WEIGHTS.get(ch, 5) for ch in all_qs)
    for ch, qs in all_qs.items():
        weight = CHAPTER_WEIGHTS.get(ch, 5)
        n = max(1, round(EXAM_QUESTIONS * weight / total_weight))
        pool.extend(random.sample(qs, min(n, len(qs))))

    random.shuffle(pool)
    return pool[:EXAM_QUESTIONS]


# ─── Exam question display ────────────────────────────────────────────────────
def _render_exam_question(q: dict, num: int, total: int, timer: ExamTimer) -> Panel:
    t_color = timer.color()
    time_str = timer.fmt()

    txt = Text()
    txt.append(f"\n  Q{num:02d}/{total:02d}  ", style=f"bold {ORANGE}")
    txt.append(f"[⏱ {time_str}]\n\n", style=f"bold {t_color}")

    # Question text
    txt.append(f"  {q['question']}\n\n", style=f"bold {WHITE}")

    for opt in q.get("options", []):
        letter = opt[0] if opt else "?"
        txt.append(f"  [{letter}] ", style=f"bold {CYAN}")
        txt.append(opt[3:] if len(opt) > 3 else opt, style=WHITE)
        txt.append("\n")
    txt.append("\n")
    txt.append("  No hints available during exam mode.\n", style=f"dim {GREY}")

    return Panel(
        txt,
        title=f"[bold {ORANGE}]NSE 4 EXAM SIMULATOR[/]",
        border_style=ORANGE,
        box=box.DOUBLE_EDGE,
        padding=(0, 1),
    )


# ─── Results screen ───────────────────────────────────────────────────────────
def _show_results(answers: List[dict], questions: List[dict], player: PlayerProgress, time_taken: int):
    clear()
    print_logo()

    correct_total = sum(1 for a, q in zip(answers, questions)
                        if a.get("answer", "").upper() == q.get("correct", "").upper())
    pct = correct_total / max(len(questions), 1)
    passed = pct >= PASS_PCT

    grade = grade_from_score(correct_total, len(questions))
    g_color = grade_color(grade)

    # Grade art
    console.print(Align.center(f"[bold {g_color}]{GRADE_ART.get(grade, '')}[/]"))

    # Summary panel
    m, s = divmod(time_taken, 60)
    status_text = f"[bold {GREEN}]PASS[/]" if passed else f"[bold {RED}]FAIL[/]"
    summary = Text()
    summary.append(f"\n  EXAM RESULTS\n\n", style=f"bold {ORANGE}")
    summary.append(f"  Score:    ", style=GREY)
    summary.append(f"{correct_total}/{len(questions)} ({int(pct*100)}%)\n", style=f"bold {g_color}")
    summary.append(f"  Status:   ", style=GREY)
    summary.append(f"{'PASS' if passed else 'FAIL'}  ", style=f"bold {GREEN if passed else RED}")
    summary.append(f"(passing score: {int(PASS_PCT*100)}%)\n", style=GREY)
    summary.append(f"  Time:     ", style=GREY)
    summary.append(f"{m:02d}:{s:02d}\n", style=WHITE)

    console.print(Panel(summary, border_style=g_color, box=box.DOUBLE_EDGE, padding=(0, 2)))
    console.print()

    # Per-chapter breakdown
    ch_correct: dict[int, list] = {}
    ch_total: dict[int, list] = {}
    for a, q in zip(answers, questions):
        ch = q.get("_chapter", 0)
        if ch:
            ch_total.setdefault(ch, []).append(q)
            if a.get("answer", "").upper() == q.get("correct", "").upper():
                ch_correct.setdefault(ch, []).append(q)

    table = Table(
        title=f"[bold {ORANGE}]CHAPTER BREAKDOWN[/]",
        box=box.SIMPLE_HEAVY,
        border_style=ORANGE,
        show_lines=True,
        expand=True,
    )
    table.add_column("Chapter", style=WHITE, min_width=30)
    table.add_column("Score",   justify="center", width=10)
    table.add_column("Status",  justify="center", width=12)

    weak_areas = []
    for ch in sorted(ch_total.keys()):
        total_ch = len(ch_total.get(ch, []))
        corr_ch = len(ch_correct.get(ch, []))
        ch_pct = corr_ch / max(total_ch, 1)
        status_color = GREEN if ch_pct >= 0.72 else RED
        status_label = "OK" if ch_pct >= 0.72 else "WEAK"
        if ch_pct < 0.72:
            weak_areas.append(CHAPTERS.get(ch, f"Chapter {ch}"))
        table.add_row(
            f"Ch{ch:02d}: {CHAPTERS.get(ch, '')}",
            f"[{status_color}]{corr_ch}/{total_ch}[/]",
            f"[bold {status_color}]{status_label}[/]",
        )

    console.print(Align.center(table))
    console.print()

    if weak_areas:
        txt = Text()
        txt.append("  RECOMMENDED STUDY AREAS\n\n", style=f"bold {YELLOW}")
        for area in weak_areas:
            txt.append(f"  • {area}\n", style=RED)
        console.print(Panel(txt, border_style=YELLOW, box=box.ROUNDED))

    # Save best score
    if pct > player.exam_best_pct:
        player.exam_best_pct = pct
    xp_earned = int(pct * 200)
    levelled_up = player.add_xp(xp_earned)
    new_achievements = player.check_achievements()
    player.save()

    console.print(f"\n  [{GREEN}]+{xp_earned} XP earned[/]")
    if levelled_up:
        console.print(f"  [bold {ORANGE}]★ LEVEL UP! ★[/]")
    if new_achievements:
        from .progress import ACHIEVEMENTS
        for key in new_achievements:
            info = ACHIEVEMENTS.get(key, {})
            console.print(f"  [{YELLOW}]{info.get('icon','★')} Achievement: {info.get('name','')}[/]")

    console.print()
    blink_prompt()


# ─── Intro screen ─────────────────────────────────────────────────────────────
def _show_intro():
    clear()
    print_logo()
    horizontal_rule()

    txt = Text()
    txt.append("\n  NSE 4 EXAM SIMULATOR\n\n", style=f"bold {ORANGE}")
    txt.append("  Simulates the real Fortinet NSE 4 exam experience.\n\n", style=WHITE)
    txt.append(f"  Questions:   ", style=GREY)
    txt.append(f"{EXAM_QUESTIONS}\n", style=f"bold {ORANGE}")
    txt.append(f"  Time limit:  ", style=GREY)
    txt.append(f"{EXAM_MINUTES} minutes\n", style=f"bold {ORANGE}")
    txt.append(f"  Pass score:  ", style=GREY)
    txt.append(f"{int(PASS_PCT*100)}%\n\n", style=f"bold {ORANGE}")
    txt.append("  Rules:\n", style=f"bold {YELLOW}")
    txt.append("  • No hints or explanations during the exam\n", style=WHITE)
    txt.append("  • Questions from all chapters\n", style=WHITE)
    txt.append("  • Timer counts down — exam ends when time expires\n", style=WHITE)
    txt.append("  • Full breakdown provided after completion\n\n", style=WHITE)
    txt.append("  Press [ENTER] to begin or [Q] to cancel.\n", style=f"bold {CYAN}")

    console.print(Panel(txt, border_style=ORANGE, box=box.DOUBLE_EDGE, padding=(0, 2)))

    while True:
        key = getch()
        if key in ("\r", "\n", " "):
            return True
        if key in ("q", "Q", "\x03"):
            return False


# ─── Main exam runner ─────────────────────────────────────────────────────────
def run_exam(player: PlayerProgress, cache):
    from ai.generator import get_or_generate_questions_with_fallback

    if not _show_intro():
        return

    # Ensure questions exist for all chapters (use built-in fallback if API unavailable)
    spinner_task("Building exam from study guide...", 0.8)
    for ch in range(1, 16):
        if not cache.has_questions(ch):
            try:
                get_or_generate_questions_with_fallback(ch, cache)
            except Exception:
                pass  # skip if unavailable

    questions = _build_exam_pool(cache, player)
    if not questions:
        console.print(f"[bold {RED}]Insufficient questions. Generate question bank first.[/]")
        blink_prompt()
        return

    if len(questions) < EXAM_QUESTIONS:
        console.print(
            f"[{YELLOW}]Only {len(questions)} questions available "
            f"(need {EXAM_QUESTIONS}). Proceeding with available questions.[/]"
        )
        time.sleep(1.5)

    timer = ExamTimer(EXAM_MINUTES)
    answers = []
    exam_start = time.time()
    timer.start()

    for i, q in enumerate(questions):
        if not timer.is_alive():
            # Time expired — mark remaining as unanswered
            for j in range(i, len(questions)):
                answers.append({"answer": "", "time": 0})
            break

        clear()
        console.print(_render_exam_question(q, i + 1, len(questions), timer))
        console.print(f"\n  [{GREY}]Answer (A/B/C/D) or [S] to skip:[/] ", end="")

        q_start = time.time()
        while True:
            key = getch().upper()
            if key in ("A", "B", "C", "D"):
                break
            if key == "S":
                key = ""  # unanswered
                break
            if key in ("\x03", "\x04"):
                # Abort exam
                timer.stop()
                console.print(f"\n  [{YELLOW}]Exam aborted.[/]")
                time.sleep(1)
                return

        console.print(f"[bold {CYAN}]{key or '(skipped)'}[/]")
        answers.append({"answer": key, "time": time.time() - q_start})
        time.sleep(0.15)

    timer.stop()
    time_taken = int(time.time() - exam_start)

    animated_wipe(0.4)
    _show_results(answers, questions, player, time_taken)
