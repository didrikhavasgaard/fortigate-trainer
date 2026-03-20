"""Claude API integration: PDF extraction and AI-powered content generation."""
import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import anthropic
import pdfplumber

from .cache import QuestionCache
from .fallback_questions import get_fallback_questions
from .api_health import record_usage, send_telegram, get_stats

# ─── PDF chapter page ranges (0-indexed, inclusive) ───────────────────────────
CHAPTER_PAGES: Dict[int, Tuple[int, int]] = {
    1:  (4,   38),
    2:  (39,  81),
    3:  (82,  112),
    4:  (113, 144),
    5:  (145, 186),
    6:  (187, 225),
    7:  (226, 254),
    8:  (255, 284),
    9:  (285, 321),
    10: (322, 353),
    11: (354, 409),
    12: (410, 452),
    13: (453, 484),
    14: (485, 526),
    15: (527, 558),
}

CHAPTER_NAMES = {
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

PDF_PATH = Path(os.getenv("PDF_PATH", "./FortiGate_7_6_Administrator_Study_Guide-Online__1_.pdf"))
MAX_CHARS_PER_CHAPTER = 14000   # keep context manageable


def _get_client() -> anthropic.Anthropic:
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY environment variable not set.")
    return anthropic.Anthropic(api_key=key)


# ─── PDF extraction ────────────────────────────────────────────────────────────
def extract_chapter_text(chapter: int, pdf_path: Path = None) -> str:
    """Extract text from the PDF for the given chapter number."""
    path = pdf_path or PDF_PATH
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    start, end = CHAPTER_PAGES[chapter]
    texts = []
    with pdfplumber.open(str(path)) as pdf:
        for i in range(start, min(end + 1, len(pdf.pages))):
            page = pdf.pages[i]
            t = page.extract_text()
            if t:
                texts.append(t)

    combined = "\n".join(texts)
    # Trim to limit while keeping beginning and end for context
    if len(combined) > MAX_CHARS_PER_CHAPTER:
        half = MAX_CHARS_PER_CHAPTER // 2
        combined = combined[:half] + "\n\n[...]\n\n" + combined[-half:]
    return combined


def pdf_exists(pdf_path: Path = None) -> bool:
    path = pdf_path or PDF_PATH
    return path.exists()


# ─── JSON extraction helper ────────────────────────────────────────────────────
def _extract_json(text: str):
    """Extract the first JSON array or object from a string."""
    # Try direct parse first
    stripped = text.strip()
    if stripped.startswith("[") or stripped.startswith("{"):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
    # Find JSON array
    start = text.find("[")
    if start != -1:
        depth = 0
        for i, c in enumerate(text[start:], start):
            if c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i+1])
                    except json.JSONDecodeError:
                        break
    # Find JSON object
    start = text.find("{")
    if start != -1:
        depth = 0
        for i, c in enumerate(text[start:], start):
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i+1])
                    except json.JSONDecodeError:
                        break
    return None


# ─── Question generation ───────────────────────────────────────────────────────
def generate_questions(chapter: int, chapter_text: str, count: int = 20) -> List[dict]:
    """Generate MCQ questions for a chapter using Claude."""
    client = _get_client()
    chapter_name = CHAPTER_NAMES.get(chapter, f"Chapter {chapter}")

    prompt = f"""You are an expert FortiGate instructor creating exam questions for the NSE 4 FortiOS 7.6 certification.

Based on the following study guide content from Chapter {chapter}: {chapter_name}, generate exactly {count} multiple-choice questions.

STUDY GUIDE CONTENT:
{chapter_text}

REQUIREMENTS:
- Each question must be specific to FortiOS 7.6 features and behavior
- Questions should test practical knowledge an administrator would need
- Include questions about CLI commands, configuration options, and troubleshooting
- Cover key topics: factory defaults, protocols, policy behavior, specific FortiOS concepts
- Make distractors realistic and educational (wrong answers should be plausible)
- Explanations must reference specific FortiOS 7.6 behavior

Return ONLY a valid JSON array (no markdown, no extra text) with exactly {count} objects in this format:
[
  {{
    "question": "What is the factory default IP address of FortiGate port1?",
    "options": ["A. 192.168.0.1", "B. 192.168.1.1", "C. 192.168.1.99", "D. 10.0.0.1"],
    "correct": "C",
    "explanation": "The FortiGate factory default management IP is 192.168.1.99/24 on port1. This allows initial access to the GUI at https://192.168.1.99."
  }}
]

Generate exactly {count} questions now:"""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        messages=[{"role": "user", "content": prompt}],
    )
    record_usage(response.usage.input_tokens, response.usage.output_tokens)
    raw = response.content[0].text
    data = _extract_json(raw)
    if not isinstance(data, list):
        raise ValueError(f"Unexpected response format: {raw[:200]}")

    # Validate and normalise
    valid = []
    for item in data:
        if all(k in item for k in ("question", "options", "correct", "explanation")):
            if len(item["options"]) == 4:
                valid.append(item)
    return valid


