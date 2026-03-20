"""Lab Mode – hands-on lab walkthroughs, adapt, verify, challenge, troubleshoot."""
import time
from pathlib import Path
from typing import Optional

import yaml
from rich import box
from rich.columns import Columns
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ai.cache import QuestionCache
from ai.lab_adapter import (
    LAB_NAMES, LAB_DURATION, lab_pdf_exists,
    get_or_parse_lab, adapt_lab, save_adapted_lab_md,
    verify_config, troubleshoot, generate_challenges,
)
from game.progress import PlayerProgress
from game.ui import (
    ORANGE, GREEN, RED, YELLOW, CYAN, WHITE, GREY,
    console, clear, print_logo, getch, blink_prompt, horizontal_rule,
)

SETTINGS_PATH = Path(__file__).parent.parent / "settings.yaml"


# ─── settings.yaml helpers ────────────────────────────────────────────────────
def _load_settings() -> dict:
    if SETTINGS_PATH.exists():
        try:
            data = yaml.safe_load(SETTINGS_PATH.read_text()) or {}
            return data.get("environment", {})
        except Exception:
            pass
    return {}


def _save_settings(env: dict):
    SETTINGS_PATH.write_text(yaml.dump({"environment": env}, default_flow_style=False))


def _settings_wizard() -> dict:
    """Interactive wizard to populate settings.yaml."""
    clear()
    print_logo()
    horizontal_rule()
    console.print(Panel(
        Text(
            "\n  No environment configuration found.\n\n"
            "  Answer a few quick questions about your FortiGate\n"
            "  so lab steps can be adapted to your setup.\n",
            style=WHITE,
        ),
        title=f"[bold {ORANGE}]ENVIRONMENT SETUP[/]",
        border_style=ORANGE, box=box.DOUBLE_EDGE, padding=(0, 2),
    ))
    console.print()

    fields = [
        ("primary_ip",    "Management IP address",       "192.168.1.99"),
        ("wan_interface", "WAN interface name",           "port1"),
        ("lan_interface", "LAN interface name",           "port2"),
        ("lan_subnet",    "LAN subnet (CIDR)",            "192.168.1.0/24"),
        ("model",         "FortiGate model",              "FortiGate-60F"),
        ("firmware",      "Firmware version",             "7.6.0"),
    ]

    env: dict = {}
    for key, label, default in fields:
        console.print(f"  [{ORANGE}]{label}[/] [{GREY}](default: {default})[/]")
        console.print(f"  [{GREY}]> [/]", end="")
        val = input("").strip() or default
        env[key] = val
        console.print()

    _save_settings(env)
    console.print(f"  [{GREEN}]✔ Settings saved to settings.yaml[/]\n")
    time.sleep(1)
    return env


# ─── Lab status helpers ───────────────────────────────────────────────────────
def _lab_status_icon(player: PlayerProgress, lab: int) -> tuple[str, str]:
    """Returns (icon, color) for a lab based on progress."""
    prog = player.get_lab_progress(lab)
    if prog.get("completed"):
        return "✔", GREEN
    if prog.get("steps_done") or prog.get("exercises_done"):
        return "►", YELLOW
    return "·", GREY


