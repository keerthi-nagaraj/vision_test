#!/usr/bin/env python3
"""
Vision Test backend (Visual Acuity, Red Desaturation, and Color Vision tests).

FastMCP tools are served over streamable HTTP at /mcp, and a WebSocket at
/ws broadcasts every MCP tool call so the frontend can mirror agent-driven
test flows.

Key rules:
- "Start"/"restart" tools only run on explicit user request, never as
  auto-recovery from a "Session not found" error.
- Each test (visual acuity, red desaturation) has its own session store;
  "advance" tools cross-check the other store on a miss so a misrouted call
  names the correct tool instead of a bare "Session not found".
- Broadcasts only reach clients connected at send time, so start_test opens
  a browser tab if none is connected yet.
- Red desaturation's fade is a browser-only animation; record_eye_threshold
  can compute the threshold server-side from elapsed time since
  begin_eye_test, so a chat-only "stop" still works without a browser value.
- Active-test gating: initialize_session and restart_test only run while
  the UI is actually navigated to their target test (tracked via
  current_active_test, set by start_test). This stops a model from
  keyword-matching "start"/"go" and silently starting the wrong test in the
  background. get_current_page lets an agent check first.

Tool consolidation note: restart_test, initialize_session, and get_analysis
are each a single MCP tool that dispatches on a `test` argument to the same
per-test code paths (and the same broadcast "tool" names) that used to be
separate MCP tools (restart_test/restart_red_desaturation_test,
initialize_test_session/initialize_red_desaturation_session,
get_vision_analysis/get_red_desaturation_results). This only reduces the
number of exposed MCP tools — no business logic, error text, or broadcast
event names changed.
"""

from __future__ import annotations

import json
import random
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime
from threading import Thread
from typing import Dict, List, Optional

import uvicorn
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastmcp import FastMCP

from websocket_manager import manager

# ==================== CONSTANTS ====================

FRONTEND_BASE_URL = "http://localhost:5173"

ACCURACY_THRESHOLD_LOW = 70
ACCURACY_THRESHOLD_OVERALL = 85
ACCURACY_THRESHOLD_HIGH = 80

ERROR_COUNT_HIGH = 4
ERROR_COUNT_LOW_LARGE = 2
ERROR_COUNT_LOW_MEDIUM = 2
ERROR_COUNT_LOW_SMALL = 3

SCORE_HIGH_ISSUE = 3
SCORE_MODERATE_ISSUE = 2
SCORE_MINOR_ISSUE = 1
SCORE_NORMAL_HIGH = 4
SCORE_NORMAL_MEDIUM = 3
SCORE_NORMAL_LOW = 2

COMBINED_VISION_CUTOFF = 3
RECOMMENDATION_THRESHOLD_LOW = 60
RECOMMENDATION_THRESHOLD_EXCELLENT = 85

QUESTIONS_PER_SIZE_GROUP = 5
QUESTION_TIMER_DURATION = 5000
PERCENTAGE_MULTIPLIER = 100

SIZE_RANGES = {
    "large": {"min": 100, "max": 120},
    "medium": {"min": 60, "max": 80},
    "small": {"min": 20, "max": 50},
}

LETTERS = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
NUMBERS = list("0123456789")
WORDS = ["CAT", "DOG", "BOOK", "HOUSE", "PHONE", "TREE", "FISH", "BIRD", "STAR", "MOON"]
SHAPES = ["○", "□", "△", "☆"]
OBJECTS = [
    {"display": "🍎", "answer": "apple"}, {"display": "🍌", "answer": "banana"},
    {"display": "🍇", "answer": "grapes"}, {"display": "🍊", "answer": "orange"},
    {"display": "🐶", "answer": "dog"}, {"display": "🐱", "answer": "cat"},
    {"display": "🦁", "answer": "lion"}, {"display": "🐯", "answer": "tiger"},
    {"display": "🐘", "answer": "elephant"}, {"display": "🦜", "answer": "parrot"},
    {"display": "🦉", "answer": "owl"}, {"display": "🚗", "answer": "car"},
    {"display": "📱", "answer": "phone"}, {"display": "📚", "answer": "book"},
    {"display": "⚽", "answer": "ball"}, {"display": "🕐", "answer": "clock"},
]
SHAPE_ANSWERS = {"○": "circle", "□": "square", "△": "triangle", "☆": "star"}

RD_SATURATION_START = 100
RD_SATURATION_DECREMENT = 1
RD_SATURATION_MIN = 0
RD_INTERVAL_DURATION_MS = 150
RD_DIFF_THRESHOLD_NORMAL = 10
RD_DIFF_THRESHOLD_MILD = 20

ISHIHARA_PLATE_COUNT = 6
ISHIHARA_NUMBER_MIN = 10
ISHIHARA_NUMBER_MAX = 100
ISHIHARA_SCORE_THRESHOLD_NORMAL = 80

TRITAN_TOTAL_ROUNDS = 6
TRITAN_SHAPES = ["butterfly", "cat", "fish", "triangle", "circle", "square", "star"]
TRITAN_SCORE_NORMAL = 80
TRITAN_SCORE_MILD = 50

HUE_CAP_COUNT = 6
HUE_ACCURACY_THRESHOLD_NORMAL = 80
HUE_ACCURACY_THRESHOLD_MILD = 60

TEST_PAGES = {
    "menu": "/",
    "visual_acuity": "/visualacuity",
    "red_desaturation": "/red-desaturation",
    "colorvision": "/colorvision",
    "ishihara": "/ishihara",
    "tritan": "/tritan",
    "hue": "/hue",
}
AVAILABLE_TESTS = [
    {"test": "visual_acuity", "name": "Visual Acuity Test",
     "description": "15 timed questions of shrinking letters, numbers, words, shapes, and objects."},
    {"test": "red_desaturation", "name": "Red Desaturation Test",
     "description": "Fades a red circle per eye to check for asymmetry between them."},
    {"test": "colorvision", "name": "Color Vision Tests",
     "description": "Menu of Ishihara, Tritan, and Hue arrangement color vision tests."},
]
COLOR_VISION_TESTS = [
    {"test": "ishihara", "name": "Ishihara Test",
     "description": "Classic color blindness test using dotted plates with hidden numbers."},
    {"test": "tritan", "name": "Tritan Test",
     "description": "Blue-yellow color blindness detection test."},
    {"test": "hue", "name": "Hue Test",
     "description": "Color discrimination test — arrange caps in hue order."},
]


# ==================== DATA MODELS ====================


@dataclass
class SizeGroupStats:
    total: int = 0
    correct: int = 0
    incorrect: int = 0
    accuracy: float = 0