# ─── Scenario generation ──────────────────────────────────────────────────────
def generate_scenarios(chapter_text: str, count: int = 5) -> List[dict]:
    """Generate multi-step troubleshooting scenarios using Claude."""
    client = _get_client()

    prompt = f"""You are a senior FortiGate network engineer creating realistic troubleshooting scenarios for NSE 4 exam preparation.

Based on this study guide content from Chapter 15 (Diagnostics and Troubleshooting):
{chapter_text}

Generate exactly {count} multi-step troubleshooting scenarios that a FortiGate administrator might encounter.

Each scenario should:
- Present a realistic network problem
- Have 3-4 diagnostic steps
- Each step offers 4 CLI commands or actions to choose from
- Include branch feedback (why each choice is right/wrong)
- Reference actual FortiOS 7.6 CLI commands like 'diagnose debug flow', 'diagnose sys session', etc.

Return ONLY a valid JSON array (no markdown):
[
  {{
    "title": "Internet Access Failure",
    "description": "A workstation (192.168.10.50) cannot access the internet. The user reports the issue started after a policy change. FortiGate logs show traffic is reaching the firewall.",
    "difficulty": "medium",
    "steps": [
      {{
        "situation": "You need to first identify if the traffic is matching a firewall policy. Which command do you run?",
        "choices": [
          {{
            "cmd": "diagnose debug flow filter addr 192.168.10.50",
            "is_correct": true,
            "feedback": "Correct! This filters debug flow output to the specific source IP, allowing you to see exactly how the FortiGate processes traffic from that host."
          }},
          {{
            "cmd": "diagnose sys session list",
            "is_correct": false,
            "feedback": "This shows active sessions but won't help isolate the policy matching issue for this specific host without filtering."
          }},
          {{
            "cmd": "get router info routing-table all",
            "is_correct": false,
            "feedback": "Routing table won't show firewall policy matching — the issue is at the policy layer, not routing."
          }},
          {{
            "cmd": "diagnose hardware deviceinfo nic port1",
            "is_correct": false,
            "feedback": "This checks NIC hardware status, not relevant to policy matching."
          }}
        ]
      }}
    ],
    "resolution": "The debug flow revealed traffic was hitting the implicit deny rule because the policy was accidentally disabled. Re-enabling the policy restored internet access."
  }}
]

Generate {count} scenarios now:"""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        messages=[{"role": "user", "content": prompt}],
    )
    record_usage(response.usage.input_tokens, response.usage.output_tokens)
    raw = response.content[0].text
    data = _extract_json(raw)
    if not isinstance(data, list):
        raise ValueError(f"Unexpected response format: {raw[:200]}")
    return data


# ─── Flashcard generation ──────────────────────────────────────────────────────
def generate_flashcards(chapter: int, chapter_text: str, count: int = 15) -> List[dict]:
    """Generate flashcards for key terms in a chapter."""
    client = _get_client()
    chapter_name = CHAPTER_NAMES.get(chapter, f"Chapter {chapter}")

    prompt = f"""You are a FortiGate instructor creating flashcards for NSE 4 exam preparation.

Based on this study guide content from Chapter {chapter}: {chapter_name}:
{chapter_text}

Generate exactly {count} flashcards for the most important technical terms and concepts in this chapter.

Focus on:
- FortiOS-specific terminology and acronyms
- CLI commands and their purpose
- Feature names and their functions
- Configuration parameters
- Important defaults and thresholds

Return ONLY a valid JSON array (no markdown):
[
  {{
    "term": "SPU",
    "definition": "Security Processing Unit — FortiGate's custom ASIC that accelerates firewall, IPsec VPN, and SSL inspection processing in hardware, offloading these tasks from the main CPU for improved performance.",
    "chapter": {chapter},
    "category": "hardware"
  }}
]

Generate {count} flashcards now:"""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    record_usage(response.usage.input_tokens, response.usage.output_tokens)
    raw = response.content[0].text
    data = _extract_json(raw)
    if not isinstance(data, list):
        raise ValueError(f"Unexpected response format: {raw[:200]}")
    return data