# ─── Lab select screen ────────────────────────────────────────────────────────
def _render_lab_select(player: PlayerProgress) -> None:
    clear()
    print_logo()
    horizontal_rule()
    console.print(f"\n  [bold {ORANGE}]LAB MODE[/]  [{GREY}]FortiGate 7.6 – Hands-on Labs[/]\n")

    # PDF availability warning
    if not lab_pdf_exists():
        console.print(Panel(
            f"[{YELLOW}]  Lab guide PDF not found.\n"
            f"  Place[/] [bold {WHITE}]FortiGate_7.6_Administrator_Lab_Guide.pdf[/] [{YELLOW}]in the project root.\n"
            f"  Lab walkthroughs require the PDF; Challenge/Troubleshoot work without it.[/]",
            border_style=YELLOW, box=box.ROUNDED, padding=(0, 1),
        ))
        console.print()

    completed = player.labs_completed()
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 1), expand=False)
    table.add_column("Key", style=f"bold {ORANGE}", width=4)
    table.add_column("Status", width=3)
    table.add_column("Lab", style=WHITE, width=38)
    table.add_column("Duration", style=GREY, width=10)
    table.add_column("Done", style=GREY, width=6)

    for n in range(1, 16):
        icon, color = _lab_status_icon(player, n)
        prog = player.get_lab_progress(n)
        steps_n = len(prog.get("steps_done", []))
        ex_n = len(prog.get("exercises_done", []))
        done_str = f"{steps_n}s/{ex_n}ex" if (steps_n or ex_n) else ""
        table.add_row(
            f"[{n}]",
            f"[{color}]{icon}[/]",
            LAB_NAMES.get(n, f"Lab {n}"),
            f"~{LAB_DURATION.get(n, 30)}m",
            done_str,
        )

    console.print(table)
    console.print()
    console.print(
        f"  [{GREY}]Completed: [{GREEN}]{len(completed)}/15[/]   "
        f"[{GREY}]Enter lab number (1-15) or [{ORANGE}][Q][/] [{GREY}]to return: [/]",
        end="",
    )


def _select_lab(player: PlayerProgress) -> Optional[int]:
    _render_lab_select(player)
    line = input("").strip().upper()
    if line in ("Q", ""):
        return None
    try:
        n = int(line)
        if 1 <= n <= 15:
            return n
    except ValueError:
        pass
    console.print(f"  [{RED}]Invalid choice.[/]")
    time.sleep(0.8)
    return None


# ─── Lab sub-menu ─────────────────────────────────────────────────────────────
def _render_lab_menu(lab: int, player: PlayerProgress) -> None:
    clear()
    prog = player.get_lab_progress(lab)
    pct_steps = len(prog.get("steps_done", []))
    ex_done = len(prog.get("exercises_done", []))
    completed = prog.get("completed", False)

    status_line = (
        f"[{GREEN}]COMPLETED[/]" if completed
        else f"[{YELLOW}]{pct_steps} steps / {ex_done} exercises done[/]"
        if (pct_steps or ex_done)
        else f"[{GREY}]Not started[/]"
    )

    console.print(Panel(
        Text(""),
        title=f"[bold {ORANGE}]Lab {lab:02d} – {LAB_NAMES.get(lab, '')}[/]",
        subtitle=status_line,
        border_style=ORANGE, box=box.DOUBLE_EDGE,
    ))
    console.print()

    if not lab_pdf_exists():
        console.print(f"  [{YELLOW}]Note: PDF not found — [O] and [A] require the lab guide PDF.[/]\n")

    console.print(f"  [{ORANGE}][O][/]  [{WHITE}]Official Walkthrough[/]  [{GREY}]Step-by-step from the lab guide[/]")
    console.print(f"  [{ORANGE}][A][/]  [{WHITE}]Adapted for My Setup[/]  [{GREY}]Rewritten for your environment[/]")
    console.print(f"  [{ORANGE}][C][/]  [{WHITE}]Challenge Tasks[/]       [{GREY}]3 go-beyond challenges (AI-generated)[/]")
    console.print(f"  [{ORANGE}][V][/]  [{WHITE}]Verify My Config[/]      [{GREY}]Paste CLI output for AI review[/]")
    console.print(f"  [{ORANGE}][T][/]  [{WHITE}]Troubleshoot[/]          [{GREY}]Describe a problem, get guided help[/]")
    console.print(f"  [{ORANGE}][M][/]  [{WHITE}]Mark Lab Complete[/]     [{GREY}]Award completion XP[/]")
    console.print(f"  [{ORANGE}][Q][/]  [{WHITE}]Back[/]")
    console.print()
    console.print(f"  [{GREY}]Choice:[/] ", end="")