@dataclass
class RedDesaturationSession:
    current_eye: str = "left"
    left_threshold: Optional[int] = None
    right_threshold: Optional[int] = None
    test_finished: bool = False
    test_started: str = field(default_factory=lambda: datetime.now().isoformat())
    # Server-time timestamp set by begin_eye_test when the fade for the
    # CURRENT eye starts; reset to None after each eye is recorded. Lets a
    # chat-only "stop" compute a threshold without the browser reporting one.
    eye_test_started_at: Optional[float] = None


@dataclass
class IshiharaSession:
    plates: List[dict] = field(default_factory=list)
    current_plate_index: int = 0
    answers: List[str] = field(default_factory=list)
    test_finished: bool = False
    test_started: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class TritanSession:
    rounds: List[str] = field(default_factory=list)
    current_round: int = 0
    results: List[dict] = field(default_factory=list)
    test_finished: bool = False
    test_started: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class HueSession:
    correct_order: List[dict] = field(default_factory=list)
    display_caps: List[dict] = field(default_factory=list)
    start_anchor_id: int = 0
    end_anchor_id: int = 0
    submitted_order: Optional[List[int]] = None
    test_finished: bool = False
    test_started: str = field(default_factory=lambda: datetime.now().isoformat())


# Global state
test_sessions: Dict[str, dict] = {}
red_desaturation_sessions: Dict[str, RedDesaturationSession] = {}
ishihara_sessions: Dict[str, IshiharaSession] = {}
tritan_sessions: Dict[str, TritanSession] = {}
hue_sessions: Dict[str, HueSession] = {}

SESSION_STORES: Dict[str, dict] = {
    "visual_acuity": test_sessions,
    "red_desaturation": red_desaturation_sessions,
    "ishihara": ishihara_sessions,
    "tritan": tritan_sessions,
    "hue": hue_sessions,
}

SESSION_TOOL_HINTS: Dict[str, str] = {
    "visual_acuity": "get_question, submit_answer, or get_results",
    "red_desaturation": "begin_eye_test, record_eye_threshold, or get_analysis",
    "ishihara": "get_ishihara_plate, submit_ishihara_answer, or get_analysis",
    "tritan": "get_tritan_round, submit_tritan_answer, or get_analysis",
    "hue": "get_hue_puzzle, submit_hue_arrangement, or get_analysis",
}

# Which test the UI is currently navigated to ("visual_acuity",
# "red_desaturation", or None). Set only by start_test(); read by the
# initialize_session/restart_test dispatchers to refuse acting on a test
# that isn't actually on screen.
current_active_test: Optional[str] = None

mcp = FastMCP("vision-test")


# ==================== SHARED HELPERS ====================


def ensure_browser_open(page: str) -> bool:
    """Open a browser tab at `page` if no frontend client is connected yet,
    since broadcasts aren't replayed to late joiners. Returns whether it did."""
    if manager.connections:
        return False
    Thread(target=lambda: webbrowser.open(f"{FRONTEND_BASE_URL}{page}"), daemon=True).start()
    return True


async def emit(tool: str, session_id: Optional[str], payload: dict) -> dict:
    """Broadcast an MCP tool call to all connected frontend clients, then
    return the same payload — the single return path every tool below uses."""
    await manager.broadcast({
        "type": "mcp_tool",
        "tool": tool,
        "sessionId": session_id,
        "payload": payload,
        "timestamp": datetime.now().isoformat(),
    })
    return payload


def missing_session_error(session_id: str, this_test: str) -> dict:
    """"Session not found" error for `this_test`, naming the correct tool if
    the session_id actually belongs to another test's store."""
    for test_name, store in SESSION_STORES.items():
        if test_name != this_test and session_id in store:
            return {"error": (
                f"Session not found in the {this_test.replace('_', ' ')} test. This "
                f"session_id belongs to a {test_name.replace('_', ' ')} test instead — call "
                f"{SESSION_TOOL_HINTS[test_name]}, not {this_test.replace('_', ' ')} tools."
            )}
    return {"error": "Session not found"}


def wrong_active_test_error(tool_name: str, required_test: str) -> dict:
    """Error for an initialize/restart call while the UI is on a different
    test (or no test). Tells the agent to navigate first, retry."""
    return {"error": (
        f"Cannot run {tool_name} — the UI is not navigated to the "
        f"{required_test} test (active test: {current_active_test!r}). "
        f"Call start_test(test={required_test!r}) first, wait for "
        f"{TEST_PAGES[required_test]} to load, then retry. Don't infer the "
        "test from a keyword like \"start\"/\"red\"/\"visual\" alone."
    )}


def require_active_test(required_test: str, tool_name: str) -> Optional[dict]:
    """Return an error dict if the UI isn't navigated to `required_test`,
    else None. Used to gate initialize/restart dispatch branches."""
    if current_active_test != required_test:
        return wrong_active_test_error(tool_name, required_test)
    return None


# ==================== HELPERS: VISUAL ACUITY ====================


def generate_session_id() -> str:
    return f"session_{datetime.now().timestamp()}_{random.randint(1000, 9999)}"


def generate_questions() -> List[dict]:
    questions: List[dict] = []
    categories = ["letter", "number", "word", "shape", "object"]

    for size_group, size_range in SIZE_RANGES.items():
        group_questions = []
        for _ in range(QUESTIONS_PER_SIZE_GROUP):
            category = random.choice(categories)
            if category == "letter":
                display = random.choice(LETTERS)
                answer = display.lower()
            elif category == "number":
                display = random.choice(NUMBERS)
                answer = display
            elif category == "word":
                display = random.choice(WORDS)
                answer = display.lower()
            elif category == "shape":
                display = random.choice(SHAPES)
                answer = SHAPE_ANSWERS[display]
            else:
                obj = random.choice(OBJECTS)
                display, answer = obj["display"], obj["answer"]

            group_questions.append({
                "display": display,
                "answer": answer,
                "size": random.randint(size_range["min"], size_range["max"]),
                "size_group": size_group,
                "category": category,
            })
        random.shuffle(group_questions)
        questions.extend(group_questions)

    return questions


def calculate_overall_accuracy(session_id: str) -> float:
    session = test_sessions.get(session_id)
    if not session or session["total_questions"] == 0:
        return 0
    return round((session["correct_answers"] / session["total_questions"]) * PERCENTAGE_MULTIPLIER)


def get_average_response_time(session_id: str) -> float:
    times = test_sessions.get(session_id, {}).get("response_times") or []
    return round(sum(times) / len(times)) if times else 0


