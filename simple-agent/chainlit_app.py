import chainlit as cl
import json

from agent_core import run_agent


@cl.on_chat_start
async def on_chat_start() -> None:
    cl.user_session.set("history", [])


@cl.on_message
async def on_message(message: cl.Message) -> None:
    history = cl.user_session.get("history") or []

    tool_steps: dict[str, cl.Step] = {}

    async def emit(event: dict) -> None:
        kind = event["kind"]
        if kind == "tool_call":
            tool_name = event["tool_name"]
            tool_input = event["tool_input"]
            if tool_name == "get_customer":
                label = "Looking up account"
                detail = f"Searching for customer: {tool_input.get('query', 'unknown')}"
            elif tool_name == "lookup_order":
                label = "Checking order details"
                detail = f"Checking order ID: {tool_input.get('order_id', 'unknown')}"
            else:
                label = "Running tool"
                detail = f"Calling {tool_name}"

            step = cl.Step(
                name=label,
                type="tool",
                show_input=False,
                default_open=False,
            )
            step.input = detail
            step.output = "Tool call in progress."
            tool_steps[event["tool_call_id"]] = step
            await step.send()
        elif kind == "tool_result":
            step = tool_steps.get(event["tool_call_id"])
            if step is None:
                step = cl.Step(
                    name="Tool completed",
                    type="tool",
                    show_input=False,
                    default_open=False,
                )
                tool_steps[event["tool_call_id"]] = step
                await step.send()
            result = event["tool_result"]
            try:
                result_data = json.loads(result)
            except Exception:
                result_data = None

            if event["tool_name"] == "get_customer":
                if isinstance(result_data, dict) and result_data.get("error"):
                    step.output = "Account lookup failed."
                else:
                    step.output = "Customer account retrieved."
            elif event["tool_name"] == "lookup_order":
                if isinstance(result_data, dict) and result_data.get("error"):
                    step.output = "Order lookup failed."
                else:
                    step.output = "Order details retrieved."
            else:
                step.output = "Tool completed."
            await step.update()

    response, history = await run_agent(message.content, history, on_event=emit)
    cl.user_session.set("history", history)
    await cl.Message(content=response).send()
