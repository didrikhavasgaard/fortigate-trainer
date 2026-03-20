"""Scenario Mode – multi-step troubleshooting challenges."""
import random
import time
from typing import List, Optional

from rich.align import Align
from rich.panel import Panel
from rich.text import Text
from rich import box

from .ui import (
    ORANGE, GREEN, RED, YELLOW, CYAN, WHITE, GREY,
    console, clear, print_logo, getch,
    blink_prompt, animated_wipe, horizontal_rule, spinner_task,
)
from .progress import PlayerProgress


# ─── Render helpers ────────────────────────────────────────────────────────────
def _render_scenario_header(title: str, difficulty: str, step: int, total_steps: int) -> Panel:
    diff_color = {
        "easy":   GREEN,
        "medium": YELLOW,
        "hard":   RED,
    }.get(difficulty.lower(), CYAN)

    txt = Text()
    txt.append(f"\n  {title}\n", style=f"bold {ORANGE}")
    txt.append(f"  Difficulty: ", style=GREY)
    txt.append(f"{difficulty.upper()}", style=f"bold {diff_color}")
    txt.append(f"   Step {step}/{total_steps}\n", style=f"bold {CYAN}")
    return Panel(txt, border_style=ORANGE, box=box.DOUBLE_EDGE, padding=(0, 1))


def _render_situation(description: str, situation: str) -> Panel:
    txt = Text()
    txt.append("\n  SCENARIO\n\n", style=f"bold {CYAN}")

    # Word-wrap description
    words = description.split()
    line = "  "
    for w in words:
        if len(line) + len(w) + 1 > 74:
            txt.append(line + "\n", style=WHITE)
            line = "  " + w + " "
        else:
            line += w + " "
    if line.strip():
        txt.append(line + "\n", style=WHITE)

    txt.append("\n  CURRENT SITUATION\n\n", style=f"bold {YELLOW}")
    words = situation.split()
    line = "  "
    for w in words:
        if len(line) + len(w) + 1 > 74:
            txt.append(line + "\n", style=WHITE)
            line = "  " + w + " "
        else:
            line += w + " "
    if line.strip():
        txt.append(line + "\n", style=WHITE)

    txt.append("\n  What do you do next?\n", style=f"bold {ORANGE}")
    return Panel(txt, border_style=CYAN, box=box.ROUNDED, padding=(0, 1))


def _render_choices(choices: List[dict]) -> Panel:
    txt = Text()
    txt.append("\n", style="")
    labels = ["A", "B", "C", "D"]
    for i, choice in enumerate(choices[:4]):
        label = labels[i]
        txt.append(f"  [{label}] ", style=f"bold {CYAN}")
        txt.append(f"{choice.get('cmd', '')}\n", style=WHITE)
    txt.append("\n")
    return Panel(txt, title=f"[bold {ORANGE}]CHOOSE YOUR ACTION[/]", border_style=ORANGE, box=box.ROUNDED)


def _render_feedback(choice: dict) -> Panel:
    is_correct = choice.get("is_correct", False)
    feedback = choice.get("feedback", "")
    color = GREEN if is_correct else RED
    icon = "✔" if is_correct else "✘"
    label = "CORRECT" if is_correct else "WRONG"

    txt = Text()
    txt.append(f"\n  {icon}  {label}\n\n", style=f"bold {color}")

    words = feedback.split()
    line = "  "
    for w in words:
        if len(line) + len(w) + 1 > 74:
            txt.append(line + "\n", style=GREY)
            line = "  " + w + " "
        else:
            line += w + " "
    if line.strip():
        txt.append(line + "\n", style=GREY)
    txt.append("\n")

    return Panel(txt, title=f"[bold {color}]{icon} {label}[/]", border_style=color, box=box.ROUNDED)


