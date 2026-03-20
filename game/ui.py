"""Shared Rich UI components, colors, ASCII art, and helpers."""
import sys
import os
import time
import threading
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from rich.align import Align
from rich.table import Table
from rich.style import Style
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn
from rich.layout import Layout
from rich.live import Live
from rich import box

# ─── Color palette ────────────────────────────────────────────────────────────
ORANGE      = "#FF6600"
ORANGE_DIM  = "#CC4400"
DARK_BG     = "grey11"
GREEN       = "#00FF41"
GREEN_DIM   = "#00BB30"
RED         = "#FF3333"
YELLOW      = "#FFD700"
CYAN        = "#00D4FF"
WHITE       = "#E8E8E8"
GREY        = "#888888"
BLUE        = "#4488FF"

console = Console()

# ─── ASCII art ─────────────────────────────────────────────────────────────────
FORTIGATE_LOGO = r"""
  ███████╗ ██████╗ ██████╗ ████████╗██╗ ██████╗  █████╗ ████████╗███████╗
  ██╔════╝██╔═══██╗██╔══██╗╚══██╔══╝██║██╔════╝ ██╔══██╗╚══██╔══╝██╔════╝
  █████╗  ██║   ██║██████╔╝   ██║   ██║██║  ███╗███████║   ██║   █████╗
  ██╔══╝  ██║   ██║██╔══██╗   ██║   ██║██║   ██║██╔══██║   ██║   ██╔══╝
  ██║     ╚██████╔╝██║  ██║   ██║   ██║╚██████╔╝██║  ██║   ██║   ███████╗
  ╚═╝      ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ╚═╝ ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ╚══════╝
       ████████╗██████╗  █████╗ ██╗███╗   ██╗███████╗██████╗
       ╚══██╔══╝██╔══██╗██╔══██╗██║████╗  ██║██╔════╝██╔══██╗
          ██║   ██████╔╝███████║██║██╔██╗ ██║█████╗  ██████╔╝
          ██║   ██╔══██╗██╔══██║██║██║╚██╗██║██╔══╝  ██╔══██╗
          ██║   ██║  ██║██║  ██║██║██║ ╚████║███████╗██║  ██║
          ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝
"""

STUDY_SUBTITLE = "[ NSE 4 / FortiOS 7.6 Interactive Study Game ]"

GRADE_ART = {
    "S": r"""
  ███████╗
  ██╔════╝
  ███████╗
  ╚════██║
  ███████║
  ╚══════╝""",
    "A": r"""
   █████╗
  ██╔══██╗
  ███████║
  ██╔══██║
  ██║  ██║
  ╚═╝  ╚═╝""",
    "B": r"""
  ██████╗
  ██╔══██╗
  ██████╔╝
  ██╔══██╗
  ██████╔╝
  ╚═════╝""",
    "C": r"""
   ██████╗
  ██╔════╝
  ██║
  ██║
  ╚██████╗
   ╚═════╝""",
    "F": r"""
  ███████╗
  ██╔════╝
  █████╗
  ██╔══╝
  ██║
  ╚═╝""",
}

ACHIEVEMENT_BADGES = {
    "first_blood":    "[ FIRST BLOOD ]",
    "speed_demon":    "[ SPEED DEMON ]",
    "perfect_policy": "[ PERFECT POLICY ]",
    "vpn_master":     "[ VPN MASTER ]",
    "diagnostics_pro":"[ DIAGNOSTICS PRO ]",
    "nse4_ready":     "[ NSE4 READY ]",
}

# ─── getch – cross-platform single-key input ───────────────────────────────────
def getch() -> str:
    """Read a single keypress without Enter."""
    if os.name == "nt":
        import msvcrt
        ch = msvcrt.getch()
        return ch.decode("utf-8", errors="replace")
    else:
        import tty
        import termios
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        return ch


def getch_with_timeout(timeout: float) -> Optional[str]:
    """Read a single keypress with a timeout. Returns None on timeout."""
    if os.name == "nt":
        import msvcrt
        deadline = time.time() + timeout
        while time.time() < deadline:
            if msvcrt.kbhit():
                return msvcrt.getch().decode("utf-8", errors="replace")
            time.sleep(0.05)
        return None
    else:
        import select
        import tty
        import termios
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            rlist, _, _ = select.select([sys.stdin], [], [], timeout)
            if rlist:
                return sys.stdin.read(1)
            return None
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


# ─── Transition / animation helpers ───────────────────────────────────────────
def animated_wipe(duration: float = 0.4):
    """Brief animated wipe transition between screens."""
    width = console.width
    chars = "▓▒░"
    steps = 6
    for i in range(steps):
        frac = (i + 1) / steps
        filled = int(frac * width)
        bar = chars[i % len(chars)] * filled
        console.print(f"\r[{ORANGE}]{bar}[/]", end="", highlight=False)
        time.sleep(duration / steps)
    console.print()


def blink_prompt(message: str = "Press any key to continue...", blinks: int = 2):
    """Display a blinking prompt and wait for keypress."""
    for _ in range(blinks):
        console.print(f"[{GREY}]{message}[/]", end="\r")
        time.sleep(0.45)
        console.print(" " * len(message), end="\r")
        time.sleep(0.25)
    console.print(f"[{WHITE}]{message}[/]", end="\r")
    getch()
    console.print()


def spinner_task(message: str, duration: float = 1.2):
    """Show a spinner for a task."""
    with Progress(
        SpinnerColumn(spinner_name="dots", style=f"bold {ORANGE}"),
        TextColumn(f"[{WHITE}]{message}[/]"),
        transient=True,
        console=console,
    ) as prog:
        prog.add_task("", total=None)
        time.sleep(duration)