# ─── Official Walkthrough ─────────────────────────────────────────────────────
def _render_step(step: dict, lab: int, ex_title: str, step_num: int, total: int) -> None:
    stype = step.get("type", "")
    content = step.get("content", "")
    sid = step.get("id", step_num)
    done_marker = f"[{GREEN}]✔[/]" if step.get("_done") else f"[{GREY}]○[/]"

    # Header
    type_colors = {"gui": CYAN, "cli": GREEN, "verify": YELLOW, "note": ORANGE, "table": WHITE}
    type_color = type_colors.get(stype, WHITE)
    type_label = stype.upper() if stype else "INFO"

    console.print(f"\n  {done_marker} [{GREY}]Step {sid}/{total}[/]  [bold {type_color}][{type_label}][/]")

    if step.get("callout"):
        console.print(Panel(
            f"[bold {YELLOW}]{content}[/]",
            title=f"[bold {ORANGE}]{step.get('note', 'Note')}[/]",
            border_style=YELLOW, box=box.ROUNDED, padding=(0, 2),
        ))
    elif stype == "gui":
        nav = step.get("nav", "")
        if nav:
            console.print(f"  [{GREY}]Navigate to:[/] [bold {CYAN}]{nav}[/]")
        console.print(f"  {content}")
    elif stype == "cli":
        console.print(f"  {content}")
        code = step.get("code")
        if code:
            console.print(Panel(
                f"[bold {GREEN}]{code}[/]",
                border_style=GREEN, box=box.ROUNDED, padding=(0, 2),
            ))
    elif stype == "verify":
        console.print(f"  [{YELLOW}]Verify:[/] {content}")
        code = step.get("code")
        if code:
            console.print(Panel(
                f"[bold {GREEN}]{code}[/]",
                border_style=YELLOW, box=box.ROUNDED, padding=(0, 2),
            ))
    elif stype == "table":
        console.print(f"  {content}")
        code = step.get("code")
        if code:
            tbl = Table(box=box.SIMPLE, show_header=True, padding=(0, 2))
            tbl.add_column("Field", style=f"bold {CYAN}")
            tbl.add_column("Value", style=WHITE)
            for row in code.splitlines():
                parts = row.split("\t", 1)
                if len(parts) == 2:
                    tbl.add_row(parts[0], parts[1])
                elif parts[0]:
                    tbl.add_row(parts[0], "")
            console.print(tbl)
    else:
        console.print(f"  {content}")
        code = step.get("code")
        if code:
            console.print(Panel(f"[bold {WHITE}]{code}[/]", border_style=GREY, box=box.ROUNDED, padding=(0, 2)))

    note = step.get("note") if not step.get("callout") else None
    if note:
        console.print(f"  [{YELLOW}]Note:[/] [{GREY}]{note}[/]")


