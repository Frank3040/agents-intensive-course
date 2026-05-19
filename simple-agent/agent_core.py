from __future__ import annotations

import asyncio
import json
import os
from functools import lru_cache
from typing import Any, Awaitable, Callable

import opik
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

from tool_runner import run_tool
from tools import tools

SYSTEM_PROMPT = """You are a customer support agent for an online retailer.
You have access to tools that let you look up customer records and order details.

When a customer contacts you:
1. Look up their account using get_customer before doing anything else.
2. Use lookup_order to get details on any specific order they mention.
3. Give clear, helpful responses based on what you find.
4. If you cannot find a customer or order, tell them politely and ask them
   to double-check the information they provided.

Always verify who you are speaking with before discussing account details."""

DEFAULT_MODEL = "deepseek-chat"
DEFAULT_BASE_URL = "https://api.deepseek.com"


def _get_env(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return default


OPIK_PROJECT_NAME = _get_env("OPIK_PROJECT_NAME")


@lru_cache(maxsize=1)
def get_client() -> AsyncOpenAI:
    api_key = _get_env("OPENAI_API_KEY", "DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Set OPENAI_API_KEY or DEEPSEEK_API_KEY before running the agent."
        )

    base_url = _get_env("OPENAI_BASE_URL", "DEEPSEEK_BASE_URL", default=DEFAULT_BASE_URL)
    return AsyncOpenAI(api_key=api_key, base_url=base_url)


def get_model_name() -> str:
    return _get_env("OPENAI_MODEL", "DEEPSEEK_MODEL", default=DEFAULT_MODEL) or DEFAULT_MODEL


def _extract_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
            elif isinstance(block, dict):
                maybe_text = block.get("text")
                if maybe_text:
                    parts.append(str(maybe_text))
        return "".join(parts)
    return str(content)


def _build_messages(history: list[dict[str, Any]] | None, user_message: str) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})
    return messages


def _next_history(history: list[dict[str, Any]] | None, user_message: str) -> list[dict[str, Any]]:
    updated_history = list(history or [])
    updated_history.append({"role": "user", "content": user_message})
    return updated_history


async def _emit(
    callback: Callable[[dict[str, Any]], Awaitable[None] | None] | None,
    event: dict[str, Any],
) -> None:
    if callback is None:
        return

    result = callback(event)
    if asyncio.iscoroutine(result):
        await result


@opik.track(
    name="customer_support_turn",
    type="llm",
    project_name=OPIK_PROJECT_NAME,
)
async def run_agent(
    user_message: str,
    history: list[dict[str, Any]] | None = None,
    on_event: Callable[[dict[str, Any]], Awaitable[None] | None] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    client = get_client()
    messages = _build_messages(history, user_message)
    updated_history = _next_history(history, user_message)
    await _emit(on_event, {"kind": "user", "content": user_message})

    while True:
        response = await client.chat.completions.create(
            model=get_model_name(),
            messages=messages,
            tools=tools,
            tool_choice="auto",
        )

        assistant_message = response.choices[0].message
        assistant_dict = assistant_message.model_dump(exclude_none=True)
        messages.append(assistant_dict)
        updated_history.append(assistant_dict)

        assistant_text = _extract_text(assistant_message.content).strip()
        if assistant_text:
            await _emit(
                on_event,
                {
                    "kind": "assistant",
                    "content": assistant_text,
                },
            )

        tool_calls = assistant_message.tool_calls or []
        if not tool_calls:
            return _extract_text(assistant_message.content), updated_history

        for tool_call in tool_calls:
            arguments = tool_call.function.arguments or "{}"
            tool_input = json.loads(arguments)
            await _emit(
                on_event,
                {
                    "kind": "tool_call",
                    "tool_call_id": tool_call.id,
                    "tool_name": tool_call.function.name,
                    "tool_input": tool_input,
                },
            )
            result = run_tool(tool_call.function.name, tool_input)
            await _emit(
                on_event,
                {
                    "kind": "tool_result",
                    "tool_call_id": tool_call.id,
                    "tool_name": tool_call.function.name,
                    "tool_result": result,
                },
            )
            tool_message = {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result,
            }
            messages.append(tool_message)
            updated_history.append(tool_message)


async def run_cli() -> None:
    print("Customer Support Agent, Stage 1")
    print("Type 'quit' to exit")
    print("=" * 40)

    history: list[dict[str, Any]] = []

    try:
        while True:
            user_input = (await asyncio.to_thread(input, "\nCustomer: ")).strip()
            if not user_input:
                continue
            if user_input.lower() in ("quit", "exit", "q"):
                break

            async def emit(event: dict[str, Any]) -> None:
                kind = event["kind"]
                if kind == "assistant":
                    print(f"Agent: {event['content']}")
                elif kind == "tool_call":
                    print(
                        f"[tool call] {event['tool_name']}("
                        f"{json.dumps(event['tool_input'], ensure_ascii=True)})"
                    )
                elif kind == "tool_result":
                    print(f"[tool result] {event['tool_result']}")

            response, history = await run_agent(user_input, history, on_event=emit)
    finally:
        opik.flush_tracker(timeout=10)


def main() -> None:
    asyncio.run(run_cli())
