"""
Claude API calls for Lab Mode:
  - PDF text extraction from the lab guide
  - parse_lab_steps   – structure raw text into JSON exercises/steps
  - adapt_lab         – rewrite steps for user's environment
  - verify_config     – check pasted CLI output against expected state
  - troubleshoot      – guided diagnosis from a problem description
  - generate_challenges – 3 go-beyond tasks after a lab is done
"""
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import anthropic
import pdfplumber

from .api_health import record_usage
from .cache import QuestionCache
from .generator import _extract_json   # reuse the JSON extractor

LAB_PDF_PATH = Path(os.getenv(
    "LAB_PDF_PATH",
    "./FortiGate_7.6_Administrator_Lab_Guide.pdf"
))

# Lab page ranges (0-indexed, inclusive) → (start, end)
LAB_PAGES: Dict[int, Tuple[int, int]] = {
    1:  (9,   28),
    2:  (28,  47),
    3:  (47,  64),
    4:  (64,  82),
    5:  (82,  91),
    6:  (91,  107),
    7:  (107, 122),
    8:  (122, 140),
    9:  (140, 158),
    10: (158, 168),
    11: (168, 188),
    12: (188, 206),
    13: (206, 223),
    14: (223, 244),
    15: (244, 251),
}

LAB_NAMES = {
    1:  "System and Network Settings",
    2:  "Firewall Policies and NAT",
    3:  "Routing",
    4:  "Firewall Authentication",
    5:  "FSSO",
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

LAB_DURATION = {
    1: 30, 2: 60, 3: 50, 4: 35, 5: 35, 6: 40, 7: 30, 8: 30,
    9: 40, 10: 30, 11: 40, 12: 30, 13: 30, 14: 40, 15: 30,
}

MAX_LAB_CHARS = 16000


def lab_pdf_exists() -> bool:
    return LAB_PDF_PATH.exists()


def _client() -> anthropic.Anthropic:
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not set.")
    return anthropic.Anthropic(api_key=key)


# ─── PDF extraction ────────────────────────────────────────────────────────────
def extract_lab_text(lab: int, pdf_path: Path = None) -> str:
    """Extract raw text from the lab guide PDF for the given lab number."""
    path = pdf_path or LAB_PDF_PATH
    if not path.exists():
        raise FileNotFoundError(f"Lab guide PDF not found: {path}")

    start, end = LAB_PAGES[lab]
    texts = []
    with pdfplumber.open(str(path)) as pdf:
        for i in range(start, min(end + 1, len(pdf.pages))):
            t = pdf.pages[i].extract_text()
            if t:
                texts.append(t)

    combined = "\n".join(texts)
    if len(combined) > MAX_LAB_CHARS:
        half = MAX_LAB_CHARS // 2
        combined = combined[:half] + "\n\n[...]\n\n" + combined[-half:]
    return combined


# ─── Parse lab into structured steps ──────────────────────────────────────────
def parse_lab_steps(lab: int, raw_text: str) -> dict:
    """Use Claude to parse raw lab guide text into structured JSON."""
    client = _client()
    name = LAB_NAMES.get(lab, f"Lab {lab}")

    prompt = f"""You are parsing a FortiGate lab guide for Lab {lab:02d}: {name}.

Parse the following raw lab guide text into structured JSON. The text is extracted from a PDF and may have formatting artifacts.

RAW LAB TEXT:
{raw_text}

Return ONLY valid JSON (no markdown fences, no extra text) with this exact structure:
{{
  "lab": {lab},
  "title": "{name}",
  "duration": {LAB_DURATION.get(lab, 30)},
  "objectives": ["objective 1", "objective 2"],
  "prerequisites": ["prerequisite 1"],
  "exercises": [
    {{
      "id": "ex1",
      "title": "Exercise 1 – Creating a Policy",
      "steps": [
        {{
          "id": 1,
          "type": "gui",
          "content": "In the GUI, navigate to...",
          "nav": "Policy & Objects > Firewall Policy",
          "code": null,
          "note": null,
          "verify": false,
          "callout": false
        }},
        {{
          "id": 2,
          "type": "cli",
          "content": "Run the following command:",
          "nav": null,
          "code": "config firewall policy\\n    edit 0\\n    set name \\"outbound\\"\\n    next\\nend",
          "note": null,
          "verify": false,
          "callout": false
        }},
        {{
          "id": 3,
          "type": "verify",
          "content": "Verify the policy appears in the list",
          "nav": null,
          "code": "show firewall policy",
          "note": null,
          "verify": true,
          "callout": false
        }},
        {{
          "id": 4,
          "type": "note",
          "content": "Stop and Think! Why is policy ordering important?",
          "nav": null,
          "code": null,
          "note": "Stop and Think!",
          "verify": false,
          "callout": true
        }}
      ]
    }}
  ]
}}

Step types:
- "gui"    : GUI navigation step (nav field is the menu path)
- "cli"    : CLI command step (code field has the command)
- "verify" : Verification step (verify=true, may have a code command to run)
- "note"   : Informational note or callout (callout=true if it's a "Stop and Think!" warning)
- "table"  : Configuration table (code field has tab-separated Field\\tValue rows)

Preserve all numbered steps from the original. Return the complete JSON now:"""

    r = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=6000,
        messages=[{"role": "user", "content": prompt}],
    )
    record_usage(r.usage.input_tokens, r.usage.output_tokens)
    data = _extract_json(r.content[0].text)
    if not isinstance(data, dict):
        raise ValueError("Claude returned unexpected format for lab steps")
    return data


