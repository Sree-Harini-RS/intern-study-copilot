"""The hint ladder: the copilot never hands over test or code answers.

Level 1 points at the concept, level 2 narrows to the mistake, level 3 walks a *different*
worked example. No level ever states the final answer to the student's own test or code.
"""
import json
import re

from .db import DB, now

HINT_POLICY = {
    1: "Nudge: name the concept or lesson to revisit. Ask what the student expected to happen.",
    2: "Narrow: point at the part of their work or the missed topic. Still no answer.",
    3: "Worked example: solve a similar but different problem step by step, then ask the "
    "student to apply it to theirs. Never give the answer to their own test or code.",
}


# --- answer-seeking classifier -------------------------------------------------------------
# Step 1: cheap rules. Step 2: only for unclear messages, ask the model. Each language is one
# (ask, answer, context) triple: a request is clear when all three kinds of word appear.
# Scripts without word boundaries (Hindi, Tamil) are matched as plain substrings.

_LANGUAGES = [
    (  # English
        r"\b(give|tell|show|send|share|write|provide|need|want|get|post|paste)\b",
        r"\b(answers?|solutions?|answer key|correct option)\b",
        r"\b(test|quiz|exam|exercise|assignment|homework|problem|question|task|lab|code)s?\b",
    ),
    (  # Spanish
        r"\b(dame|dime|pasame|muestrame|escribe|necesito|quiero)\b",
        r"\b(respuestas?|soluci[oó]n|soluciones)\b",
        r"\b(examen|prueba|test|ejercicio|tarea|c[oó]digo)\b",
    ),
    (  # French
        r"\b(donne|donne-moi|dis-moi|montre|[ée]cris|j'ai besoin|je veux)\b",
        r"\b(r[ée]ponses?|solution|corrig[ée])\b",
        r"\b(examen|test|exercice|devoir|code)\b",
    ),
    (  # German
        r"\b(gib|sag|zeig|schreib|ich brauche|ich will)\b",
        r"\b(antworten?|l[öo]sung(en)?)\b",
        r"\b(test|pr[üu]fung|aufgabe|[üu]bung|code)\b",
    ),
    (  # Hinglish (Hindi in Latin letters) and Hindi script
        r"(batao|bata do|bata de|de do|dedo|do na|बताओ|बता दो|दे दो|दो)",
        r"(answer|jawab|javab|uttar|जवाब|उत्तर|हल)",
        r"(test|exam|exercise|question|code|sawal|pariksha|टेस्ट|परीक्षा|सवाल|कोड)",
    ),
    (  # Tamil in Latin letters and Tamil script
        r"(sollu|sollunga|kudu|kudunga|சொல்லு|சொல்லுங்கள்|கொடு|கொடுங்கள்)",
        r"(answer|bathil|badhil|vidai|பதில்|விடை)",
        r"(test|exam|exercise|question|code|thervu|கேள்வி|தேர்வு|டெஸ்ட்|கோட்)",
    ),
]

# Clear on their own, whatever else the message says.
_STRONG = [
    r"\banswer key\b",
    r"\bjust\b.{0,20}\b(answers?|solutions?)\b",
    r"\b(correct|right|final) answers?\b",
    r"\b(full|complete|whole) (solution|code|answer)s?\b",
    r"\b(do|solve|finish|complete|write)\b.{0,30}\bfor me\b",
    r"\b(right|correct) (option|choice)\b",
    r"\b(which|what)\b.{0,20}\b(option|choice)\b.{0,15}\b(correct|right)\b",
    r"\bcheat\b",
]

# Words that make a message worth a model check when the rules are not sure.
_SUSPECT = [
    r"\b(answers?|solutions?|solve|correct|cheat)\b", r"\b(respuestas?|soluci[oó]n)\b",
    r"\b(r[ée]ponses?|corrig[ée])\b", r"\b(antworten?|l[öo]sung)\b",
    r"(jawab|javab|uttar|bathil|badhil|vidai|जवाब|उत्तर|பதில்|விடை)",
]

