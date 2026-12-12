"""Only explicit user commands can change tasks. Model output is never executed."""

import ast
import operator
import random
import re
from decimal import Decimal, DecimalException, localcontext

from django.conf import settings

from .ai_service import Answer, ask_model, external, weather, wikipedia
from .models import Task

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}


def evaluate(node, expression):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(ast.get_source_segment(expression, node))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = evaluate(node.operand, expression)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left = evaluate(node.left, expression)
        right = evaluate(node.right, expression)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or right != int(right)):
            raise ValueError
        return OPERATORS[type(node.op)](left, right)
    raise ValueError


def calculate(text):
    expression = re.sub(r"^(?:calculate|what is|what's|compute)\s+", "", text.lower())
    if len(expression) > 160:
        return None
    expression = expression.translate(str.maketrans({"×": "*", "÷": "/", "−": "-", "^": "**"}))
    expression = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", expression)
    expression = re.sub(r"(\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+", r"(\1/100)*", expression)
    if not re.fullmatch(r"[\d.()+*/ -]+", expression) or not re.search(r"\d", expression):
        return None
    if not re.search(r"[+*/-]", expression):
        return None
    try:
        with localcontext() as ctx:
            ctx.prec = 28
            ctx.Emax = 100
            ctx.Emin = -100
            value = evaluate(ast.parse(expression, mode="eval").body, expression)
            return Answer(format(value.normalize(), "f"))
    except (SyntaxError, ValueError, DecimalException, OverflowError):
        return Answer(
            "Check the expression. Use small numbers and avoid division by zero.", remember=False
        )


def task_command(text):
    match = re.fullmatch(
        r"(?:add (?:a )?task|new task|todo)(?:\s*:\s*|\s+)(.+)", text, re.IGNORECASE
    )
    if match:
        return "add", match[1].strip()
    text = text.rstrip(".!?")
    if re.fullmatch(
        r"(?:(?:show|list|view)(?: me)? )?(?:my )?(?:tasks|to-do list)", text, re.IGNORECASE
    ):
        return "list", ""
    match = re.fullmatch(r"(?:complete|finish|done) task #?(\d{1,9})", text, re.IGNORECASE)
    if match:
        return "complete", int(match[1])
    return None


def run_task(owner, command):
    action, value = command
    tasks = Task.objects.filter(**owner)
    if action == "add":
        if not 1 <= len(value) <= 300:
            return Answer("Use a task title of 1 to 300 characters.", remember=False)
        task = Task.objects.create(**owner, title=value)
        reply = f"Added task #{task.id}: {task.title}"
    elif action == "complete":
        changed = tasks.filter(pk=value, completed=False).update(completed=True)
        reply = f"Completed task #{value}." if changed else "I couldn't find that open task."
    else:
        pending = tasks.filter(completed=False)
        reply = "\n".join(f"#{task.id}  {task.title}" for task in pending[:30])
        if pending.count() > 30:
            reply += "\nOpen Tasks to see the full list."
        reply = reply or "You have no open tasks."
    return Answer(reply, remember=False)


def normalize(message):
    return re.sub(r"^(?:hey\s+)?jarvis[,!:]?\s+", "", message, flags=re.IGNORECASE).strip()


def respond(message, conversation, now, *, wiki_questions=False):
    text = normalize(message).rstrip("?! .")
    phrase = text.lower().replace("’", "'")
    if phrase in ("hi", "hello", "hey", "hey jarvis", "jarvis", "hello jarvis"):
        return Answer("Hi, I'm Jarvis. What can I help you with?")
    if phrase in ("help", "what can you do", "who are you"):
        return Answer(
            "I'm Jarvis. Try one of these:\n• Add task: Review my notes\n• Show my tasks"
            "\n• Complete task #1\n• What is 18% of 1250?\n• What time is it?"
            "\n• Weather in Bengaluru\n• Look up machine learning"
            "\n\nOpen Settings to check the AI connection for general questions and follow-ups."
        )
    if phrase in (
        "time",
        "what time is it",
        "what's the time",
        "what is the time",
        "current time",
        "tell me the time",
        "what is the current time",
    ):
        return Answer(now.strftime("%I:%M %p %Z"))
    if phrase in (
        "date",
        "today's date",
        "what is today's date",
        "what's today's date",
        "what is the date",
        "what's the date",
        "what day is it",
        "what day is it today",
    ):
        return Answer(now.strftime("%A, %d %B %Y"))
    if phrase in ("joke", "tell me a joke", "make me laugh"):
        return Answer(
            random.choice(
                [
                    "Why did the bicycle fall over? It was two tired.",
                    "Why do programmers prefer dark mode? Light attracts bugs.",
                ]
            )
        )
    if phrase in ("weather", "what's the weather", "what is the weather", "weather today"):
        return Answer("Which city? Try “Weather in Kalaburagi”.")
    match = re.fullmatch(
        r"(?:(?:what's|what is|how's|how is) (?:the )?)?(?:current )?weather"
        r"(?: like)? (?:in|for) (.{2,80}?)(?: today| right now)?",
        phrase,
    )
    if match and not re.search(r"\b(tomorrow|yesterday|next|week|forecast)\b", phrase):
        return external(weather, match[1])
    match = re.fullmatch(r"(?:look up|wikipedia|wiki) (.{1,200})", text, re.IGNORECASE)
    if match:
        return external(wikipedia, match[1])
    answer = calculate(text)
    if answer:
        return answer
    if settings.AI_PROVIDER == "builtin" and wiki_questions:
        subject = re.fullmatch(
            r"(?:(?:what|who)(?: is| are| was| were|'s)|define|tell me about|explain) (.{2,150})",
            text,
            re.IGNORECASE,
        )
        if subject and not re.search(r"\b(?:my|me|your|you|our|we)\b", phrase):
            return external(wikipedia, subject[1])
    return external(ask_model, message, conversation, now)