def get_or_parse_lab(lab: int, cache: QuestionCache, force: bool = False) -> dict:
    """Return cached lab steps or extract+parse from PDF."""
    if not force and cache.has_lab_steps(lab):
        return cache.get_lab_steps(lab)

    # Extract text (from cache or PDF)
    if cache.has_lab_text(lab):
        raw = cache.get_lab_text(lab)
    else:
        raw = extract_lab_text(lab)
        cache.save_lab_text(lab, raw)

    steps = parse_lab_steps(lab, raw)
    cache.save_lab_steps(lab, steps)
    return steps


# ─── Adapt lab for user environment ───────────────────────────────────────────
def adapt_lab(lab_data: dict, env: dict) -> dict:
    """Rewrite lab steps substituting official IPs/interfaces with user's config."""
    client = _client()

    prompt = f"""You are adapting a FortiGate lab guide for a specific user environment.

USER'S ENVIRONMENT:
  Primary IP:     {env.get('primary_ip', '192.168.1.99')}
  WAN Interface:  {env.get('wan_interface', 'port1')}
  LAN Interface:  {env.get('lan_interface', 'port2')}
  LAN Subnet:     {env.get('lan_subnet', '192.168.1.0/24')}
  Model:          {env.get('model', 'FortiGate-60F')}
  Firmware:       {env.get('firmware', '7.6.0')}

ORIGINAL LAB DATA (JSON):
{json.dumps(lab_data, indent=2)[:8000]}

Rewrite the lab steps substituting:
- Official FortiGate management IPs (10.0.1.254, 192.168.100.x, etc.) → {env.get('primary_ip')}
- port1 → {env.get('wan_interface')}
- port2 → {env.get('lan_interface')}
- port3, port4 → mention they may not exist on user's model
- Official lab subnets (10.0.11.0/24, 10.200.1.0/24, etc.) → adapt to {env.get('lan_subnet')}
- References to specific VM hostnames → "your client machine" / "your FortiGate"

Also:
1. Add a "prerequisites_adapted" list of steps specific to the user's setup
2. Flag any steps that may vary by model with a note: "[May vary on {env.get('model')}]"
3. Keep all step IDs, types, and structure identical

Return ONLY the modified JSON with the same structure as the input, plus these extra fields at root level:
  "adapted": true,
  "prerequisites_adapted": ["..."],
  "environment": {{...user env...}}

Return the complete JSON now:"""

    r = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=6000,
        messages=[{"role": "user", "content": prompt}],
    )
    record_usage(r.usage.input_tokens, r.usage.output_tokens)
    data = _extract_json(r.content[0].text)
    if not isinstance(data, dict):
        return {**lab_data, "adapted": True, "environment": env,
                "prerequisites_adapted": ["Check your FortiGate is reachable at " + env.get("primary_ip","")]}
    return data


def save_adapted_lab_md(lab: int, adapted: dict, env: dict) -> Path:
    """Save adapted lab to labs/adapted/lab_XX_adapted.md."""
    out_dir = Path(__file__).parent.parent / "labs" / "adapted"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"lab_{lab:02d}_adapted.md"

    lines = [
        f"# Lab {lab:02d} – {adapted.get('title', '')} (Adapted)",
        f"\n**Environment:** {env.get('model', '')} | FW {env.get('firmware', '')} | IP: {env.get('primary_ip', '')}",
        f"\n**Duration:** ~{adapted.get('duration', '?')} minutes",
        "\n## Objectives\n",
    ]
    for obj in adapted.get("objectives", []):
        lines.append(f"- {obj}")

    prereqs_adapted = adapted.get("prerequisites_adapted", [])
    if prereqs_adapted:
        lines.append("\n## Prerequisites for Your Setup\n")
        for p in prereqs_adapted:
            lines.append(f"- {p}")

    for ex in adapted.get("exercises", []):
        lines.append(f"\n## {ex.get('title', '')}\n")
        for step in ex.get("steps", []):
            sid = step.get("id", "?")
            stype = step.get("type", "")
            content = step.get("content", "")

            if step.get("callout"):
                lines.append(f"\n> ⚠️ **{step.get('note', 'Note')}:** {content}\n")
            elif step.get("verify"):
                lines.append(f"\n**Step {sid} ✓ Verify:** {content}")
                if step.get("code"):
                    lines.append(f"\n```\n{step['code']}\n```")
            elif stype == "gui":
                nav = step.get("nav", "")
                lines.append(f"\n**Step {sid} [GUI]** `{nav}`")
                lines.append(f"\n{content}")
            elif stype == "cli":
                lines.append(f"\n**Step {sid} [CLI]** {content}")
                if step.get("code"):
                    lines.append(f"\n```\n{step['code']}\n```")
            else:
                lines.append(f"\n**Step {sid}:** {content}")

    out_path.write_text("\n".join(lines))
    return out_path