def run_official_walkthrough(lab: int, player: PlayerProgress, cache: QuestionCache):
    clear()
    print_logo()
    horizontal_rule()
    console.print(f"\n  [{CYAN}]Loading Lab {lab:02d} – {LAB_NAMES.get(lab, '')}...[/]")

    if not lab_pdf_exists():
        console.print(f"\n  [{RED}]Lab guide PDF not found.[/]")
        console.print(f"  [{GREY}]Place FortiGate_7.6_Administrator_Lab_Guide.pdf in the project root.[/]")
        blink_prompt()
        return

    try:
        lab_data = get_or_parse_lab(lab, cache)
    except Exception as e:
        console.print(f"\n  [{RED}]Error loading lab: {e}[/]")
        blink_prompt()
        return

    exercises = lab_data.get("exercises", [])
    prog = player.get_lab_progress(lab)
    steps_done_set = set(prog.get("steps_done", []))

    console.print(f"  [{GREEN}]✔ Lab loaded.[/]")
    time.sleep(0.5)

    # Walk through exercises
    for ex in exercises:
        ex_id = ex.get("id", "")
        ex_title = ex.get("title", "")
        steps = ex.get("steps", [])
        total_steps = len(steps)

        clear()
        console.print(Panel(
            f"[bold {WHITE}]{ex_title}[/]",
            title=f"[bold {ORANGE}]Lab {lab:02d} – Exercise[/]",
            border_style=ORANGE, box=box.DOUBLE_EDGE,
        ))
        console.print()
        console.print(f"  [{GREY}]Press [bold {WHITE}]ENTER[/] to tick each step, [{ORANGE}][S][/] to skip, [{ORANGE}][Q][/] to save & exit.[/]\n")
        time.sleep(0.5)

        exit_lab = False
        for idx, step in enumerate(steps):
            sid = step.get("id", idx + 1)
            step["_done"] = sid in steps_done_set

            _render_step(step, lab, ex_title, idx + 1, total_steps)

            if step["_done"]:
                console.print(f"  [{GREEN}](already done — press Enter to continue)[/]", end=" ")
            else:
                console.print(f"\n  [{GREY}]ENTER = done  S = skip  Q = exit:[/] ", end="")

            key = getch()
            if key.lower() == "q":
                exit_lab = True
                break
            elif key.lower() == "s":
                console.print(f"[{YELLOW}]skipped[/]")
                continue
            else:
                # Mark done
                if sid not in steps_done_set:
                    xp = player.mark_lab_step(lab, sid)
                    steps_done_set.add(sid)
                    step["_done"] = True
                    if xp > 0:
                        console.print(f"[{GREEN}]+{xp} XP[/]")
                else:
                    console.print()

        if exit_lab:
            break

        # Mark exercise done
        xp = player.mark_lab_exercise(lab, ex_id)
        new_achv = player.check_achievements()
        player.save()

        if xp > 0:
            console.print(f"\n  [{GREEN}]✔ Exercise complete! +{xp} XP[/]")
        for achv_key in new_achv:
            from game.progress import ACHIEVEMENTS
            info = ACHIEVEMENTS.get(achv_key, {})
            console.print(f"  [{ORANGE}]{info.get('icon','★')}  Achievement unlocked: {info.get('name', '')}[/]")

        # Ask if all exercises done → offer to mark lab complete
        if not lab_data.get("exercises") or ex is exercises[-1]:
            break

        console.print(f"\n  [{ORANGE}][N][/] Next exercise  [{ORANGE}][Q][/] Exit: ", end="")
        if getch().lower() == "q":
            break

    # After all exercises, offer lab completion
    player.save()
    lab_prog = player.get_lab_progress(lab)
    if not lab_prog.get("completed"):
        console.print(f"\n  [{ORANGE}]Mark Lab {lab:02d} as complete and claim XP? [Y/N]:[/] ", end="")
        key = getch().upper()
        console.print(f"[bold {CYAN}]{key}[/]")
        if key == "Y":
            xp = player.mark_lab_complete(lab)
            new_achv = player.check_achievements()
            player.save()
            console.print(f"  [{GREEN}]✔ Lab complete! +{xp} XP[/]")
            for achv_key in new_achv:
                from game.progress import ACHIEVEMENTS
                info = ACHIEVEMENTS.get(achv_key, {})
                console.print(f"  [{ORANGE}]{info.get('icon','★')}  Achievement: {info.get('name', '')}[/]")

    console.print()
    blink_prompt("  Press any key to return to Lab menu...")