# ─── High-level cache-aware generators ────────────────────────────────────────
def get_or_generate_questions(chapter: int, cache: QuestionCache, force: bool = False) -> List[dict]:
    """Return cached questions, generate via Claude, or fall back to built-in questions."""
    if not force and cache.has_questions(chapter):
        return cache.get_questions(chapter)

    # Try Claude API
    try:
        text = extract_chapter_text(chapter)
        questions = generate_questions(chapter, text, count=20)
        if questions:
            cache.save_questions(chapter, questions)
            return questions
    except anthropic.APIStatusError as e:
        if "credit" in str(e).lower() or "billing" in str(e).lower() or "402" in str(e):
            raise RuntimeError(
                "Anthropic API credits exhausted.\n"
                "  → Using built-in question bank instead.\n"
                "  → Add credits at console.anthropic.com to generate AI questions."
            ) from e
        raise
    except (anthropic.APIConnectionError, anthropic.RateLimitError) as e:
        raise RuntimeError(f"Anthropic API unavailable: {e}") from e
    except FileNotFoundError:
        # PDF not found — fall through to built-in questions
        pass

    # Fall back to built-in questions
    fallback = get_fallback_questions(chapter)
    if fallback:
        cache.save_questions(chapter, fallback)
        return fallback

    return []


def get_or_generate_questions_with_fallback(chapter: int, cache: QuestionCache) -> tuple:
    """
    Return (questions, source) where source is 'cache', 'claude', or 'builtin'.
    Never raises — always returns something playable.
    """
    if cache.has_questions(chapter):
        return cache.get_questions(chapter), "cache"

    try:
        text = extract_chapter_text(chapter)
        questions = generate_questions(chapter, text, count=20)
        if questions:
            cache.save_questions(chapter, questions)
            return questions, "claude"
    except Exception:
        pass

    fallback = get_fallback_questions(chapter)
    if fallback:
        cache.save_questions(chapter, fallback)
    return fallback, "builtin"


def get_or_generate_scenarios(cache: QuestionCache, force: bool = False) -> List[dict]:
    """Return cached scenarios or generate new ones (always ch15)."""
    chapter = 15
    if not force and cache.has_scenarios(chapter):
        return cache.get_scenarios(chapter)
    try:
        text = extract_chapter_text(chapter)
        scenarios = generate_scenarios(text, count=5)
        cache.save_scenarios(chapter, scenarios)
        return scenarios
    except Exception:
        return _builtin_scenarios()


def get_or_generate_flashcards(chapter: int, cache: QuestionCache, force: bool = False) -> List[dict]:
    """Return cached flashcards or generate new ones."""
    if not force and cache.has_flashcards(chapter):
        return cache.get_flashcards(chapter)
    try:
        text = extract_chapter_text(chapter)
        cards = generate_flashcards(chapter, text, count=15)
        cache.save_flashcards(chapter, cards)
        return cards
    except Exception:
        return _builtin_flashcards(chapter)


