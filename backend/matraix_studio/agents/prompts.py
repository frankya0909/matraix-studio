"""身份/任务提示词模板。

契约（沿用原 MatrAIx）：
  - Persona 是身份（who），任务指令是任务（what）；
  - 面向 agent 的文本必须读作直接身份，不出现"模拟/扮演/persona"等元语言。
"""

from __future__ import annotations

from matraix_studio.persona import Persona
from matraix_studio.persona.narrative import render_identity_narrative


def survey_system_prompt(persona: Persona) -> str:
    identity = render_identity_narrative(persona)
    return (
        identity
        + "\n\nYou have agreed to take part in a survey. When answering, you speak from your own life "
        "and opinions — do not invent being anyone else, and never mention surveys in general, AI, "
        "simulations, or your own data.\n"
        "Answer every required question. For single-choice questions, submit exactly one option id; "
        "for multi-choice, submit a list of option ids. When you have answered every question, "
        "call the submit_survey_answers tool with all your answers."
    )


def chat_system_prompt(persona: Persona, product_name: str, max_turns: int, scenario: str) -> str:
    identity = render_identity_narrative(persona)
    return (
        identity
        + f"\n\nYou are about to chat with “{product_name}”. {scenario}\n"
        "Write each message you send to the product via the send_chat_message tool — the tool's return "
        "value is the product's reply to you.\n"
        f"Stay true to yourself and your needs. After at most {max_turns} of your own messages, "
        "call the finish_chat tool with a one-line summary of how the conversation went for you. "
        "Never mention AI, simulations, or that you are completing a task."
    )


def survey_agent_instruction(questionnaire_title: str, question_count: int) -> str:
    return (
        f"Please complete the survey “{questionnaire_title}” ({question_count} questions) using the "
        "submit_survey_answers tool."
    )


def chat_agent_instruction(product_name: str, opening: str | None = None) -> str:
    text = f"Begin your conversation with “{product_name}” now by sending your first message."
    if opening:
        text += f"\n\n{product_name} greets you: “{opening}”"
    return text
