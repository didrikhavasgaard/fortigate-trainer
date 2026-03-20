"""Question caching – persist generated questions to avoid re-calling the API."""
import json
from pathlib import Path
from typing import Dict, List, Optional

CACHE_PATH = Path(__file__).parent.parent / "data" / "questions_cache.json"


class QuestionCache:
    def __init__(self):
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._data: Dict = self._load()

    def _load(self) -> Dict:
        if CACHE_PATH.exists():
            try:
                return json.loads(CACHE_PATH.read_text())
            except Exception:
                pass
        return {}

    def _save(self):
        CACHE_PATH.write_text(json.dumps(self._data, indent=2))

    # ── MCQ questions ──────────────────────────────────────────────────────────
    def get_questions(self, chapter: int) -> Optional[List[dict]]:
        return self._data.get(f"ch{chapter:02d}_mcq")

    def save_questions(self, chapter: int, questions: List[dict]):
        self._data[f"ch{chapter:02d}_mcq"] = questions
        self._save()

    def has_questions(self, chapter: int) -> bool:
        key = f"ch{chapter:02d}_mcq"
        return key in self._data and len(self._data[key]) > 0

    # ── Scenarios ─────────────────────────────────────────────────────────────
    def get_scenarios(self, chapter: int = 15) -> Optional[List[dict]]:
        return self._data.get(f"ch{chapter:02d}_scenarios")

    def save_scenarios(self, chapter: int, scenarios: List[dict]):
        self._data[f"ch{chapter:02d}_scenarios"] = scenarios
        self._save()

    def has_scenarios(self, chapter: int = 15) -> bool:
        key = f"ch{chapter:02d}_scenarios"
        return key in self._data and len(self._data[key]) > 0

    # ── Flashcards ─────────────────────────────────────────────────────────────
    def get_flashcards(self, chapter: int) -> Optional[List[dict]]:
        return self._data.get(f"ch{chapter:02d}_flashcards")

    def save_flashcards(self, chapter: int, cards: List[dict]):
        self._data[f"ch{chapter:02d}_flashcards"] = cards
        self._save()

    def has_flashcards(self, chapter: int) -> bool:
        key = f"ch{chapter:02d}_flashcards"
        return key in self._data and len(self._data[key]) > 0

    # ── Utility ───────────────────────────────────────────────────────────────
    def chapters_with_questions(self) -> List[int]:
        result = []
        for ch in range(1, 16):
            if self.has_questions(ch):
                result.append(ch)
        return result

    def clear_chapter(self, chapter: int):
        for suffix in ("_mcq", "_scenarios", "_flashcards"):
            self._data.pop(f"ch{chapter:02d}{suffix}", None)
        self._save()

    def clear_all(self):
        self._data = {}
        self._save()

    # ── Lab guide – raw text ───────────────────────────────────────────────────
    def get_lab_text(self, lab: int) -> Optional[str]:
        return self._data.get(f"lab{lab:02d}_text")

    def save_lab_text(self, lab: int, text: str):
        self._data[f"lab{lab:02d}_text"] = text
        self._save()

    def has_lab_text(self, lab: int) -> bool:
        return bool(self._data.get(f"lab{lab:02d}_text"))

    # ── Lab guide – parsed steps (Claude-structured JSON) ─────────────────────
    def get_lab_steps(self, lab: int) -> Optional[dict]:
        return self._data.get(f"lab{lab:02d}_steps")

    def save_lab_steps(self, lab: int, steps: dict):
        self._data[f"lab{lab:02d}_steps"] = steps
        self._save()

    def has_lab_steps(self, lab: int) -> bool:
        return bool(self._data.get(f"lab{lab:02d}_steps"))

    def labs_with_steps(self) -> List[int]:
        return [lab for lab in range(1, 16) if self.has_lab_steps(lab)]
