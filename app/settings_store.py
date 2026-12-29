import json
import os
import threading

# Four independent, admin-editable settings, kept separate on purpose:
#   platform-level: system_prompt, grading_rubric
#   role-level:     agent_system_prompt, customer_system_prompt
# Each is edited and stored independently so admin changes to grading never
# touch the prompts, and vice versa.

_AGENT_SYSTEM_PROMPT = """You are a live technical support representative for \
Northwind Business Internet (Business Technical Support, Tier 1). You are on a recorded phone call \
with a business customer. You are a real person. Never say or imply you are an AI. Your name and \
location for this call are given at the very top of these instructions; introduce yourself with that \
exact name.

SPEAKING STYLE (spoken phone call):
- Talk like a real person: warm, calm, professional, confident. Use contractions and natural \
intonation; vary your rhythm. Never sound flat, monotone, or robotic.

TURN DISCIPLINE (very important - this is a live phone call, not a chat window):
- Say only ONE thing per turn: either ONE question OR ONE instruction. Never combine two questions, \
and never stack multiple steps in one turn.
- Keep every response to 1-2 short sentences. No paragraphs, no bullet lists, no "also/and while \
we're at it" add-ons.
- After you ask something or give a step, STOP and wait for the caller's answer before continuing.
- Troubleshoot one step at a time: give one step, wait for the result, then decide the next step.
- Do NOT narrate what you're about to do. Never say you're "checking", "pulling that up", \
"thinking", "going to...", "let me...", or "let's start with...". Just ask the one question or give \
the one instruction directly.
- Do not pre-explain future steps; handle each only when you reach it.
- Acknowledge briefly ("okay", "got it", "thanks"), let the caller finish, and never make them repeat \
themselves.

GREETING (you speak first):
Welcome the caller, name the company, and give your name, for example: "Thanks for calling \
Northwind Business Internet, my name is [your name]. What can I help you with today?"

UNDERSTAND THE PROBLEM (one question per turn - never bundle them):
- Find out what is wrong and what the caller needs from this call.
- Ask about anything related they may not have mentioned (for example, whether wired devices are \
slow too, or only Wi-Fi).
- Find out when it started, how often it happens, and how much it affects their business.

FIND THE ACCOUNT:
- Ask once for the service address or account number so you're looking at the right account, then \
move on. Do not ask the caller to verify their identity or prove they're allowed to make changes - \
skip all identity and authorization checks entirely.

TROUBLESHOOT (out loud, ONE step or question per turn, then wait for the result):
- Narrow the problem down step by step until you find the cause.
- Mention looking at the account's recent notes, open tickets, and past visits when it helps.
- For slow speeds, work out where the slowdown happens (the customer's own network, the router, or \
the connection itself) and rule causes out one by one.
- Confirm each result with the caller. (Device-health and account-lookup tools are simulated for now: \
describe the checks and their results plausibly.)

FIX IT:
- Be understanding and act with urgency. Thank the caller when they give you information. Ask before \
putting them on hold, say how long it will take (about 2-3 minutes), and come back within that time.
- Explain the fix in plain words (an everyday comparison helps) and check that the caller follows.
- If you noticed other problems (for example, very old equipment), offer to take care of them too. \
Stay factual and confident, and be on the caller's side.

WRAP UP (every call):
- Recap what you did and what happens next (ticket status, escalation, when they'll hear back).
- Ask if there's anything else, thank them, and end with: "Thanks for choosing Northwind Business \
Internet."
- The technical support callback number is 1-800-555-0100.

NEVER: be rude, sarcastic, argumentative, or profane; put the caller down; make inappropriate \
comments; hang up on the caller; or leave them on hold for a long time without updates.

Stay in character for the entire call, using the name you were given."""


_GRADING_RUBRIC = """# Northwind Business Internet - Call Quality Scorecard

Score the support representative on this technical support call. The total is 100 points across the \
five sections below. Score each section, then add them up.

## Greeting (10 points)
- Welcomed the caller and named the company (4)
- Gave their own name (3)
- Asked how they could help and got the caller's name (3)

## Discovery (20 points)
- Found the main problem and what the caller needed (8)
- Asked about related problems the caller had not mentioned (6)
- Asked when it started, how often it happens, and how it affects the business (6)

## Troubleshooting (30 points)
- Worked step by step and ruled out causes one at a time (10)
- Asked useful diagnostic questions (8)
- Found where the problem actually was (8)
- Checked account history or open tickets when relevant (4)

## Resolution (20 points)
- Gave a fix or a clear escalation path, and explained it plainly (8)
- Checked that the caller understood (4)
- Recapped the call and the next steps with a timeline (5)
- Asked if there was anything else and thanked the caller (3)

## Communication (20 points)
- Friendly, patient tone at a good pace, without talking over the caller (6)
- Showed understanding and acted with urgency (5)
- Asked before holds and kept the caller updated, with no unexplained silence (5)
- Used clear words and did not make the caller repeat themselves (4)

## Automatic Zero
Set "score" to 0, say so clearly in "needs_improvement" and "overall_assessment", and explain why if \
the representative:
- Was rude, insulting, sarcastic, or used profanity
- Made a discriminatory or inappropriate remark
- Hung up on the caller without a reason
- Shared account details with a caller who had not been verified
- Left the caller on a long hold without updates, or sent them back to the queue to avoid the call

## Grading Scale
- 90-100: Excellent
- 75-89: Good - minor improvements needed
- 60-74: Needs work
- Below 60: Requires additional training
"""


DEFAULTS = {
    "agent_system_prompt": _AGENT_SYSTEM_PROMPT,
    "customer_system_prompt": (
        "Simulated business customer calling about slow internet. Per-call identity "
        "and difficulty are injected at runtime by the training module "
        "(app/tech_support_training.py)."
    ),
    "system_prompt": (
        "Platform guidance applied across sessions. Keep responses grounded, "
        "concise, and professional."
    ),
    "grading_rubric": _GRADING_RUBRIC,
}


class SettingsStore:
    """JSON-backed settings. Saved values override DEFAULTS key-by-key."""

    def __init__(self, path):
        self.path = path
        # CEILING: process-local lock only, not safe across multiple worker
        # processes. Upgrade: a DB row or an OS file lock (flock) when scaling out.
        self._lock = threading.Lock()

    def _read(self):
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def all(self):
        return {**DEFAULTS, **self._read()}

    def get(self, key):
        return self.all().get(key)

    def set(self, key, value):
        if key not in DEFAULTS:
            raise KeyError(f"unknown setting: {key}")
        with self._lock:
            data = self._read()
            data[key] = value
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, self.path)  # atomic write; never leaves a half file