# ─── Verify CLI output ────────────────────────────────────────────────────────
def verify_config(lab: int, exercise_title: str, step_content: str, pasted_output: str) -> dict:
    """Check user's pasted CLI output against expected lab configuration."""
    client = _client()

    prompt = f"""You are a FortiGate expert checking a student's CLI output during a lab.

LAB: Lab {lab:02d} – {LAB_NAMES.get(lab, '')}
EXERCISE: {exercise_title}
EXPECTED STEP: {step_content}

STUDENT'S PASTED OUTPUT:
{pasted_output[:4000]}

Analyse the output and return ONLY valid JSON (no markdown):
{{
  "overall": "pass" or "fail" or "partial",
  "checks": [
    {{
      "item": "Policy exists with name outbound",
      "status": "pass",
      "detail": "Found 'set name outbound' in output"
    }},
    {{
      "item": "Source interface set to port2",
      "status": "fail",
      "detail": "Output shows 'set srcintf port1' but should be port2"
    }}
  ],
  "summary": "Plain English summary of what looks right and what needs fixing",
  "fix_commands": [
    "config firewall policy",
    "    edit 1",
    "    set srcintf port2",
    "next",
    "end"
  ]
}}

Be specific. Reference exact lines from the pasted output. Return JSON now:"""

    r = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )
    record_usage(r.usage.input_tokens, r.usage.output_tokens)
    data = _extract_json(r.content[0].text)
    if not isinstance(data, dict):
        return {
            "overall": "unknown",
            "checks": [],
            "summary": r.content[0].text[:500],
            "fix_commands": [],
        }
    return data


# ─── Troubleshoot ──────────────────────────────────────────────────────────────
def troubleshoot(lab: int, exercise_title: str, problem: str,
                 history: List[Dict] = None, study_context: str = "") -> str:
    """Multi-turn guided troubleshooting. Returns Claude's plain-text response."""
    client = _client()

    system = (
        f"You are a senior FortiGate engineer helping a student troubleshoot Lab {lab:02d}: "
        f"{LAB_NAMES.get(lab, '')} — Exercise: {exercise_title}.\n"
        "Give concise, actionable responses. Lead with the most likely cause, then ordered "
        "CLI commands to diagnose, then what to look for in output, then fix steps.\n"
        "Keep responses under 300 words. Use plain text — no markdown."
    )
    if study_context:
        system += f"\n\nRelevant study guide context:\n{study_context[:2000]}"

    messages = []
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": problem})

    r = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=800,
        system=system,
        messages=messages,
    )
    record_usage(r.usage.input_tokens, r.usage.output_tokens)
    return r.content[0].text


# ─── Challenge generation ──────────────────────────────────────────────────────
def generate_challenges(lab: int, lab_data: dict) -> List[dict]:
    """Generate 3 go-beyond challenge tasks after lab completion. Not cached."""
    client = _client()
    name = LAB_NAMES.get(lab, f"Lab {lab}")

    # Build summary of what was covered
    objectives = lab_data.get("objectives", [])
    ex_titles = [e.get("title", "") for e in lab_data.get("exercises", [])]

    prompt = f"""You are a FortiGate instructor creating challenge tasks for students who just completed Lab {lab:02d}: {name}.

The lab covered:
Objectives: {', '.join(objectives[:5])}
Exercises: {', '.join(ex_titles[:5])}

Generate exactly 3 realistic challenge tasks that extend this lab. Each should:
- Be achievable on a FortiGate with basic resources
- Build directly on what was covered in the lab
- Be specific enough to verify (not vague)
- Mention the specific GUI path or CLI command involved

Return ONLY valid JSON (no markdown):
[
  {{
    "id": 1,
    "title": "Add a time-based schedule to the policy",
    "description": "Create a recurring schedule object that limits the outbound internet policy to business hours (08:00-18:00 Mon-Fri), then apply it to the policy you created in Exercise 1.",
    "hint": "Policy & Objects > Schedules > Create New > Recurring",
    "difficulty": "easy"
  }},
  {{
    "id": 2,
    "title": "...",
    "description": "...",
    "hint": "...",
    "difficulty": "medium"
  }},
  {{
    "id": 3,
    "title": "...",
    "description": "...",
    "hint": "...",
    "difficulty": "hard"
  }}
]

Generate 3 challenges for Lab {lab:02d} now:"""

    r = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    record_usage(r.usage.input_tokens, r.usage.output_tokens)
    data = _extract_json(r.content[0].text)
    if isinstance(data, list):
        return data
    return []