# ─── Adapted Walkthrough ──────────────────────────────────────────────────────
def run_adapted_lab(lab: int, player: PlayerProgress, cache: QuestionCache):
    clear()
    print_logo()
    horizontal_rule()

    env = _load_settings()
    if not env:
        env = _settings_wizard()

    if not lab_pdf_exists():
        console.print(f"\n  [{RED}]Lab guide PDF not found.[/]")
        blink_prompt()
        return

    console.print(f"\n  [{CYAN}]Adapting Lab {lab:02d} for your environment...[/]")
    console.print(f"  [{GREY}]IP: {env.get('primary_ip')}  Model: {env.get('model')}  FW: {env.get('firmware')}[/]\n")

    try:
        lab_data = get_or_parse_lab(lab, cache)
    except Exception as e:
        console.print(f"  [{RED}]Error loading lab: {e}[/]")
        blink_prompt()
        return

    console.print(f"  [{ORANGE}]Calling Claude to adapt steps...[/]")
    try:
        adapted = adapt_lab(lab_data, env)
        out_path = save_adapted_lab_md(lab, adapted, env)
        console.print(f"  [{GREEN}]✔ Adapted lab saved to {out_path}[/]\n")
    except Exception as e:
        console.print(f"  [{RED}]Adaptation error: {e}[/]")
        blink_prompt()
        return

    # Show adapted prerequisites
    prereqs = adapted.get("prerequisites_adapted", [])
    if prereqs:
        console.print(Panel(
            "\n".join(f"  • {p}" for p in prereqs),
            title=f"[bold {ORANGE}]Prerequisites for Your Setup[/]",
            border_style=ORANGE, box=box.ROUNDED,
        ))
        console.print()

    # Walk through adapted exercises (same UI as official)
    exercises = adapted.get("exercises", [])
    prog = player.get_lab_progress(lab)
    steps_done_set = set(prog.get("steps_done", []))

    for ex in exercises:
        ex_id = ex.get("id", "")
        ex_title = ex.get("title", "")
        steps = ex.get("steps", [])
        total_steps = len(steps)

        clear()
        console.print(Panel(
            f"[bold {WHITE}]{ex_title}[/]",
            title=f"[bold {CYAN}]Lab {lab:02d} – Adapted Exercise[/]",
            border_style=CYAN, box=box.DOUBLE_EDGE,
        ))
        console.print()
        console.print(f"  [{GREY}]Press ENTER to tick each step, [S] to skip, [Q] to exit.[/]\n")

        exit_lab = False
        for idx, step in enumerate(steps):
            sid = step.get("id", idx + 1)
            step["_done"] = sid in steps_done_set
            _render_step(step, lab, ex_title, idx + 1, total_steps)

            console.print(f"\n  [{GREY}]ENTER = done  S = skip  Q = exit:[/] ", end="")
            key = getch()
            if key.lower() == "q":
                exit_lab = True
                break
            elif key.lower() == "s":
                console.print(f"[{YELLOW}]skipped[/]")
                continue
            else:
                if sid not in steps_done_set:
                    xp = player.mark_lab_step(lab, sid)
                    steps_done_set.add(sid)
                    if xp > 0:
                        console.print(f"[{GREEN}]+{xp} XP[/]")
                else:
                    console.print()

        if exit_lab:
            break

        xp = player.mark_lab_exercise(lab, ex_id)
        player.save()
        if xp > 0:
            console.print(f"\n  [{GREEN}]✔ Exercise complete! +{xp} XP[/]")

        if ex is not exercises[-1]:
            console.print(f"\n  [{ORANGE}][N][/] Next  [{ORANGE}][Q][/] Exit: ", end="")
            if getch().lower() == "q":
                break

    player.save()
    lab_prog = player.get_lab_progress(lab)
    if not lab_prog.get("completed"):
        console.print(f"\n  [{ORANGE}]Mark Lab {lab:02d} as complete? [Y/N]:[/] ", end="")
        if getch().upper() == "Y":
            xp = player.mark_lab_complete(lab)
            new_achv = player.check_achievements()
            player.save()
            console.print(f"\n  [{GREEN}]✔ Lab complete! +{xp} XP[/]")
            for achv_key in new_achv:
                from game.progress import ACHIEVEMENTS
                info = ACHIEVEMENTS.get(achv_key, {})
                console.print(f"  [{ORANGE}]{info.get('icon','★')}  Achievement: {info.get('name', '')}[/]")

    console.print()
    blink_prompt("  Press any key to return...")


