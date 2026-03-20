"""Mission Mode – chapter-by-chapter campaign with XP and grading."""
import random
import time
from typing import List, Optional

from rich.align import Align
from rich.columns import Columns
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TextColumn
from rich.table import Table
from rich.text import Text
from rich import box

from .ui import (
    ORANGE, GREEN, RED, YELLOW, CYAN, WHITE, GREY, BLUE,
    CHAPTERS, chapter_title, console, clear, print_logo,
    render_question, render_answer_result, grade_from_score,
    grade_color, GRADE_ART, xp_for_correct, getch,
    blink_prompt, animated_wipe, horizontal_rule, spinner_task,
)
from .progress import PlayerProgress


QUESTIONS_PER_MISSION = 5


# ─── Mission briefing ──────────────────────────────────────────────────────────
def show_mission_briefing(chapter: int, player: PlayerProgress):
    clear()
    print_logo()

    briefings = {
        1:  ["Configure factory reset and initial setup",
             "Understand management interface defaults (192.168.1.99)",
             "Navigate the FortiOS GUI and CLI",
             "Configure administrative accounts and access profiles"],
        2:  ["Create and order firewall policies (top-to-bottom matching)",
             "Configure SNAT and DNAT using VIPs",
             "Understand the implicit deny rule",
             "Apply security profiles to policies"],
        3:  ["Configure static and dynamic routing",
             "Understand ECMP load-balancing algorithms",
             "Configure policy-based routing",
             "Monitor routing table and OSPF/BGP neighbors"],
        4:  ["Integrate LDAP and RADIUS authentication servers",
             "Configure captive portals and identity-based policies",
             "Understand authentication timeouts and re-auth",
             "Configure two-factor authentication"],
        5:  ["Deploy FSSO DC Agent vs Collector Agent",
             "Configure FSSO polling mode",
             "Integrate FSSO with firewall policies",
             "Troubleshoot FSSO authentication failures"],
        6:  ["Manage CA and local certificates",
             "Configure SSL/TLS certificate inspection",
             "Understand full inspection vs certificate inspection",
             "Troubleshoot certificate errors"],
        7:  ["Configure proxy-based vs flow-based antivirus",
             "Understand FortiGuard antivirus updates",
             "Configure antivirus profiles and overrides",
             "Interpret antivirus log entries"],
        8:  ["Configure FortiGuard web filter categories",
             "Set up web filter profiles and quotas",
             "Configure DNS filtering",
             "Apply safe search enforcement"],
        9:  ["Configure IPS signatures and anomalies",
             "Set up application control profiles",
             "Understand IPS sensor actions",
             "Tune IPS to reduce false positives"],
        10: ["Configure SSL VPN web mode and tunnel mode",
             "Set up split tunneling for SSL VPN",
             "Configure SSL VPN portals and realms",
             "Troubleshoot SSL VPN connectivity"],
        11: ["Configure IPsec IKEv1 and IKEv2",
             "Understand phase 1 and phase 2 parameters",
             "Configure route-based and policy-based VPN",
             "Troubleshoot IPsec tunnel establishment"],
        12: ["Configure SD-WAN rules and members",
             "Set up SLA monitoring and health checks",
             "Configure load-balancing algorithms",
             "Implement SD-WAN performance-based routing"],
        13: ["Configure Security Fabric topology",
             "Understand Fabric communication protocols",
             "Set up FortiManager and FortiAnalyzer integration",
             "Configure automated response actions"],
        14: ["Configure HA active-passive and active-active",
             "Understand heartbeat interfaces and failover",
             "Configure HA session synchronization",
             "Troubleshoot HA split-brain scenarios"],
        15: ["Interpret diagnose debug flow output",
             "Use sniffer to capture traffic",
             "Troubleshoot routing and policy issues",
             "Interpret session table and log entries"],
    }

    objectives = briefings.get(chapter, ["Complete all questions for this chapter"])

    # Build layout
    title_text = Text()
    title_text.append("MISSION ", style=f"bold {ORANGE}")
    title_text.append(f"{chapter:02d}", style=f"bold {WHITE}")
    title_text.append(f"  —  {CHAPTERS.get(chapter, '')}", style=f"bold {YELLOW}")

    obj_text = Text()
    obj_text.append("\n  MISSION OBJECTIVES\n\n", style=f"bold {ORANGE}")
    for i, obj in enumerate(objectives, 1):
        obj_text.append(f"  [{i}] ", style=f"bold {CYAN}")
        obj_text.append(obj + "\n", style=WHITE)

    obj_text.append(f"\n  Questions: ", style=f"dim {GREY}")
    obj_text.append(f"{QUESTIONS_PER_MISSION}", style=f"bold {ORANGE}")
    obj_text.append(f"  |  XP Available: ", style=f"dim {GREY}")
    obj_text.append(f"~{QUESTIONS_PER_MISSION * 65}", style=f"bold {GREEN}")
    obj_text.append("  |  Speed bonuses apply\n", style=f"dim {GREY}")

    console.print(Panel(
        obj_text,
        title=f"[bold {ORANGE}]{title_text}[/]",
        border_style=ORANGE,
        box=box.DOUBLE_EDGE,
        padding=(1, 2),
    ))

    # Locked chapters indicator
    if chapter > 1:
        prev = chapter - 1
        console.print(
            Align.center(f"[{GREY}]  Unlocked by completing Chapter {prev:02d}  [/]")
        )
    console.print()
    blink_prompt("  Press any key to begin the mission...")