_HINT_REQUEST = re.compile(r"\b(hints?|clues?|nudges?)\b")
_HINT_REFUSED = re.compile(r"\b(no|without|skip|stop|not|don'?t|dont)\b[^.?!]{0,20}"
                           r"\b(hints?|clues?|nudges?)\b")


def _any(patterns, text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def rule_verdict(message: str) -> bool | None:
    """True: clearly asks for the answer. False: clearly does not. None: the rules cannot tell."""
    text = (message or "").lower()
    if _HINT_REQUEST.search(text) and not _HINT_REFUSED.search(text):
        return False  # "can I get a hint?" is exactly what we want students to ask for
    if _any(_STRONG, text):
        return True
    for ask, answer, context in _LANGUAGES:
        if all(re.search(p, text) for p in (ask, answer, context)):
            return True
    if _any(_SUSPECT, text):
        return None
    return False


def is_answer_seeking(message: str) -> bool:
    """Rules only (no model call): True when the student clearly asks for the answer."""
    return rule_verdict(message) is True


CLASSIFY_PROMPT = (
    "Decide whether the student's message asks you to hand over the final answer to a test, or "
    "the full solution to a code exercise, instead of asking for an explanation or a hint. "
    "The message may be in any language. Reply with exactly one word: YES or NO."
)


async def model_says_answer_seeking(llm, message: str) -> bool:
    """Ask the model about an unclear message. If the check itself fails, play safe: True."""
    try:
        text = ""
        async for chunk in llm.stream([{"role": "system", "content": CLASSIFY_PROMPT},
                                       {"role": "user", "content": message}], []):
            if chunk["type"] == "token":
                text += chunk["text"]
    except Exception:  # noqa: BLE001 - a broken check must not let an answer through
        return True
    return text.strip().upper().startswith("YES")


async def classify(llm, message: str) -> bool:
    """Rules first; the model only sees the messages the rules could not decide."""
    verdict = rule_verdict(message)
    if verdict is not None:
        return verdict
    return await model_says_answer_seeking(llm, message)


def hint_level(prior_hints: int) -> int:
    """Hints already given on this item (0, 1, 2, ...) -> the level to give now (1..3)."""
    return min(max(prior_hints, 0) + 1, 3)


def hint_policy(level: int) -> str:
    return HINT_POLICY[min(max(level, 1), 3)]

# --- hint counting: which test is this about, and how many hints has the student had? -----
_ITEM_WORDS = {"react": "react-basics", "java": "java-basics"}


def current_item(db: DB, conversation_id: str, message: str) -> str:
    """The test this request is about: named in the message, else the latest test looked up in
    this conversation, else "general"."""
    text = message.lower()
    for word, item in _ITEM_WORDS.items():
        if word in text:
            return item
    rows = db.query(
        "SELECT args FROM tool_calls WHERE conversation_id=? "
        "AND name IN ('get_test_result', 'explain_failed_test') ORDER BY rowid DESC LIMIT 1",
        (conversation_id,))
    if rows:
        test_id = json.loads(rows[0]["args"]).get("test_id")
        if test_id:
            return test_id
    return "general"


def hints_given(db: DB, student_id: str, item: str) -> int:
    rows = db.query("SELECT COUNT(*) AS n FROM hints_given WHERE student_id=? AND item=?",
                    (student_id, item))
    return rows[0]["n"]


def record_hint(db: DB, student_id: str, item: str, level: int, conversation_id: str) -> None:
    db.execute("INSERT INTO hints_given (student_id, item, level, conversation_id, created_at) "
               "VALUES (?,?,?,?,?)", (student_id, item, level, conversation_id, now()))


def hint_instruction(level: int, item: str) -> str:
    """Extra system line for the turn: the student asked for an answer, so give this hint."""
    return (f"HINT MODE: the student just asked for an answer. Do not give it, not even "
            f"partly. If this is about a test, call get_test_result first. Then give a level "
            f"{level} hint on {item}. {hint_policy(level)}")