# ─── Challenge Tasks ──────────────────────────────────────────────────────────
def run_challenges(lab: int, player: PlayerProgress, cache: QuestionCache):
    clear()
    print_logo()
    horizontal_rule()
    console.print(f"\n  [bold {ORANGE}]Lab {lab:02d} – Challenge Tasks[/]\n")

    if not lab_pdf_exists():
        console.print(f"  [{YELLOW}]Note: PDF not found — generating challenges from lab metadata only.[/]\n")

    try:
        # Try to load lab data (for context); fall back to minimal dict if PDF missing
        if lab_pdf_exists():
            lab_data = get_or_parse_lab(lab, cache)
        else:
            lab_data = {
                "lab": lab,
                "title": LAB_NAMES.get(lab, f"Lab {lab}"),
                "objectives": [],
                "exercises": [],
            }
    except Exception as e:
        console.print(f"  [{YELLOW}]Could not load lab data ({e}) — generating generic challenges.[/]\n")
        lab_data = {"lab": lab, "title": LAB_NAMES.get(lab, f"Lab {lab}"), "objectives": [], "exercises": []}

    console.print(f"  [{CYAN}]Generating 3 challenge tasks via Claude...[/]\n")
    try:
        challenges = generate_challenges(lab, lab_data)
    except Exception as e:
        console.print(f"  [{RED}]Error generating challenges: {e}[/]")
        blink_prompt()
        return

    if not challenges:
        console.print(f"  [{RED}]No challenges returned. Check API status.[/]")
        blink_prompt()
        return

    diff_colors = {"easy": GREEN, "medium": YELLOW, "hard": RED}

    for c in challenges:
        cid = c.get("id", "?")
        title = c.get("title", "")
        desc = c.get("description", "")
        hint = c.get("hint", "")
        diff = c.get("difficulty", "medium")
        dc = diff_colors.get(diff, WHITE)

        console.print(Panel(
            f"[{WHITE}]{desc}[/]\n\n[{GREY}]Hint: [{CYAN}]{hint}[/][/]",
            title=f"[bold {ORANGE}]Challenge {cid}: {title}[/]  [bold {dc}][{diff.upper()}][/]",
            border_style=ORANGE, box=box.ROUNDED, padding=(0, 2),
        ))
        console.print()

    # Self-assessment
    console.print(f"  [{ORANGE}]How many challenges did you complete? [0/1/2/3]:[/] ", end="")
    key = getch()
    console.print(f"[bold {CYAN}]{key}[/]")

    try:
        passed = int(key)
        passed = min(max(passed, 0), 3)
    except ValueError:
        passed = 0

    total_xp = 0
    for _ in range(passed):
        total_xp += player.mark_lab_challenge(lab)

    new_achv = player.check_achievements()
    player.save()

    if total_xp > 0:
        console.print(f"  [{GREEN}]✔ {passed} challenge(s) completed! +{total_xp} XP[/]")
    for achv_key in new_achv:
        from game.progress import ACHIEVEMENTS
        info = ACHIEVEMENTS.get(achv_key, {})
        console.print(f"  [{ORANGE}]{info.get('icon','★')}  Achievement: {info.get('name', '')}[/]")

    console.print()
    blink_prompt("  Press any key to return...")