# ─── Mission complete screen ───────────────────────────────────────────────────
def show_mission_complete(
    chapter: int,
    correct: int,
    total: int,
    xp_earned: int,
    levelled_up: bool,
    new_achievements: List[str],
):
    clear()
    print_logo()

    grade = grade_from_score(correct, total)
    g_color = grade_color(grade)

    # Grade art
    grade_display = GRADE_ART.get(grade, "")
    console.print(Align.center(f"[bold {g_color}]{grade_display}[/]"))

    # Score panel
    score_pct = int(correct / max(total, 1) * 100)
    result_text = Text()
    result_text.append(f"\n  MISSION {chapter:02d} COMPLETE\n\n", style=f"bold {ORANGE}")
    result_text.append(f"  Score:     ", style=GREY)
    result_text.append(f"{correct}/{total}  ({score_pct}%)\n", style=f"bold {g_color}")
    result_text.append(f"  XP Earned: ", style=GREY)
    result_text.append(f"+{xp_earned} XP\n", style=f"bold {GREEN}")
    if levelled_up:
        result_text.append(f"\n  ★  LEVEL UP!  ★\n", style=f"bold {ORANGE}")

    console.print(Panel(
        result_text,
        border_style=g_color,
        box=box.DOUBLE_EDGE,
        padding=(0, 2),
    ))

    # New achievements
    if new_achievements:
        from .progress import ACHIEVEMENTS
        ach_text = Text()
        ach_text.append("\n  ACHIEVEMENTS UNLOCKED\n\n", style=f"bold {YELLOW}")
        for key in new_achievements:
            info = ACHIEVEMENTS.get(key, {})
            ach_text.append(f"  {info.get('icon','★')}  ", style=f"bold {ORANGE}")
            ach_text.append(f"{info.get('name','')}", style=f"bold {WHITE}")
            ach_text.append(f"  —  {info.get('desc','')}\n", style=GREY)
        console.print(Panel(ach_text, border_style=YELLOW, box=box.ROUNDED))

    console.print()
    blink_prompt("  Press any key to return to main menu...")


