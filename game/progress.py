"""Player progression: XP, levels, achievements, chapter unlocks, lab progress."""
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set

# ─── Lab XP constants ─────────────────────────────────────────────────────────
XP_LAB_STEP       = 10
XP_LAB_EXERCISE   = 50
XP_LAB_COMPLETE   = 150
XP_LAB_CHALLENGE  = 75
XP_ALL_LABS_BONUS = 500

PROGRESS_PATH = Path(__file__).parent.parent / "data" / "progress.json"

# ─── Level thresholds ──────────────────────────────────────────────────────────
LEVELS = [
    (0,    "Trainee"),
    (500,  "Analyst"),
    (1500, "Engineer"),
    (3500, "Specialist"),
    (7000, "NSE4 Ready"),
]

# ─── Achievement definitions ───────────────────────────────────────────────────
ACHIEVEMENTS: Dict[str, Dict] = {
    "first_blood": {
        "name": "First Blood",
        "desc": "Complete your first mission",
        "icon": "★",
    },
    "speed_demon": {
        "name": "Speed Demon",
        "desc": "Answer 10 questions in under 5 seconds each",
        "icon": "⚡",
    },
    "perfect_policy": {
        "name": "Perfect Policy",
        "desc": "Score 100% on the Firewall Policies chapter",
        "icon": "✦",
    },
    "vpn_master": {
        "name": "VPN Master",
        "desc": "Complete both SSL VPN and IPsec VPN missions",
        "icon": "▲",
    },
    "diagnostics_pro": {
        "name": "Diagnostics Pro",
        "desc": "Complete all Scenario Mode challenges",
        "icon": "◆",
    },
    "nse4_ready": {
        "name": "NSE4 Ready",
        "desc": "Pass Exam Simulator with 85%+",
        "icon": "◉",
    },
    # ── Lab achievements ───────────────────────────────────────────────────────
    "first_config": {
        "name": "First Config",
        "desc": "Complete Lab 1 — System and Network Settings",
        "icon": "⚙",
    },
    "policy_master": {
        "name": "Policy Master",
        "desc": "Complete Lab 2 and Mission 2 with grade A or better",
        "icon": "◈",
    },
    "vpn_wizard": {
        "name": "VPN Wizard",
        "desc": "Complete both Lab 10 (SSL VPN) and Lab 11 (IPsec VPN)",
        "icon": "◎",
    },
    "fabric_weaver": {
        "name": "Fabric Weaver",
        "desc": "Complete Lab 13 — Security Fabric",
        "icon": "◇",
    },
    "ha_hero": {
        "name": "HA Hero",
        "desc": "Complete Lab 14 — High Availability",
        "icon": "◈",
    },
    "lab_rat": {
        "name": "Lab Rat",
        "desc": "Complete all 15 official labs",
        "icon": "◉",
    },
    "challenger": {
        "name": "Challenger",
        "desc": "Complete 10 lab challenge tasks",
        "icon": "⚡",
    },
}