# ─── Verify Config ────────────────────────────────────────────────────────────
def run_verify(lab: int, player: PlayerProgress, cache: QuestionCache):
    clear()
    print_logo()
    horizontal_rule()
    console.print(f"\n  [bold {ORANGE}]Lab {lab:02d} – Verify My Config[/]\n")
    console.print(f"  [{WHITE}]Paste your CLI output below.[/]")
    console.print(f"  [{GREY}]Type END on a blank line when done.[/]\n")

    # Select exercise context
    exercise_title = f"Lab {lab:02d} General"
    step_content = "Verify configuration"

    if lab_pdf_exists():
        try:
            lab_data = get_or_parse_lab(lab, cache)
            exercises = lab_data.get("exercises", [])
            if exercises:
                console.print(f"  [{CYAN}]Select exercise context (or Enter to skip):[/]")
                for i, ex in enumerate(exercises[:8], 1):
                    console.print(f"  [{ORANGE}][{i}][/] {ex.get('title', '')}")
                console.print(f"\n  [{GREY}]Choice (or Enter to skip):[/] ", end="")
                choice = input("").strip()
                if choice.isdigit():
                    idx = int(choice) - 1
                    if 0 <= idx < len(exercises):
                        exercise_title = exercises[idx].get("title", exercise_title)
                        steps = exercises[idx].get("steps", [])
                        if steps:
                            step_content = steps[0].get("content", step_content)
        except Exception:
            pass

    console.print()
    console.print(f"  [{GREY}]Context: [{WHITE}]{exercise_title}[/][/]\n")
    console.print(f"  [{ORANGE}]Paste CLI output (END to finish):[/]\n")

    lines = []
    while True:
        try:
            line = input("")
        except (KeyboardInterrupt, EOFError):
            break
        if line.strip().upper() == "END":
            break
        lines.append(line)

    pasted = "\n".join(lines)
    if not pasted.strip():
        console.print(f"  [{YELLOW}]No output pasted.[/]")
        blink_prompt()
        return

    console.print(f"\n  [{CYAN}]Sending to Claude for analysis...[/]")
    try:
        result = verify_config(lab, exercise_title, step_content, pasted)
    except Exception as e:
        console.print(f"  [{RED}]Error: {e}[/]")
        blink_prompt()
        return

    overall = result.get("overall", "unknown")
    overall_colors = {"pass": GREEN, "fail": RED, "partial": YELLOW}
    oc = overall_colors.get(overall, GREY)

    console.print()
    console.print(Panel(
        f"[bold {oc}]{overall.upper()}[/]",
        title=f"[bold {ORANGE}]Overall Result[/]",
        border_style=oc, box=box.ROUNDED,
    ))
    console.print()

    # Checks table
    checks = result.get("checks", [])
    if checks:
        tbl = Table(box=box.SIMPLE, show_header=True, padding=(0, 1))
        tbl.add_column("Status", style=WHITE, width=8)
        tbl.add_column("Check", style=WHITE)
        tbl.add_column("Detail", style=GREY)
        for chk in checks:
            status = chk.get("status", "?")
            sc = GREEN if status == "pass" else (RED if status == "fail" else YELLOW)
            tbl.add_row(
                f"[bold {sc}]{status.upper()}[/]",
                chk.get("item", ""),
                chk.get("detail", ""),
            )
        console.print(tbl)
        console.print()

    # Summary
    summary = result.get("summary", "")
    if summary:
        console.print(Panel(
            f"[{WHITE}]{summary}[/]",
            title=f"[bold {ORANGE}]Summary[/]",
            border_style=ORANGE, box=box.ROUNDED, padding=(0, 2),
        ))

    # Fix commands
    fix_cmds = result.get("fix_commands", [])
    if fix_cmds:
        console.print()
        console.print(Panel(
            "\n".join(fix_cmds),
            title=f"[bold {GREEN}]Suggested Fix Commands[/]",
            border_style=GREEN, box=box.ROUNDED, padding=(0, 2),
        ))

    console.print()
    blink_prompt("  Press any key to return...")