def get_vision_category(session_id: str) -> str:
    if session_id not in test_sessions:
        return "Unknown"

    stats = test_sessions[session_id]["size_group_stats"]
    large, medium, small = stats["large"], stats["medium"], stats["small"]
    overall_accuracy = calculate_overall_accuracy(session_id)

    hyperopia = SCORE_HIGH_ISSUE * (large.accuracy < ACCURACY_THRESHOLD_LOW) \
        + SCORE_MODERATE_ISSUE * (large.incorrect >= ERROR_COUNT_HIGH) \
        + SCORE_MINOR_ISSUE * (large.accuracy < medium.accuracy)

    myopia = SCORE_HIGH_ISSUE * (small.accuracy < ACCURACY_THRESHOLD_LOW) \
        + SCORE_MODERATE_ISSUE * (small.incorrect >= ERROR_COUNT_HIGH) \
        + SCORE_MINOR_ISSUE * (small.accuracy < medium.accuracy)

    general_weakness = SCORE_MODERATE_ISSUE * (medium.accuracy < ACCURACY_THRESHOLD_LOW) \
        + SCORE_MODERATE_ISSUE * (medium.incorrect >= ERROR_COUNT_HIGH)

    normal_vision = SCORE_NORMAL_HIGH * (overall_accuracy >= ACCURACY_THRESHOLD_OVERALL) \
        + SCORE_NORMAL_MEDIUM * (
            large.accuracy >= ACCURACY_THRESHOLD_HIGH
            and medium.accuracy >= ACCURACY_THRESHOLD_HIGH
            and small.accuracy >= ACCURACY_THRESHOLD_LOW
        ) \
        + SCORE_NORMAL_LOW * (
            large.incorrect <= ERROR_COUNT_LOW_LARGE
            and medium.incorrect <= ERROR_COUNT_LOW_MEDIUM
            and small.incorrect <= ERROR_COUNT_LOW_SMALL
        )

    scores = {
        "Possible Hyperopia (Farsightedness)": hyperopia,
        "Possible Myopia (Nearsightedness)": myopia,
        "General Vision Weakness": general_weakness,
        "Normal Vision": normal_vision,
    }
    vision_category = max(scores, key=scores.get)

    combined = [name for name, score in (
        ("Hyperopia", hyperopia), ("Myopia", myopia), ("General Vision Weakness", general_weakness),
    ) if score >= COMBINED_VISION_CUTOFF]

    if len(combined) >= 2:
        return f"Possible Combined Vision Issues ({' + '.join(combined)})"
    return vision_category


def generate_fallback_recommendations(session_id: str) -> List[str]:
    if session_id not in test_sessions:
        return []

    stats = test_sessions[session_id]["size_group_stats"]
    large_acc, medium_acc, small_acc = stats["large"].accuracy, stats["medium"].accuracy, stats["small"].accuracy
    overall = calculate_overall_accuracy(session_id)


    recs = []
    if large_acc < RECOMMENDATION_THRESHOLD_LOW:
        recs.append("Difficulty with large targets detected - possible distance vision issue. "
                     "Consider consulting an eye specialist.")
    if small_acc < RECOMMENDATION_THRESHOLD_LOW:
        recs.append("Difficulty with small-size recognition detected - possible near vision weakness. "
                     "May indicate myopia or need for reading glasses.")
    if medium_acc < RECOMMENDATION_THRESHOLD_LOW:
        recs.append("Consistent errors in normal vision range detected - general visual clarity issue "
                     "recommended for evaluation.")
    if overall >= RECOMMENDATION_THRESHOLD_EXCELLENT:
        recs.append("Excellent overall vision performance. Continue with regular eye check-ups.")
    if not recs:
        recs.append("Your vision performance shows mixed results. A comprehensive eye examination is recommended.")
    return recs


def build_test_result(session_id: str) -> dict:
    session = test_sessions[session_id]
    stats = session["size_group_stats"]
    return {
        "sessionId": session_id,
        "totalQuestions": session["total_questions"],
        "correctAnswers": session["correct_answers"],
        "incorrectAnswers": session["incorrect_answers"],
        "overallAccuracy": calculate_overall_accuracy(session_id),
        **{
            group: {
                "total": s.total, "correct": s.correct,
                "incorrect": s.incorrect, "accuracy": s.accuracy,
            }
            for group, s in stats.items()
        },
        "averageResponseTime": get_average_response_time(session_id),
        "visionCategory": get_vision_category(session_id),
        "recommendations": generate_fallback_recommendations(session_id),
        "timestamp": datetime.now().isoformat(),
    }


# ==================== HELPERS: RED DESATURATION ====================


def get_red_desaturation_inference(difference: int) -> dict:
    if difference < RD_DIFF_THRESHOLD_NORMAL:
        return {"status": "Normal", "recommendation": "No significant red desaturation detected."}
    if difference < RD_DIFF_THRESHOLD_MILD:
        return {"status": "Mild Asymmetry",
                "recommendation": "Mild difference detected between eyes. Monitor vision changes."}
    return {"status": "Significant Asymmetry",
            "recommendation": "Consider a professional eye examination for optic nerve assessment."}


def build_red_desaturation_result(session_id: str) -> dict:
    session = red_desaturation_sessions[session_id]
    difference = abs((session.left_threshold or 0) - (session.right_threshold or 0))
    return {
        "sessionId": session_id,
        "leftThreshold": session.left_threshold,
        "rightThreshold": session.right_threshold,
        "difference": difference,
        "timestamp": datetime.now().isoformat(),
        **get_red_desaturation_inference(difference),
    }