# ─── Built-in fallback scenarios ──────────────────────────────────────────────
def _builtin_scenarios() -> List[dict]:
    return [
        {
            "title": "Internet Access Failure",
            "description": "A workstation (192.168.10.50) cannot access the internet. The user reports the issue started this morning after a policy change. The FortiGate logs show traffic is reaching the firewall.",
            "difficulty": "medium",
            "steps": [
                {
                    "situation": "You need to trace how the packet is being processed. Which command do you run first?",
                    "choices": [
                        {"cmd": "diagnose debug reset && diagnose debug flow filter addr 192.168.10.50 && diagnose debug flow show function-name enable && diagnose debug enable",
                         "is_correct": True,
                         "feedback": "Correct! This sets up a debug flow trace filtered to the client IP, which will show every processing step — routing lookup, policy match, NAT, and session handling."},
                        {"cmd": "get router info routing-table all",
                         "is_correct": False,
                         "feedback": "Routing table is useful but should not be the first step. We need to see if traffic is being processed at all first."},
                        {"cmd": "diagnose sys session list",
                         "is_correct": False,
                         "feedback": "Session list shows active sessions but won't tell you why new sessions are being denied."},
                        {"cmd": "diagnose hardware deviceinfo nic port1",
                         "is_correct": False,
                         "feedback": "NIC hardware info is not relevant when traffic is reaching the firewall."},
                    ]
                },
                {
                    "situation": "Debug flow shows: 'Denied by forward policy check'. What does this mean?",
                    "choices": [
                        {"cmd": "Check firewall policies — traffic matches the implicit deny; no allow policy exists for this traffic",
                         "is_correct": True,
                         "feedback": "Correct! 'Denied by forward policy check' means the traffic did not match any firewall allow policy and hit the implicit deny at the bottom of the policy list."},
                        {"cmd": "The routing table has no route for the destination IP",
                         "is_correct": False,
                         "feedback": "Routing failures appear as 'no route found' in debug flow, not 'policy check failed'."},
                        {"cmd": "The client's source IP is in a blacklist",
                         "is_correct": False,
                         "feedback": "Address group denials would appear differently. 'Forward policy check' is specifically about firewall policy matching."},
                        {"cmd": "The interface is administratively down",
                         "is_correct": False,
                         "feedback": "An admin-down interface would prevent traffic from being received at all, not result in a policy check failure."},
                    ]
                },
                {
                    "situation": "You check the policy list and find a policy was accidentally disabled. How do you re-enable it?",
                    "choices": [
                        {"cmd": "config firewall policy → edit [policy-id] → set status enable → end",
                         "is_correct": True,
                         "feedback": "Correct! This is the CLI method to re-enable a disabled firewall policy. Alternatively, you can use the GUI to toggle the policy status."},
                        {"cmd": "execute reload policy",
                         "is_correct": False,
                         "feedback": "There is no 'execute reload policy' command in FortiOS."},
                        {"cmd": "diagnose firewall policy reload",
                         "is_correct": False,
                         "feedback": "This is not a valid FortiOS command. Policies are activated immediately when enabled via config."},
                        {"cmd": "Reboot the FortiGate to reload policies",
                         "is_correct": False,
                         "feedback": "Never reboot to reload policies — this would cause a service outage. Config changes take effect immediately."},
                    ]
                },
            ],
            "resolution": "The debug flow showed 'Denied by forward policy check', indicating no allow policy matched. Inspection of the policy list revealed a policy was accidentally disabled during maintenance. Re-enabling the policy immediately restored internet access for all users in the affected subnet."
        },
        {
            "title": "IPsec VPN Tunnel Not Establishing",
            "description": "A site-to-site IPsec VPN tunnel between headquarters (FortiGate-A) and a branch office (FortiGate-B) is not coming up. Users at the branch cannot reach HQ resources.",
            "difficulty": "hard",
            "steps": [
                {
                    "situation": "The tunnel shows as 'down' in VPN > IPsec Tunnels. What is your first diagnostic step?",
                    "choices": [
                        {"cmd": "diagnose vpn ike log-filter dst-addr4 [peer-IP] && diagnose debug app ike -1 && diagnose debug enable",
                         "is_correct": True,
                         "feedback": "Correct! Enabling IKE debug logs filtered to the peer IP will show the IKE negotiation exchanges and reveal exactly where Phase 1 or Phase 2 is failing."},
                        {"cmd": "get vpn ipsec tunnel summary",
                         "is_correct": False,
                         "feedback": "This shows tunnel status but not the reason for failure. It confirms the tunnel is down but doesn't diagnose why."},
                        {"cmd": "diagnose sys session list | grep [peer-IP]",
                         "is_correct": False,
                         "feedback": "IPsec VPN sessions don't appear in the session table the same way — IKE uses UDP 500/4500. Check VPN-specific diagnostic commands."},
                        {"cmd": "ping the remote peer IP",
                         "is_correct": False,
                         "feedback": "Ping can verify basic reachability but won't diagnose IKE negotiation failures. The peer may be reachable but VPN still fails."},
                    ]
                },
                {
                    "situation": "IKE debug shows: 'no SA proposal chosen'. What is the most likely cause?",
                    "choices": [
                        {"cmd": "Phase 1 encryption/authentication/DH group settings don't match between peers",
                         "is_correct": True,
                         "feedback": "Correct! 'No SA proposal chosen' means the Phase 1 (or Phase 2) parameters on both ends don't match. Check that both sides have identical IKE version, encryption (AES256), hash (SHA256), and DH group settings."},
                        {"cmd": "The pre-shared key is incorrect",
                         "is_correct": False,
                         "feedback": "A PSK mismatch typically shows as 'received notify type AUTHENTICATION_FAILED' or 'hash mismatch', not 'no SA proposal chosen'."},
                        {"cmd": "The VPN tunnel interface is administratively down",
                         "is_correct": False,
                         "feedback": "If the interface were down, IKE packets wouldn't reach the peer. The fact that negotiation is happening means connectivity exists."},
                        {"cmd": "NAT is blocking UDP port 500",
                         "is_correct": False,
                         "feedback": "If UDP 500 were blocked, no IKE packets would be exchanged. 'No SA proposal chosen' indicates packets are arriving and being evaluated."},
                    ]
                },
            ],
            "resolution": "IKE debug revealed 'no SA proposal chosen' during Phase 1 negotiation. Comparing both sides showed that FortiGate-A used AES256/SHA256/DH14 while FortiGate-B was configured with AES128/SHA1/DH5. After updating both to matching Phase 1 parameters, the tunnel established successfully."
        },
    ]