# ─── Troubleshoot ─────────────────────────────────────────────────────────────
def run_troubleshoot(lab: int, player: PlayerProgress, cache: QuestionCache):
    clear()
    print_logo()
    horizontal_rule()
    console.print(f"\n  [bold {ORANGE}]Lab {lab:02d} – Troubleshoot[/]\n")
    console.print(f"  [{WHITE}]Describe your problem and Claude will guide you through diagnosis.[/]")
    console.print(f"  [{GREY}]Max 5 turns. Type 'exit' or press Ctrl+C to stop.\n[/]")

    exercise_title = f"Lab {lab:02d} General"

    # Optional exercise context
    if lab_pdf_exists():
        try:
            lab_data = get_or_parse_lab(lab, cache)
            exercises = lab_data.get("exercises", [])
            if exercises:
                console.print(f"  [{CYAN}]Which exercise? (Enter to skip):[/]")
                for i, ex in enumerate(exercises[:8], 1):
                    console.print(f"  [{ORANGE}][{i}][/] {ex.get('title', '')}")
                console.print(f"\n  [{GREY}]Choice:[/] ", end="")
                choice = input("").strip()
                if choice.isdigit():
                    idx = int(choice) - 1
                    if 0 <= idx < len(exercises):
                        exercise_title = exercises[idx].get("title", exercise_title)
        except Exception:
            pass
    else:
        lab_data = {}

    console.print(f"\n  [{GREY}]Context: [{WHITE}]{exercise_title}[/][/]\n")

    history = []
    max_turns = 5

    for turn in range(1, max_turns + 1):
        console.print(f"  [{ORANGE}][You – Turn {turn}/{max_turns}]:[/]")
        console.print(f"  [{GREY}]> [/]", end="")
        try:
            problem = input("").strip()
        except (KeyboardInterrupt, EOFError):
            break

        if not problem or problem.lower() in ("exit", "quit", "q"):
            break

        history.append({"role": "user", "content": problem})

        console.print(f"\n  [{CYAN}]Claude is thinking...[/]")
        try:
            response = troubleshoot(lab, exercise_title, problem, history[:-1])
        except Exception as e:
            console.print(f"  [{RED}]Error: {e}[/]")
            break

        history.append({"role": "assistant", "content": response})

        console.print()
        console.print(Panel(
            f"[{WHITE}]{response}[/]",
            title=f"[bold {ORANGE}]FortiGate Expert – Turn {turn}[/]",
            border_style=ORANGE, box=box.ROUNDED, padding=(0, 2),
        ))
        console.print()

        if turn < max_turns:
            console.print(f"  [{GREY}]Continue? ([{ORANGE}]N[/] to stop, Enter to continue):[/] ", end="")
            key = getch()
            console.print()
            if key.lower() == "n":
                break
        else:
            console.print(f"  [{YELLOW}]Maximum turns reached.[/]")

    console.print()
    blink_prompt("  Press any key to return...")


# ─── Mark lab complete manually ────────────────────────────────────────────────
def run_mark_complete(lab: int, player: PlayerProgress):
    prog = player.get_lab_progress(lab)
    if prog.get("completed"):
        console.print(f"\n  [{YELLOW}]Lab {lab:02d} is already marked complete.[/]")
        time.sleep(1.2)
        return

    xp = player.mark_lab_complete(lab)
    new_achv = player.check_achievements()
    player.save()

    console.print(f"\n  [{GREEN}]✔ Lab {lab:02d} marked complete! +{xp} XP[/]")
    for achv_key in new_achv:
        from game.progress import ACHIEVEMENTS
        info = ACHIEVEMENTS.get(achv_key, {})
        console.print(f"  [{ORANGE}]{info.get('icon','★')}  Achievement: {info.get('name', '')}[/]")
    time.sleep(1.5)


# ─── Lab mode entry point ─────────────────────────────────────────────────────
def run_lab_mode(player: PlayerProgress, cache: QuestionCache):
    while True:
        lab = _select_lab(player)
        if lab is None:
            return

        while True:
            _render_lab_menu(lab, player)
            key = getch().upper()
            console.print(f"[bold {CYAN}]{key}[/]")
            console.print()

            if key == "O":
                run_official_walkthrough(lab, player, cache)
            elif key == "A":
                run_adapted_lab(lab, player, cache)
            elif key == "C":
                run_challenges(lab, player, cache)
            elif key == "V":
                run_verify(lab, player, cache)
            elif key == "T":
                run_troubleshoot(lab, player, cache)
            elif key == "M":
                run_mark_complete(lab, player)
            elif key in ("Q", "\x03", "\x04"):
                break

            # Reload player after each sub-mode
            player = PlayerProgress.load()