def compute_elapsed_threshold(started_at: float) -> int:
    """Saturation % showing now for a fade that began at `started_at`,
    using the same decay constants the browser animates with."""
    elapsed_ms = (datetime.now().timestamp() - started_at) * 1000
    decayed = int(elapsed_ms // RD_INTERVAL_DURATION_MS) * RD_SATURATION_DECREMENT
    return max(RD_SATURATION_MIN, RD_SATURATION_START - decayed)


# ==================== HELPERS: ISHIHARA ====================


def generate_ishihara_plates() -> List[dict]:
    plates: List[dict] = []
    for _ in range(ISHIHARA_PLATE_COUNT):
        num = random.randint(ISHIHARA_NUMBER_MIN, ISHIHARA_NUMBER_MAX - 1)
        plates.append({"number": num, "expected": str(num)})
    return plates


def calculate_ishihara_score(session: IshiharaSession) -> int:
    if not session.plates:
        return 0
    correct = sum(
    1 for i, plate in enumerate(session.plates)
    if i < len(session.answers) and session.answers[i].strip() == plate["expected"]
   )
    return round((correct / len(session.plates)) * PERCENTAGE_MULTIPLIER)


def get_ishihara_diagnosis(score: int) -> str:
    if score >= ISHIHARA_SCORE_THRESHOLD_NORMAL:
        return "Normal Color Vision"
    return "Possible Color Vision Deficiency"


def get_ishihara_inference(score: int) -> str:
    if score >= ISHIHARA_SCORE_THRESHOLD_NORMAL:
        return "Your color vision appears normal based on the test."
    return "Your responses suggest a possible color vision deficiency."


def get_ishihara_recommendation(score: int) -> str:
    if score >= ISHIHARA_SCORE_THRESHOLD_NORMAL:
        return "No further action needed."
    return "Consider consulting an eye care professional for a detailed assessment."


def build_ishihara_result(session_id: str) -> dict:
    session = ishihara_sessions[session_id]
    score = calculate_ishihara_score(session)
    correct = sum(
        1 for i, plate in enumerate(session.plates)
        if i < len(session.answers) and session.answers[i].strip() == plate["expected"]
    )
    answered = sum(1 for answer in session.answers if answer.strip())
    unanswered = max(len(session.plates) - answered, 0)
    plate_results = [
        {
            "plateNumber": i + 1,
            "expected": plate["expected"],
            "userAnswer": session.answers[i] if i < len(session.answers) else "",
            "correct": (session.answers[i] if i < len(session.answers) else "").strip() == plate["expected"],
        }
        for i, plate in enumerate(session.plates)
    ]
    return {
        "sessionId": session_id,
        "totalPlates": len(session.plates),
        "answeredQuestions": answered,
        "unansweredQuestions": unanswered,
        "correctAnswers": correct,
        "score": score,
        "accuracy": score,
        "diagnosis": get_ishihara_diagnosis(score),
        "inference": get_ishihara_inference(score),
        "recommendation": get_ishihara_recommendation(score),
        "plates": plate_results,
        "timestamp": datetime.now().isoformat(),
    }


# ==================== HELPERS: TRITAN ====================


def shuffle_list(items: List[str]) -> List[str]:
    shuffled = items[:]
    random.shuffle(shuffled)
    return shuffled


def generate_tritan_rounds() -> List[str]:
    return shuffle_list(TRITAN_SHAPES)[:TRITAN_TOTAL_ROUNDS]


def check_tritan_answer(user_answer: str, target_shape: str) -> bool:
    return target_shape.lower() in user_answer.strip().lower()


def calculate_tritan_score(session: TritanSession) -> int:
    if not session.results:
        return 0
    correct = sum(1 for r in session.results if r["correct"])
    return round((correct / len(session.results)) * PERCENTAGE_MULTIPLIER)


def get_tritan_diagnosis(score: int) -> str:
    if score >= TRITAN_SCORE_NORMAL:
        return "Normal Tritan Vision"
    if score >= TRITAN_SCORE_MILD:
        return "Mild Tritan Deficiency"
    return "Strong Tritan Deficiency"


def build_tritan_result(session_id: str) -> dict:
    session = tritan_sessions[session_id]
    score = calculate_tritan_score(session)
    correct = sum(1 for r in session.results if r["correct"])
    return {
        "sessionId": session_id,
        "totalRounds": TRITAN_TOTAL_ROUNDS,
        "correctAnswers": correct,
        "score": score,
        "diagnosis": get_tritan_diagnosis(score),
        "rounds": session.results,
        "timestamp": datetime.now().isoformat(),
    }


# ==================== HELPERS: HUE ====================


def generate_hue_spectrum(count: int) -> List[dict]:
    caps: List[dict] = []
    for i in range(count):
        hue = (360 / count) * i
        caps.append({"id": i + 1, "hue": hue, "hex": f"hsl({hue:.0f}, 90%, 55%)"})
    return caps


def generate_hue_puzzle() -> tuple[List[dict], List[dict], int, int]:
    full_spectrum = generate_hue_spectrum(HUE_CAP_COUNT)
    start_index = random.randint(0, len(full_spectrum) - 1)
    rotated = full_spectrum[start_index:] + full_spectrum[:start_index]
    correct_order = [dict(cap) for cap in rotated]
    start_anchor = correct_order[0]
    end_anchor = correct_order[-1]
    middle = correct_order[1:-1][:]
    random.shuffle(middle)
    display_caps = [start_anchor, *middle, end_anchor]
    return correct_order, display_caps, start_anchor["id"], end_anchor["id"]


def calculate_max_hue_error(cap_count: int) -> int:
    """Maximum possible sum of positional errors for `cap_count` ordered caps.

    This is reached by the reverse order and equals floor(n² / 2). Using the
    real maximum makes Hue accuracy a true 0-100 scale instead of relying on an
    arbitrary multiplier.
    """
    return (cap_count * cap_count) // 2


def calculate_hue_score(correct_order: List[dict], submitted_order: List[int]) -> tuple[float, int, str]:
    id_to_cap = {cap["id"]: cap for cap in correct_order}
    submitted_caps = [id_to_cap[cid] for cid in submitted_order if cid in id_to_cap]

    total_error = 0
    for i, cap in enumerate(submitted_caps):
        correct_index = next(j for j, c in enumerate(correct_order) if c["id"] == cap["id"])
        total_error += abs(correct_index - i)

    max_error = calculate_max_hue_error(len(correct_order))
    accuracy = max(0, 100 - (total_error / max_error) * 100) if max_error else 0

    if accuracy >= HUE_ACCURACY_THRESHOLD_NORMAL:
        diagnosis = "Normal Color Vision"
    elif accuracy >= HUE_ACCURACY_THRESHOLD_MILD:
        diagnosis = "Mild Color Discrimination Difficulty"
    else:
        diagnosis = "Possible Color Vision Deficiency"

    return round(accuracy, 1), total_error, diagnosis


def build_hue_result(session_id: str) -> dict:
    session = hue_sessions[session_id]
    if session.submitted_order is None:
        return {"error": "Test not finished yet — arrangement not submitted"}

    accuracy, tes, diagnosis = calculate_hue_score(session.correct_order, session.submitted_order)
    return {
        "sessionId": session_id,
        "accuracy": accuracy,
        "tesScore": tes,
        "diagnosis": diagnosis,
        "submittedOrder": session.submitted_order,
        "correctOrder": [cap["id"] for cap in session.correct_order],
        "correctOrderCaps": session.correct_order,
        "timestamp": datetime.now().isoformat(),
    }


# ==================== MCP TOOLS: NAVIGATION ====================


@mcp.tool
async def start_test(test: str = "menu") -> dict:
    """Switch the UI to a specific test's landing page, or to the test menu.

    Valid values: "menu", "visual_acuity", "red_desaturation", "colorvision",
    "ishihara", "tritan", "hue".

    Use a specific test name only when the user names that test. If they
    ask for a color vision test generally without naming one, use
    test="colorvision" so they can choose Ishihara, Tritan, or Hue — don't
    guess. If they ask for an eye test generally without naming one, use
    test="menu" so they can choose — don't guess.

    Only navigates to a landing page; does not start generating questions.
    Each test's session only initializes once this has navigated to that
    same test — call this first, then initialize_session.
    Never call initialize_session for the other test just because it
    happens to be the currently active page.

    Opens a browser tab automatically if none is connected yet (broadcasts
    aren't replayed to late-joining clients), so give the page a moment to
    load before calling initialize_session.
    """
    page = TEST_PAGES.get(test)
    if page is None:
        return await emit("start_test", None, {
            "error": f"Unknown test '{test}'. Valid tests: {sorted(TEST_PAGES)}",
            "tests": AVAILABLE_TESTS,
            "colorVisionTests": COLOR_VISION_TESTS,
        })

    global current_active_test
    current_active_test = test if test not in ("menu", "colorvision") else (test if test == "colorvision" else None)

    result = {"test": test, "page": page}
    if test == "menu":
        result["tests"] = AVAILABLE_TESTS
    if test == "colorvision":
        result["colorVisionTests"] = COLOR_VISION_TESTS
    await emit("start_test", None, result)

    browser_opened = ensure_browser_open(page)
    return {
        **result,
        "success": True,
        "browserOpened": browser_opened,
        "message": (
            f"UI clients ({len(manager.connections)} connected) navigated to {page}."
            + (" No client was connected, so a browser tab was opened — wait a "
               "moment for it to connect before calling initialize_session."
               if browser_opened else "")
        ),
    }


@mcp.tool
async def get_current_page() -> dict:
    """Report which test the UI is currently navigated to.

    Returns {"activeTest": <test name or None>, "page": <path>}. Call this
    before initialize_session whenever you're unsure which test's intro
    screen is actually on screen, instead of guessing from a keyword.
    """
    if current_active_test and current_active_test in TEST_PAGES:
        page = TEST_PAGES[current_active_test]
    else:
        page = TEST_PAGES["menu"]
    return {"activeTest": current_active_test, "page": page}


@mcp.tool
async def restart_test(test: str, session_id: Optional[str] = None) -> dict:
    """Reset a test's UI back to its instructions/title screen.

    `test` must be one of: "visual_acuity", "red_desaturation", "ishihara",
    "tritan", "hue" — call for whichever test the user asks to
    restart/redo/retake. Does not begin the test itself — use
    initialize_session for that.

    Only works while the UI is already on that test's page. For
    red_desaturation, do NOT call this when the user is just confirming
    readiness for the right eye (e.g. "ok", "go") after the left eye
    finished — that's a normal transition, not a restart, and this would
    delete the in-progress session.
    """
    if test == "visual_acuity":
        if err := require_active_test("visual_acuity", "restart_test"):
            return await emit("restart_test", session_id, err)
        if session_id:
            test_sessions.pop(session_id, None)
        return await emit("restart_test", session_id, {"message": "Test restarted, showing instructions"})

    if test == "red_desaturation":
        if err := require_active_test("red_desaturation", "restart_red_desaturation_test"):
            return await emit("restart_red_desaturation_test", session_id, err)
        if session_id:
            red_desaturation_sessions.pop(session_id, None)
        return await emit("restart_red_desaturation_test", session_id,
                           {"message": "Red desaturation test restarted, showing instructions"})

    if test == "ishihara":
        if err := require_active_test("ishihara", "restart_ishihara_test"):
            return await emit("restart_ishihara_test", session_id, err)
        if session_id:
            ishihara_sessions.pop(session_id, None)
        return await emit("restart_ishihara_test", session_id,
                           {"message": "Ishihara test restarted, showing instructions"})

    if test == "tritan":
        if err := require_active_test("tritan", "restart_tritan_test"):
            return await emit("restart_tritan_test", session_id, err)
        if session_id:
            tritan_sessions.pop(session_id, None)
        return await emit("restart_tritan_test", session_id,
                           {"message": "Tritan test restarted, showing instructions"})

    if test == "hue":
        if err := require_active_test("hue", "restart_hue_test"):
            return await emit("restart_hue_test", session_id, err)
        if session_id:
            hue_sessions.pop(session_id, None)
        return await emit("restart_hue_test", session_id,
                           {"message": "Hue test restarted, showing instructions"})

    return await emit("restart_test", session_id,
                       {"error": f"Unknown test '{test}'. Valid tests: visual_acuity, red_desaturation, ishihara, tritan, hue"})


@mcp.tool
async def initialize_session(test: str, session_id: Optional[str] = None) -> dict:
    """Start a brand-new session for the given test.

    `test` must be "visual_acuity", "red_desaturation", "ishihara", "tritan",
    or "hue". ONLY call when the user explicitly asks to start/begin that test.

    Only succeeds once start_test(test=...) has already navigated the UI
    there and the page has loaded. On an "active test" mismatch error, call
    start_test(test=...) first and retry — never call this for the OTHER
    test just because that's the active page.

    For visual_acuity: begins generating questions immediately.
    For red_desaturation: puts the UI on the "cover your other eye" screen
    for the left eye only — it does not start the fade. Call begin_eye_test
    (same session_id) once the user says they're ready. Call exactly ONCE
    per attempt — between the left and right eye, do NOT call this again;
    call begin_eye_test again with the same session_id instead. Calling
    this mid-test orphans the in-progress session.
    For ishihara: generates plates and shows the first plate.
    For tritan: generates rounds and shows the first shape plate.
    For hue: generates the color cap puzzle for arrangement.

    Do NOT call this to auto-recover from a "Session not found" error —
    report the error and wait for the user to ask to restart.
    """
    if test == "visual_acuity":
        if err := require_active_test("visual_acuity", "initialize_test_session"):
            return await emit("initialize_test_session", session_id, err)

        session_id = session_id or generate_session_id()
        questions = generate_questions()
        test_sessions[session_id] = {
            "questions": questions,
            "current_question_index": 0,
            "total_questions": 0,
            "correct_answers": 0,
            "incorrect_answers": 0,
            "response_times": [],
            "size_group_stats": {g: SizeGroupStats() for g in SIZE_RANGES},
            "test_started": datetime.now().isoformat(),
            "test_finished": False,
        }
        return await emit("initialize_test_session", session_id, {
            "sessionId": session_id,
            "totalQuestions": len(questions),
            "questionTimerDurationMs": QUESTION_TIMER_DURATION,
        })

    if test == "red_desaturation":
        if err := require_active_test("red_desaturation", "initialize_red_desaturation_session"):
            return await emit("initialize_red_desaturation_session", session_id, err)

        session_id = session_id or generate_session_id()
        red_desaturation_sessions[session_id] = RedDesaturationSession()
        return await emit("initialize_red_desaturation_session", session_id, {
            "sessionId": session_id,
            "currentEye": "left",
            "saturationStart": RD_SATURATION_START,
            "saturationDecrement": RD_SATURATION_DECREMENT,
            "saturationMin": RD_SATURATION_MIN,
            "intervalDurationMs": RD_INTERVAL_DURATION_MS,
        })

    if test == "ishihara":
        if err := require_active_test("ishihara", "initialize_ishihara_session"):
            return await emit("initialize_ishihara_session", session_id, err)

        session_id = session_id or generate_session_id()
        plates = generate_ishihara_plates()
        ishihara_sessions[session_id] = IshiharaSession(plates=plates)
        first = plates[0]
        return await emit("initialize_ishihara_session", session_id, {
            "sessionId": session_id,
            "totalPlates": len(plates),
            "plateNumber": 1,
            "number": first["number"],
        })

    if test == "tritan":
        if err := require_active_test("tritan", "initialize_tritan_session"):
            return await emit("initialize_tritan_session", session_id, err)

        session_id = session_id or generate_session_id()
        rounds = generate_tritan_rounds()
        tritan_sessions[session_id] = TritanSession(rounds=rounds)
        return await emit("initialize_tritan_session", session_id, {
            "sessionId": session_id,
            "totalRounds": TRITAN_TOTAL_ROUNDS,
            "roundNumber": 1,
            "shape": rounds[0],
        })

    if test == "hue":
        if err := require_active_test("hue", "initialize_hue_session"):
            return await emit("initialize_hue_session", session_id, err)

        session_id = session_id or generate_session_id()
        correct_order, display_caps, start_id, end_id = generate_hue_puzzle()
        hue_sessions[session_id] = HueSession(
            correct_order=correct_order,
            display_caps=display_caps,
            start_anchor_id=start_id,
            end_anchor_id=end_id,
        )
        return await emit("initialize_hue_session", session_id, {
            "sessionId": session_id,
            "caps": display_caps,
            "startAnchorId": start_id,
            "endAnchorId": end_id,
            "totalCaps": HUE_CAP_COUNT,
        })

    return await emit("initialize_session", session_id,
                       {"error": f"Unknown test '{test}'. Valid tests: visual_acuity, red_desaturation, ishihara, tritan, hue"})


# ==================== MCP TOOLS: VISUAL ACUITY ====================


@mcp.tool
async def get_question(session_id: str) -> dict:
    """Get the next question for an active VISUAL ACUITY test session only.

    Not for red desaturation — that test uses begin_eye_test /
    record_eye_threshold instead, and a red-desaturation session_id here
    always returns "Session not found".

    On "Session not found", report it — don't auto-call initialize_session
    to recover.
    """
    if session_id not in test_sessions:
        return await emit("get_question", session_id, missing_session_error(session_id, "visual_acuity"))

    session = test_sessions[session_id]
    index = session["current_question_index"]
    if index >= len(session["questions"]):
        return await emit("get_question", session_id, {"finished": True, "message": "Test completed"})

    q = session["questions"][index]
    return await emit("get_question", session_id, {
        "questionNumber": index + 1,
        "display": q["display"],
        "size": q["size"],
        "sizeGroup": q["size_group"],
        "category": q["category"],
        "shownAt": datetime.now().timestamp() * 1000,
    })


@mcp.tool
async def submit_answer(session_id: str, user_answer: str, response_time_ms: float, timeout: bool = False) -> dict:
    """Submit an answer for the current VISUAL ACUITY test question only.

    Not for red desaturation — use begin_eye_test / record_eye_threshold
    there instead.

    On "Session not found", report it — don't auto-call initialize_session
    to recover.
    """
    if session_id not in test_sessions:
        return await emit("submit_answer", session_id, missing_session_error(session_id, "visual_acuity"))

    session = test_sessions[session_id]
    index = session["current_question_index"]
    if index >= len(session["questions"]):
        return await emit("submit_answer", session_id, {"error": "No more questions"})

    question = session["questions"][index]
    correct = False if timeout else question["answer"].lower() in user_answer.strip().lower()

    session["total_questions"] += 1
    session["response_times"].append(response_time_ms)

    stats = session["size_group_stats"][question["size_group"]]
    stats.total += 1
    if correct:
        session["correct_answers"] += 1
        stats.correct += 1
    else:
        session["incorrect_answers"] += 1
        stats.incorrect += 1
    stats.accuracy = round((stats.correct / stats.total) * PERCENTAGE_MULTIPLIER)
    session["current_question_index"] += 1

    remaining = len(session["questions"]) - session["current_question_index"]
    return await emit("submit_answer", session_id, {
        "correct": correct,
        "questionsAnswered": session["total_questions"],
        "questionsRemaining": remaining,
        "finished": remaining == 0,
    })


@mcp.tool
async def complete_test(session_id: str) -> dict:
    """Complete the visual acuity test and return full results with vision analysis."""
    if session_id not in test_sessions:
        return await emit("complete_test", session_id, missing_session_error(session_id, "visual_acuity"))
    test_sessions[session_id]["test_finished"] = True
    return await emit("complete_test", session_id, build_test_result(session_id))


@mcp.tool
async def get_results(session_id: str) -> dict:
    """Get results for a completed visual acuity test session."""
    if session_id not in test_sessions:
        return await emit("get_results", session_id, missing_session_error(session_id, "visual_acuity"))
    if not test_sessions[session_id]["test_finished"]:
        return await emit("get_results", session_id, {"error": "Test not finished yet"})
    return await emit("get_results", session_id, build_test_result(session_id))


# ==================== MCP TOOLS: RED DESATURATION ====================


@mcp.tool
async def begin_eye_test(session_id: str) -> dict:
    """Begin the saturation fade for the CURRENT eye — the chat/voice
    equivalent of clicking "I'm Ready" or pressing SPACE.

    TRIGGER WORDS: "start"/"ready"/"go" while the "cover your eye" screen is
    showing. Not for the first step of the whole test (that's
    initialize_session) — only after that screen is already up. Call again
    (same session_id) for the second eye.

    Once running, when the user says "stop"/"now"/"there", call
    record_eye_threshold with NO `threshold` argument — the server computes
    it from elapsed time. Never ask the user to report a percentage
    themselves.
    """
    if session_id not in red_desaturation_sessions:
        return await emit("begin_eye_test", session_id, missing_session_error(session_id, "red_desaturation"))

    session = red_desaturation_sessions[session_id]
    session.eye_test_started_at = datetime.now().timestamp()
    return await emit("begin_eye_test", session_id, {
        "sessionId": session_id,
        "eye": session.current_eye,
        "saturationStart": RD_SATURATION_START,
        "saturationDecrement": RD_SATURATION_DECREMENT,
        "saturationMin": RD_SATURATION_MIN,
        "intervalDurationMs": RD_INTERVAL_DURATION_MS,
    })


@mcp.tool
async def record_eye_threshold(session_id: str, eye: str, threshold: Optional[int] = None) -> dict:
    """Record the threshold at which the user could no longer recognize the
    red circle for one eye, and advance the red desaturation test.

    TRIGGER WORDS: "stop"/"now"/"there" during an active fade (right after
    begin_eye_test) — call this with no `threshold` argument. Not
    submit_answer (unrelated visual-acuity tool), and not get_analysis yet
    (only works once both eyes are done).

    The only tool that advances this test — never get_question or
    submit_answer here.

    `eye` must match the eye currently under test. `threshold` is optional:
    omit it for a chat-driven "stop" and it's computed from elapsed time
    since begin_eye_test; if that was never called for this eye, you'll get
    an error asking you to call it first.

    Call once per eye, left then right, on the same session_id from
    initialize_session. After the left eye, call begin_eye_test again (same
    session_id) before recording the right eye. After the right eye, the UI
    does NOT auto-show results — only call get_analysis when the user
    explicitly asks.

    On "Session not found", report it and ask if they want to restart —
    don't auto-call initialize_session.
    """
    if session_id not in red_desaturation_sessions:
        return await emit("record_eye_threshold", session_id, missing_session_error(session_id, "red_desaturation"))

    session = red_desaturation_sessions[session_id]

    if eye not in ("left", "right"):
        return await emit("record_eye_threshold", session_id,
                           {"error": f"Invalid eye '{eye}'. Must be 'left' or 'right'."})

    if eye != session.current_eye:
        return await emit("record_eye_threshold", session_id,
                           {"error": f"Expected threshold for '{session.current_eye}' eye, got '{eye}'."})

    if threshold is None:
        if session.eye_test_started_at is None:
            return await emit("record_eye_threshold", session_id, {"error": (
                "The fade hasn't started yet for this eye — call begin_eye_test "
                "first (or have the user press 'I'm Ready'/SPACE in the browser)."
            )})
        threshold = compute_elapsed_threshold(session.eye_test_started_at)

    session.eye_test_started_at = None  # fresh begin_eye_test required for the next eye

    if eye == "left":
        session.left_threshold = threshold
        session.current_eye = "right"
        result = {"sessionId": session_id, "eye": "left", "threshold": threshold,
                  "nextEye": "right", "finished": False}
    else:
        session.right_threshold = threshold
        session.test_finished = True
        result = {"sessionId": session_id, "eye": "right", "threshold": threshold,
                  "nextEye": None, "finished": True}

    return await emit("record_eye_threshold", session_id, result)


# ==================== MCP TOOLS: ISHIHARA ====================


@mcp.tool
async def get_ishihara_plate(session_id: str) -> dict:
    """Get the current Ishihara plate for an active session.

    Returns the plate number (for rendering) and progress. Not for other
    color vision tests — use get_tritan_round or get_hue_puzzle instead.

    On "Session not found", report it — don't auto-call initialize_session.
    """
    if session_id not in ishihara_sessions:
        return await emit("get_ishihara_plate", session_id, missing_session_error(session_id, "ishihara"))

    session = ishihara_sessions[session_id]
    if session.test_finished:
        return await emit("get_ishihara_plate", session_id, {"finished": True, "message": "Test completed"})

    index = session.current_plate_index
    if index >= len(session.plates):
        return await emit("get_ishihara_plate", session_id, {"finished": True, "message": "Test completed"})

    plate = session.plates[index]
    return await emit("get_ishihara_plate", session_id, {
        "plateNumber": index + 1,
        "totalPlates": len(session.plates),
        "number": plate["number"],
    })


@mcp.tool
async def submit_ishihara_answer(session_id: str, user_answer: str) -> dict:
    """Submit the user's answer for the current Ishihara plate and advance.

    Call when the user says what number they see on the plate. After the
    last plate, the test is marked finished — call get_analysis to show results.

    On "Session not found", report it — don't auto-call initialize_session.
    """
    if session_id not in ishihara_sessions:
        return await emit("submit_ishihara_answer", session_id, missing_session_error(session_id, "ishihara"))

    session = ishihara_sessions[session_id]
    index = session.current_plate_index
    if index >= len(session.plates):
        return await emit("submit_ishihara_answer", session_id, {"error": "No more plates"})

    plate = session.plates[index]
    correct = user_answer.strip() == plate["expected"]
    session.answers.append(user_answer.strip())
    session.current_plate_index += 1

    remaining = len(session.plates) - session.current_plate_index
    finished = remaining == 0
    if finished:
        session.test_finished = True

    result = {
        "correct": correct,
        "expected": plate["expected"],
        "platesAnswered": len(session.answers),
        "platesRemaining": remaining,
        "finished": finished,
    }
    if not finished:
        next_plate = session.plates[session.current_plate_index]
        result["nextPlateNumber"] = session.current_plate_index + 1
        result["nextNumber"] = next_plate["number"]

    return await emit("submit_ishihara_answer", session_id, result)


# ==================== MCP TOOLS: TRITAN ====================


@mcp.tool
async def get_tritan_round(session_id: str) -> dict:
    """Get the current Tritan test round (shape to display on the plate).

    Not for Ishihara or Hue tests. On "Session not found", report it.
    """
    if session_id not in tritan_sessions:
        return await emit("get_tritan_round", session_id, missing_session_error(session_id, "tritan"))

    session = tritan_sessions[session_id]
    if session.test_finished:
        return await emit("get_tritan_round", session_id, {"finished": True, "message": "Test completed"})

    index = session.current_round
    if index >= len(session.rounds):
        return await emit("get_tritan_round", session_id, {"finished": True, "message": "Test completed"})

    return await emit("get_tritan_round", session_id, {
        "roundNumber": index + 1,
        "totalRounds": TRITAN_TOTAL_ROUNDS,
        "shape": session.rounds[index],
    })


@mcp.tool
async def submit_tritan_answer(session_id: str, user_answer: str) -> dict:
    """Submit the user's answer for the current Tritan round and advance.

    A response is correct if it contains the target shape name (case
    insensitive). After the last round, call get_analysis for results.
    """
    if session_id not in tritan_sessions:
        return await emit("submit_tritan_answer", session_id, missing_session_error(session_id, "tritan"))

    session = tritan_sessions[session_id]
    index = session.current_round
    if index >= len(session.rounds):
        return await emit("submit_tritan_answer", session_id, {"error": "No more rounds"})

    target = session.rounds[index]
    correct = check_tritan_answer(user_answer, target)
    session.results.append({
        "round": index + 1,
        "target": target,
        "response": user_answer.strip(),
        "correct": correct,
    })
    session.current_round += 1

    remaining = TRITAN_TOTAL_ROUNDS - session.current_round
    finished = remaining == 0
    if finished:
        session.test_finished = True

    result = {
        "correct": correct,
        "target": target,
        "roundsAnswered": len(session.results),
        "roundsRemaining": remaining,
        "finished": finished,
    }
    if not finished:
        result["nextRoundNumber"] = session.current_round + 1
        result["nextShape"] = session.rounds[session.current_round]

    return await emit("submit_tritan_answer", session_id, result)


# ==================== MCP TOOLS: HUE ====================


@mcp.tool
async def get_hue_puzzle(session_id: str) -> dict:
    """Get the current Hue test puzzle (color caps to arrange).

    Returns the shuffled caps with START/END anchors fixed. Not for
    Ishihara or Tritan tests.
    """
    if session_id not in hue_sessions:
        return await emit("get_hue_puzzle", session_id, missing_session_error(session_id, "hue"))

    session = hue_sessions[session_id]
    if session.test_finished:
        return await emit("get_hue_puzzle", session_id, {"finished": True, "message": "Test completed"})

    return await emit("get_hue_puzzle", session_id, {
        "sessionId": session_id,
        "caps": session.display_caps,
        "startAnchorId": session.start_anchor_id,
        "endAnchorId": session.end_anchor_id,
        "totalCaps": HUE_CAP_COUNT,
    })


@mcp.tool
async def submit_hue_arrangement(session_id: str, cap_order: List[int]) -> dict:
    """Submit the user's hue cap arrangement and score the test.

    `cap_order` is the full ordered list of cap IDs from START to END
    (all 6 caps). For voice/chat, collect cap numbers in order as the
    user selects them, then submit the complete list.

    Marks the test finished and returns accuracy, TES score, and diagnosis.
    """
    if session_id not in hue_sessions:
        return await emit("submit_hue_arrangement", session_id, missing_session_error(session_id, "hue"))

    session = hue_sessions[session_id]
    if session.test_finished:
        return await emit("submit_hue_arrangement", session_id, {"error": "Test already finished"})

    if len(cap_order) != HUE_CAP_COUNT:
        return await emit("submit_hue_arrangement", session_id, {
            "error": f"Expected {HUE_CAP_COUNT} cap IDs in order, got {len(cap_order)}",
        })

    valid_ids = {cap["id"] for cap in session.correct_order}
    if set(cap_order) != valid_ids:
        return await emit("submit_hue_arrangement", session_id, {"error": "cap_order must include each cap ID exactly once"})

    session.submitted_order = cap_order
    session.test_finished = True
    accuracy, tes, diagnosis = calculate_hue_score(session.correct_order, cap_order)

    return await emit("submit_hue_arrangement", session_id, {
        "sessionId": session_id,
        "accuracy": accuracy,
        "tesScore": tes,
        "diagnosis": diagnosis,
        "submittedOrder": cap_order,
        "correctOrder": [cap["id"] for cap in session.correct_order],
        "finished": True,
    })


# ==================== MCP TOOLS: SHARED ANALYSIS/RESULTS ====================


@mcp.tool
async def get_analysis(test: str, session_id: str) -> dict:
    """Navigate the UI to the analysis/results screen for the given test and
    return its results.

    `test` must be "visual_acuity", "red_desaturation", "ishihara",
    "tritan", or "hue".

    Always call this when the user asks for the AI analysis or results,
    even if you already have the data from an earlier call — this is what
    actually navigates the browser there.

    For visual_acuity: returns the vision category, recommendations, and
    overall accuracy for the session (works any time — does not require the
    test to be marked complete).
    For red_desaturation: returns left/right thresholds, the difference,
    and the clinical inference. Only works once both eyes are recorded.
    For ishihara/tritan/hue: returns score, diagnosis, and per-item details.
    Only works once the test is finished.
    """
    if test == "visual_acuity":
        if session_id not in test_sessions:
            return await emit("get_vision_analysis", session_id, missing_session_error(session_id, "visual_acuity"))
        return await emit("get_vision_analysis", session_id, {
            "sessionId": session_id,
            "visionCategory": get_vision_category(session_id),
            "recommendations": generate_fallback_recommendations(session_id),
            "overallAccuracy": calculate_overall_accuracy(session_id),
        })

    if test == "red_desaturation":
        if session_id not in red_desaturation_sessions:
            return await emit("get_red_desaturation_results", session_id,
                               missing_session_error(session_id, "red_desaturation"))
        session = red_desaturation_sessions[session_id]
        if not session.test_finished:
            return await emit("get_red_desaturation_results", session_id,
                               {"error": "Test not finished yet — both eyes must be tested first"})
        return await emit("get_red_desaturation_results", session_id, build_red_desaturation_result(session_id))

    if test == "ishihara":
        if session_id not in ishihara_sessions:
            return await emit("get_ishihara_results", session_id, missing_session_error(session_id, "ishihara"))
        session = ishihara_sessions[session_id]
        if not session.test_finished:
            return await emit("get_ishihara_results", session_id,
                               {"error": "Test not finished yet — all plates must be answered first"})
        return await emit("get_ishihara_results", session_id, build_ishihara_result(session_id))

    if test == "tritan":
        if session_id not in tritan_sessions:
            return await emit("get_tritan_results", session_id, missing_session_error(session_id, "tritan"))
        session = tritan_sessions[session_id]
        if not session.test_finished:
            return await emit("get_tritan_results", session_id,
                               {"error": "Test not finished yet — all rounds must be completed first"})
        return await emit("get_tritan_results", session_id, build_tritan_result(session_id))

    if test == "hue":
        if session_id not in hue_sessions:
            return await emit("get_hue_results", session_id, missing_session_error(session_id, "hue"))
        session = hue_sessions[session_id]
        if not session.test_finished:
            return await emit("get_hue_results", session_id,
                               {"error": "Test not finished yet — submit the cap arrangement first"})
        return await emit("get_hue_results", session_id, build_hue_result(session_id))

    return await emit("get_analysis", session_id,
                       {"error": f"Unknown test '{test}'. Valid tests: visual_acuity, red_desaturation, ishihara, tritan, hue"})


# ==================== ASGI APP (MCP at /mcp + WebSocket at /ws) ====================

mcp_app = mcp.http_app(path="/mcp", host_origin_protection=False)

app = FastAPI(lifespan=mcp_app.lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        async for msg in websocket.iter_text():
            try:
                data = json.loads(msg)
                if data.get("type") == "log" and "message" in data:
                    print(f"Frontend log: {data['message']}")
            except json.JSONDecodeError:
                pass
    finally:
        manager.disconnect(websocket)


@app.get("/debug/sessions")
async def debug_sessions():
    """Inspect live in-memory sessions for both tests, plus the currently
    active test — useful for tracking down "Session not found" errors."""
    return {
        "visual_acuity_sessions": list(test_sessions.keys()),
        "red_desaturation_sessions": list(red_desaturation_sessions.keys()),
        "ishihara_sessions": list(ishihara_sessions.keys()),
        "tritan_sessions": list(tritan_sessions.keys()),
        "hue_sessions": list(hue_sessions.keys()),
        "current_active_test": current_active_test,
    }


# Mounted last so /ws is matched before the MCP catch-all
app.mount("/", mcp_app)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)