@dataclass
class PlayerProgress:
    xp: int = 0
    completed_chapters: List[int] = field(default_factory=list)
    chapter_scores: Dict[int, float] = field(default_factory=dict)   # chapter -> best pct
    achievements: Set[str] = field(default_factory=set)
    rapid_fire_high_score: int = 0
    rapid_fire_leaderboard: List[Dict] = field(default_factory=list)
    flashcard_stats: Dict[str, Dict] = field(default_factory=dict)   # term -> {known, review_at}
    speed_answers: int = 0          # count of answers < 5s (for Speed Demon)
    scenario_completed: int = 0
    exam_best_pct: float = 0.0
    first_run: bool = True
    # ── Lab progress ──────────────────────────────────────────────────────────
    labs: Dict[str, Dict] = field(default_factory=dict)
    total_challenges_passed: int = 0

    # ── Persistence ────────────────────────────────────────────────────────────
    def save(self):
        PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "xp": self.xp,
            "completed_chapters": self.completed_chapters,
            "chapter_scores": {str(k): v for k, v in self.chapter_scores.items()},
            "achievements": list(self.achievements),
            "rapid_fire_high_score": self.rapid_fire_high_score,
            "rapid_fire_leaderboard": self.rapid_fire_leaderboard,
            "flashcard_stats": self.flashcard_stats,
            "speed_answers": self.speed_answers,
            "scenario_completed": self.scenario_completed,
            "exam_best_pct": self.exam_best_pct,
            "first_run": False,
            "labs": self.labs,
            "total_challenges_passed": self.total_challenges_passed,
        }
        PROGRESS_PATH.write_text(json.dumps(data, indent=2))

    @classmethod
    def load(cls) -> "PlayerProgress":
        if not PROGRESS_PATH.exists():
            return cls()
        try:
            data = json.loads(PROGRESS_PATH.read_text())
            p = cls()
            p.xp = data.get("xp", 0)
            p.completed_chapters = data.get("completed_chapters", [])
            p.chapter_scores = {int(k): v for k, v in data.get("chapter_scores", {}).items()}
            p.achievements = set(data.get("achievements", []))
            p.rapid_fire_high_score = data.get("rapid_fire_high_score", 0)
            p.rapid_fire_leaderboard = data.get("rapid_fire_leaderboard", [])
            p.flashcard_stats = data.get("flashcard_stats", {})
            p.speed_answers = data.get("speed_answers", 0)
            p.scenario_completed = data.get("scenario_completed", 0)
            p.exam_best_pct = data.get("exam_best_pct", 0.0)
            p.first_run = data.get("first_run", False)
            p.labs = data.get("labs", {})
            p.total_challenges_passed = data.get("total_challenges_passed", 0)
            return p
        except Exception:
            return cls()

    # ── XP & Levels ───────────────────────────────────────────────────────────
    def add_xp(self, amount: int) -> bool:
        """Add XP. Returns True if levelled up."""
        old_level = self.get_level_index()
        self.xp += amount
        new_level = self.get_level_index()
        return new_level > old_level

    def get_level_index(self) -> int:
        for i in range(len(LEVELS) - 1, -1, -1):
            if self.xp >= LEVELS[i][0]:
                return i
        return 0

    def get_level_name(self) -> str:
        return LEVELS[self.get_level_index()][1]

    def xp_to_next_level(self) -> int:
        idx = self.get_level_index()
        if idx >= len(LEVELS) - 1:
            return 0
        return LEVELS[idx + 1][0] - self.xp

    def xp_in_current_level(self) -> int:
        idx = self.get_level_index()
        if idx >= len(LEVELS) - 1:
            return self.xp - LEVELS[idx][0]
        return self.xp - LEVELS[idx][0]

    def xp_level_span(self) -> int:
        idx = self.get_level_index()
        if idx >= len(LEVELS) - 1:
            return max(1, self.xp - LEVELS[idx][0])
        return LEVELS[idx + 1][0] - LEVELS[idx][0]

    def level_progress_pct(self) -> float:
        return min(1.0, self.xp_in_current_level() / max(1, self.xp_level_span()))

    # ── Chapter unlocks ───────────────────────────────────────────────────────
    def is_chapter_unlocked(self, chapter: int) -> bool:
        if chapter == 1:
            return True
        return (chapter - 1) in self.completed_chapters

    def complete_chapter(self, chapter: int, score_pct: float):
        if chapter not in self.completed_chapters:
            self.completed_chapters.append(chapter)
        old = self.chapter_scores.get(chapter, 0.0)
        self.chapter_scores[chapter] = max(old, score_pct)

    # ── Achievements ──────────────────────────────────────────────────────────
    def unlock_achievement(self, key: str) -> bool:
        """Unlock achievement. Returns True if newly unlocked."""
        if key in ACHIEVEMENTS and key not in self.achievements:
            self.achievements.add(key)
            return True
        return False

    def check_achievements(self) -> List[str]:
        """Check all achievement conditions. Return list of newly unlocked."""
        new = []
        if len(self.completed_chapters) >= 1 and self.unlock_achievement("first_blood"):
            new.append("first_blood")
        if self.speed_answers >= 10 and self.unlock_achievement("speed_demon"):
            new.append("speed_demon")
        if self.chapter_scores.get(2, 0) >= 1.0 and self.unlock_achievement("perfect_policy"):
            new.append("perfect_policy")
        if 10 in self.completed_chapters and 11 in self.completed_chapters:
            if self.unlock_achievement("vpn_master"):
                new.append("vpn_master")
        if self.scenario_completed >= 5 and self.unlock_achievement("diagnostics_pro"):
            new.append("diagnostics_pro")
        if self.exam_best_pct >= 0.85 and self.unlock_achievement("nse4_ready"):
            new.append("nse4_ready")
        # Lab achievements
        if self.get_lab_progress(1).get("completed") and self.unlock_achievement("first_config"):
            new.append("first_config")
        if (self.get_lab_progress(2).get("completed")
                and self.chapter_scores.get(2, 0) >= 0.80
                and self.unlock_achievement("policy_master")):
            new.append("policy_master")
        if (self.get_lab_progress(10).get("completed")
                and self.get_lab_progress(11).get("completed")
                and self.unlock_achievement("vpn_wizard")):
            new.append("vpn_wizard")
        if self.get_lab_progress(13).get("completed") and self.unlock_achievement("fabric_weaver"):
            new.append("fabric_weaver")
        if self.get_lab_progress(14).get("completed") and self.unlock_achievement("ha_hero"):
            new.append("ha_hero")
        if (all(self.get_lab_progress(n).get("completed") for n in range(1, 16))
                and self.unlock_achievement("lab_rat")):
            new.append("lab_rat")
        if self.total_challenges_passed >= 10 and self.unlock_achievement("challenger"):
            new.append("challenger")
        return new

    # ── Lab progress helpers ───────────────────────────────────────────────────
    def _lab_key(self, lab: int) -> str:
        return f"{lab:02d}"

    def get_lab_progress(self, lab: int) -> Dict:
        return self.labs.get(self._lab_key(lab), {
            "completed": False,
            "steps_done": [],
            "exercises_done": [],
            "challenges_passed": 0,
        })

    def _ensure_lab(self, lab: int) -> Dict:
        key = self._lab_key(lab)
        if key not in self.labs:
            self.labs[key] = {
                "completed": False,
                "steps_done": [],
                "exercises_done": [],
                "challenges_passed": 0,
            }
        return self.labs[key]

    def mark_lab_step(self, lab: int, step_id: int) -> int:
        """Mark a step done. Returns XP earned (0 if already done)."""
        entry = self._ensure_lab(lab)
        if step_id not in entry["steps_done"]:
            entry["steps_done"].append(step_id)
            return XP_LAB_STEP
        return 0

    def mark_lab_exercise(self, lab: int, exercise_id: str) -> int:
        """Mark exercise done. Returns XP earned (0 if already done)."""
        entry = self._ensure_lab(lab)
        if exercise_id not in entry["exercises_done"]:
            entry["exercises_done"].append(exercise_id)
            return XP_LAB_EXERCISE
        return 0

    def mark_lab_complete(self, lab: int) -> int:
        """Mark lab complete. Returns total XP awarded (including all-labs bonus)."""
        entry = self._ensure_lab(lab)
        xp = 0
        if not entry["completed"]:
            entry["completed"] = True
            xp += XP_LAB_COMPLETE
            # Check if all 15 labs now done
            if all(self.labs.get(f"{n:02d}", {}).get("completed") for n in range(1, 16)):
                xp += XP_ALL_LABS_BONUS
        return xp

    def mark_lab_challenge(self, lab: int) -> int:
        """Record a passed challenge. Returns XP earned."""
        entry = self._ensure_lab(lab)
        entry["challenges_passed"] = entry.get("challenges_passed", 0) + 1
        self.total_challenges_passed += 1
        return XP_LAB_CHALLENGE

    def labs_completed(self) -> List[int]:
        return [n for n in range(1, 16)
                if self.labs.get(f"{n:02d}", {}).get("completed")]

    # ── High score (rapid fire) ───────────────────────────────────────────────
    def record_rapid_fire(self, score: int, name: str = "YOU"):
        if score > self.rapid_fire_high_score:
            self.rapid_fire_high_score = score
        entry = {"name": name, "score": score, "ts": int(time.time())}
        self.rapid_fire_leaderboard.append(entry)
        self.rapid_fire_leaderboard.sort(key=lambda x: x["score"], reverse=True)
        self.rapid_fire_leaderboard = self.rapid_fire_leaderboard[:10]