def _builtin_flashcards(chapter: int) -> List[dict]:
    """Basic built-in flashcards per chapter."""
    cards_by_chapter = {
        1: [
            {"term": "Factory Default IP", "definition": "192.168.1.99/24 — FortiGate's default management IP address on port1.", "chapter": 1, "category": "defaults"},
            {"term": "VDOM", "definition": "Virtual Domain — a virtual partition of a FortiGate that operates as an independent firewall instance with its own policies, routing, and interfaces.", "chapter": 1, "category": "feature"},
            {"term": "execute factoryreset", "definition": "CLI command that wipes all FortiGate configuration and returns the device to factory defaults.", "chapter": 1, "category": "cli"},
        ],
        2: [
            {"term": "Implicit Deny", "definition": "The last (hidden) rule in the firewall policy list that denies all traffic not explicitly permitted by a preceding policy.", "chapter": 2, "category": "policy"},
            {"term": "VIP", "definition": "Virtual IP — a FortiGate DNAT object that maps an external IP address/port to an internal server's private IP.", "chapter": 2, "category": "nat"},
            {"term": "IP Pool", "definition": "A range of public IP addresses used for SNAT overload, allowing multiple internal hosts to share a pool of external IPs.", "chapter": 2, "category": "nat"},
        ],
        3: [
            {"term": "ECMP", "definition": "Equal-Cost Multi-Path — load balancing across multiple routes with the same destination and equal cost. FortiOS defaults to source-IP hash.", "chapter": 3, "category": "routing"},
            {"term": "Administrative Distance", "definition": "A metric indicating the trustworthiness of a routing source. Lower is better. Static routes default to 10 in FortiOS.", "chapter": 3, "category": "routing"},
        ],
        10: [
            {"term": "SSL VPN Web Mode", "definition": "Clientless SSL VPN access via a web browser. Provides access to HTTP/HTTPS apps, RDP, and SSH via HTML5 gateway without FortiClient.", "chapter": 10, "category": "vpn"},
            {"term": "Split Tunneling", "definition": "SSL VPN feature that routes only corporate-bound traffic through the tunnel; internet traffic goes directly without VPN.", "chapter": 10, "category": "vpn"},
        ],
        11: [
            {"term": "IKE Phase 1", "definition": "First phase of IPsec negotiation — authenticates peers and establishes the IKE Security Association (ISAKMP SA) that protects Phase 2.", "chapter": 11, "category": "vpn"},
            {"term": "PFS", "definition": "Perfect Forward Secrecy — performs a new DH exchange for each Phase 2 SA so compromising one key doesn't expose other sessions.", "chapter": 11, "category": "vpn"},
            {"term": "DPD", "definition": "Dead Peer Detection — IPsec keepalive mechanism that detects unreachable VPN peers and clears stale SAs.", "chapter": 11, "category": "vpn"},
        ],
        14: [
            {"term": "HA Active-Passive", "definition": "High Availability mode where only the primary processes traffic; the secondary is on standby and takes over if the primary fails.", "chapter": 14, "category": "ha"},
            {"term": "Heartbeat Interface", "definition": "Dedicated HA interface that carries synchronization data (config, sessions) and failure detection between HA cluster members.", "chapter": 14, "category": "ha"},
            {"term": "Session Pickup", "definition": "HA feature that synchronizes active session tables so existing TCP connections survive a failover without client reconnection.", "chapter": 14, "category": "ha"},
        ],
        15: [
            {"term": "diagnose debug flow", "definition": "FortiOS CLI tool that traces packet processing step-by-step through routing, policy match, NAT, and session handling.", "chapter": 15, "category": "cli"},
            {"term": "diagnose sniffer packet", "definition": "Built-in packet capture tool (tcpdump-equivalent) in FortiOS CLI. Usage: diagnose sniffer packet [intf] [filter] [verbosity]", "chapter": 15, "category": "cli"},
            {"term": "diagnose sys session list", "definition": "Shows all active sessions in FortiGate's session table with source/destination IPs, ports, protocol, NAT info, and policy ID.", "chapter": 15, "category": "cli"},
        ],
    }
    generic = [
        {"term": f"Chapter {chapter}", "definition": f"Study guide content for Chapter {chapter}. Generate flashcards with Claude API for detailed definitions.", "chapter": chapter, "category": "general"},
    ]
    return cards_by_chapter.get(chapter, generic)