def loading_bar(message: str, steps: int = 20, duration: float = 0.8):
    """Animated loading bar."""
    with Progress(
        TextColumn(f"[{ORANGE}]{message}[/]"),
        BarColumn(bar_width=40, style=f"bold {ORANGE}", complete_style=f"bold {GREEN}"),
        TextColumn("[{task.percentage:>3.0f}%]"),
        console=console,
        transient=True,
    ) as prog:
        task = prog.add_task("", total=steps)
        for _ in range(steps):
            time.sleep(duration / steps)
            prog.advance(task)


# ─── Question renderer ─────────────────────────────────────────────────────────
def render_question(
    question: dict,
    question_num: int,
    total: int,
    chapter_name: str = "",
    time_left: Optional[int] = None,
    score: Optional[int] = None,
) -> Panel:
    """Build a Rich Panel containing a formatted multiple-choice question."""
    header_parts = [f"[bold {ORANGE}]Q{question_num}/{total}[/]"]
    if chapter_name:
        header_parts.append(f"[{GREY}]{chapter_name}[/]")
    if time_left is not None:
        color = GREEN if time_left > 15 else (YELLOW if time_left > 5 else RED)
        header_parts.append(f"[bold {color}]⏱  {time_left}s[/]")
    if score is not None:
        header_parts.append(f"[{CYAN}]Score: {score}[/]")

    header = "  ".join(header_parts)

    txt = Text()
    txt.append(f"\n  {question['question']}\n\n", style=f"bold {WHITE}")
    option_styles = {"A": CYAN, "B": CYAN, "C": CYAN, "D": CYAN}
    for opt in question.get("options", []):
        letter = opt[0] if opt else "?"
        txt.append(f"  [{letter}] ", style=f"bold {option_styles.get(letter, WHITE)}")
        txt.append(opt[3:] if len(opt) > 3 else opt, style=WHITE)
        txt.append("\n")
    txt.append("\n")

    return Panel(
        txt,
        title=header,
        border_style=ORANGE,
        box=box.DOUBLE_EDGE,
        padding=(0, 1),
    )


def render_answer_result(question: dict, user_answer: str, elapsed: float) -> Panel:
    """Show correct/incorrect result with explanation."""
    correct = question.get("correct", "A")
    is_correct = user_answer.upper() == correct.upper()

    txt = Text()
    if is_correct:
        txt.append("  ✔  CORRECT!\n\n", style=f"bold {GREEN}")
        console.bell()
    else:
        txt.append(f"  ✘  WRONG  –  correct answer: [{correct}]\n\n", style=f"bold {RED}")

    txt.append("  Explanation:\n", style=f"bold {YELLOW}")
    explanation = question.get("explanation", "")
    # word-wrap at ~72 chars
    words = explanation.split()
    line = "  "
    for w in words:
        if len(line) + len(w) + 1 > 74:
            txt.append(line + "\n", style=GREY)
            line = "  " + w + " "
        else:
            line += w + " "
    if line.strip():
        txt.append(line + "\n", style=GREY)

    txt.append(f"\n  ⚡ Answered in {elapsed:.1f}s\n", style=f"dim {WHITE}")

    border_style = GREEN if is_correct else RED
    title = "✔ CORRECT" if is_correct else "✘ INCORRECT"
    return Panel(txt, title=f"[bold]{title}[/]", border_style=border_style, box=box.ROUNDED)


# ─── Chapter info ──────────────────────────────────────────────────────────────
CHAPTERS = {
    1:  "System and Network Settings",
    2:  "Firewall Policies and NAT",
    3:  "Routing",
    4:  "Firewall Authentication",
    5:  "Fortinet Single Sign-On (FSSO)",
    6:  "Certificate Operations",
    7:  "Antivirus",
    8:  "Web Filtering",
    9:  "IPS and Application Control",
    10: "SSL VPN",
    11: "IPsec VPN",
    12: "SD-WAN Configuration",
    13: "Security Fabric",
    14: "High Availability",
    15: "Diagnostics and Troubleshooting",
}


def chapter_title(num: int) -> str:
    return f"Chapter {num:02d}: {CHAPTERS.get(num, 'Unknown')}"


# ─── Misc helpers ──────────────────────────────────────────────────────────────
def clear():
    console.clear()


def print_logo():
    """Print the animated FortiGate logo."""
    console.print(f"[bold {ORANGE}]{FORTIGATE_LOGO}[/]")
    console.print(Align.center(f"[bold {WHITE}]{STUDY_SUBTITLE}[/]"))
    console.print()


def grade_from_score(correct: int, total: int) -> str:
    if total == 0:
        return "F"
    pct = correct / total
    if pct >= 0.96:
        return "S"
    if pct >= 0.80:
        return "A"
    if pct >= 0.65:
        return "B"
    if pct >= 0.50:
        return "C"
    return "F"


def grade_color(grade: str) -> str:
    return {
        "S": ORANGE,
        "A": GREEN,
        "B": CYAN,
        "C": YELLOW,
        "F": RED,
    }.get(grade, WHITE)


def xp_for_correct(elapsed: float, base: int = 50) -> int:
    """XP for a correct answer, with speed bonus."""
    if elapsed < 5:
        return base + 30
    if elapsed < 10:
        return base + 15
    if elapsed < 20:
        return base + 5
    return base


def horizontal_rule(char: str = "─", color: str = ORANGE):
    console.print(f"[{color}]{char * console.width}[/]")