# ─── Run mission ──────────────────────────────────────────────────────────────
def run_mission(chapter: int, player: PlayerProgress, cache):
    from ai.generator import get_or_generate_questions_with_fallback  # noqa: F401

    # Check unlock
    if not player.is_chapter_unlocked(chapter):
        console.print(
            Panel(
                f"[bold {RED}]  Chapter {chapter:02d} is locked.\n"
                f"  Complete Chapter {chapter-1:02d} first.[/]",
                border_style=RED,
            )
        )
        time.sleep(2)
        return

    show_mission_briefing(chapter, player)
    animated_wipe(0.3)

    # Load / generate questions (with built-in fallback)
    spinner_task(f"Loading mission data for Chapter {chapter:02d}...", duration=0.6)
    try:
        from ai.generator import get_or_generate_questions_with_fallback
        all_questions, source = get_or_generate_questions_with_fallback(chapter, cache)
        if source == "builtin":
            console.print(
                f"  [{YELLOW}]Using built-in question bank (Claude API unavailable).[/]\n"
                f"  [{GREY}]Add API credits at console.anthropic.com for AI-generated questions.[/]\n"
            )
            time.sleep(1.5)
        elif source == "claude":
            console.print(f"  [{GREEN}]✔ AI questions generated for this chapter.[/]")
            time.sleep(0.6)
    except Exception as e:
        console.print(f"[bold {RED}]Error loading questions: {e}[/]")
        blink_prompt()
        return

    if not all_questions:
        console.print(f"[bold {RED}]No questions available for Chapter {chapter:02d}.[/]")
        blink_prompt()
        return

    questions = random.sample(all_questions, min(QUESTIONS_PER_MISSION, len(all_questions)))

    correct = 0
    xp_earned = 0
    chapter_name = CHAPTERS.get(chapter, "")

    for i, q in enumerate(questions, 1):
        clear()
        horizontal_rule()
        console.print(render_question(q, i, len(questions), chapter_name))

        # Prompt for answer
        console.print(f"  [{GREY}]Enter your answer (A/B/C/D):[/] ", end="")
        start_time = time.time()

        while True:
            raw = getch().upper()
            if raw in ("A", "B", "C", "D"):
                break
            if raw in ("\x03", "\x04", "Q"):   # Ctrl-C / Ctrl-D / Q
                console.print(f"\n  [{YELLOW}]Mission aborted.[/]")
                time.sleep(1)
                return

        elapsed = time.time() - start_time
        console.print(f"[bold {CYAN}]{raw}[/]")
        console.print()

        is_correct = raw == q.get("correct", "").upper()
        if is_correct:
            correct += 1
            q_xp = xp_for_correct(elapsed)
            xp_earned += q_xp
            # Track speed answers
            if elapsed < 5:
                player.speed_answers += 1

        console.print(render_answer_result(q, raw, elapsed))
        time.sleep(0.4)
        blink_prompt()

    # Finalise
    score_pct = correct / max(len(questions), 1)
    player.complete_chapter(chapter, score_pct)
    levelled_up = player.add_xp(xp_earned)
    new_achievements = player.check_achievements()
    player.save()

    animated_wipe(0.35)
    show_mission_complete(chapter, correct, len(questions), xp_earned, levelled_up, new_achievements)


# ─── Chapter select screen ─────────────────────────────────────────────────────
def show_chapter_select(player: PlayerProgress, cache) -> Optional[int]:
    """Show chapter selection menu. Returns chosen chapter or None to go back."""
    clear()
    print_logo()
    horizontal_rule()

    table = Table(
        title=f"[bold {ORANGE}]SELECT MISSION[/]",
        box=box.SIMPLE_HEAVY,
        border_style=ORANGE,
        show_lines=True,
        expand=True,
    )
    table.add_column("CH", style=f"bold {ORANGE}", width=4, justify="right")
    table.add_column("Chapter", style=WHITE, min_width=32)
    table.add_column("Status", justify="center", width=12)
    table.add_column("Best Score", justify="center", width=10)
    table.add_column("Cache", justify="center", width=7)

    for ch in range(1, 16):
        unlocked = player.is_chapter_unlocked(ch)
        completed = ch in player.completed_chapters
        cached = cache.has_questions(ch)

        if not unlocked:
            status = f"[{GREY}]🔒 LOCKED[/]"
            style = GREY
        elif completed:
            status = f"[{GREEN}]✔ DONE[/]"
            style = WHITE
        else:
            status = f"[{CYAN}]▶ READY[/]"
            style = f"bold {WHITE}"

        best = player.chapter_scores.get(ch)
        best_str = f"{int(best*100)}%" if best is not None else "-"
        cache_str = f"[{GREEN}]✔[/]" if cached else f"[{GREY}]-[/]"

        table.add_row(
            f"{ch:02d}",
            f"[{style}]{CHAPTERS.get(ch, '')}[/]",
            status,
            f"[{GREEN}]{best_str}[/]" if best is not None else f"[{GREY}]-[/]",
            cache_str,
        )

    console.print(Align.center(table))
    console.print()
    console.print(f"  [{GREY}]Enter chapter number (1-15) or 0 to go back:[/] ", end="")

    try:
        choice = input("").strip()
        if choice == "0":
            return None
        n = int(choice)
        if 1 <= n <= 15:
            return n
    except (ValueError, EOFError):
        pass
    return None