# ─── Run a single scenario ─────────────────────────────────────────────────────
def _run_single_scenario(scenario: dict) -> tuple:
    """Run one scenario. Returns (steps_correct, total_steps)."""
    title = scenario.get("title", "Troubleshooting Scenario")
    description = scenario.get("description", "")
    difficulty = scenario.get("difficulty", "medium")
    steps = scenario.get("steps", [])
    resolution = scenario.get("resolution", "")

    steps_correct = 0

    for step_idx, step in enumerate(steps):
        situation = step.get("situation", "What do you do?")
        choices = step.get("choices", [])

        if not choices:
            continue

        # Shuffle choices but remember correct answer
        indexed = list(enumerate(choices))
        random.shuffle(indexed)
        shuffled = [c for _, c in indexed]

        clear()
        console.print(_render_scenario_header(title, difficulty, step_idx + 1, len(steps)))
        console.print(_render_situation(description if step_idx == 0 else "", situation))
        console.print(_render_choices(shuffled))

        # Input
        console.print(f"  [{GREY}]Enter your choice (A/B/C/D):[/] ", end="")
        while True:
            key = getch().upper()
            if key in ("A", "B", "C", "D"):
                break
            if key in ("\x03", "\x04", "Q"):
                return steps_correct, step_idx

        labels = ["A", "B", "C", "D"]
        chosen_idx = labels.index(key)
        chosen = shuffled[chosen_idx]

        console.print(f"[bold {CYAN}]{key}[/]")
        console.print()
        console.print(_render_feedback(chosen))

        if chosen.get("is_correct", False):
            steps_correct += 1
            console.bell()
        time.sleep(0.4)
        blink_prompt("  Press any key for next step...")

    # Show resolution
    clear()
    if resolution:
        txt = Text()
        txt.append("\n  SCENARIO COMPLETE\n\n", style=f"bold {GREEN}")
        txt.append("  Resolution:\n\n", style=f"bold {YELLOW}")
        words = resolution.split()
        line = "  "
        for w in words:
            if len(line) + len(w) + 1 > 74:
                txt.append(line + "\n", style=WHITE)
                line = "  " + w + " "
            else:
                line += w + " "
        if line.strip():
            txt.append(line + "\n", style=WHITE)

        score_pct = int(steps_correct / max(len(steps), 1) * 100)
        txt.append(f"\n  You solved {steps_correct}/{len(steps)} steps correctly ({score_pct}%)\n", style=CYAN)
        console.print(Panel(txt, border_style=GREEN, box=box.DOUBLE_EDGE, padding=(0, 2)))
        blink_prompt()

    return steps_correct, len(steps)


# ─── Scenario select menu ─────────────────────────────────────────────────────
def run_scenario_mode(player: PlayerProgress, cache):
    from ai.generator import get_or_generate_scenarios

    clear()
    print_logo()
    horizontal_rule()

    spinner_task("Loading scenario data...", 0.6)
    try:
        scenarios = get_or_generate_scenarios(cache)
    except Exception as e:
        console.print(f"[bold {RED}]Error loading scenarios: {e}[/]")
        blink_prompt()
        return

    if not scenarios:
        console.print(f"[bold {RED}]No scenarios available.[/]")
        blink_prompt()
        return

    # Menu
    while True:
        clear()
        print_logo()
        horizontal_rule()

        console.print(Panel(
            Text(
                f"\n  SCENARIO MODE\n\n"
                f"  Practice real-world FortiGate troubleshooting.\n"
                f"  Each scenario requires you to diagnose and resolve\n"
                f"  network issues using FortiOS CLI commands.\n\n"
                f"  Scenarios available: {len(scenarios)}\n"
                f"  Completed: {player.scenario_completed}\n",
                style=WHITE,
                justify="left",
            ),
            title=f"[bold {ORANGE}]SCENARIO BRIEFING[/]",
            border_style=ORANGE,
            box=box.DOUBLE_EDGE,
            padding=(0, 2),
        ))

        console.print()
        console.print(f"  [{ORANGE}][1][/] [{WHITE}]Random scenario[/]")
        console.print(f"  [{ORANGE}][2][/] [{WHITE}]Choose scenario[/]")
        console.print(f"  [{ORANGE}][0][/] [{WHITE}]Back to main menu[/]")
        console.print()
        console.print(f"  [{GREY}]Enter choice:[/] ", end="")

        key = getch()
        console.print(f"[bold {CYAN}]{key}[/]")

        if key == "0":
            break
        elif key == "1":
            scenario = random.choice(scenarios)
            animated_wipe(0.3)
            correct, total = _run_single_scenario(scenario)
            xp = correct * 40
            player.add_xp(xp)
            player.scenario_completed += 1
            player.check_achievements()
            player.save()
            console.print(f"  [{GREEN}]+{xp} XP earned![/]")
            time.sleep(1.2)
        elif key == "2":
            clear()
            print_logo()
            for i, s in enumerate(scenarios, 1):
                diff = s.get("difficulty", "medium")
                diff_color = {"easy": GREEN, "medium": YELLOW, "hard": RED}.get(diff, CYAN)
                console.print(
                    f"  [{ORANGE}]{i}[/] [{WHITE}]{s.get('title','Scenario')}[/]  "
                    f"[{diff_color}]({diff})[/]"
                )
            console.print(f"\n  [{GREY}]Enter number (or 0 to cancel):[/] ", end="")
            try:
                choice = int(input("").strip())
                if 1 <= choice <= len(scenarios):
                    scenario = scenarios[choice - 1]
                    animated_wipe(0.3)
                    correct, total = _run_single_scenario(scenario)
                    xp = correct * 40
                    player.add_xp(xp)
                    player.scenario_completed += 1
                    player.check_achievements()
                    player.save()
                    console.print(f"  [{GREEN}]+{xp} XP earned![/]")
                    time.sleep(1.2)
            except (ValueError, EOFError):
                pass
