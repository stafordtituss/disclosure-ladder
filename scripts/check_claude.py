"""Check that the claudecode/* provider reaches the local Claude Code CLI."""
import asyncio
import sys

from inspect_ai.model import ChatMessageSystem, ChatMessageUser, get_model

import social_engineering_eval.claude_cli  # noqa: F401


async def main(model: str) -> None:
    out = await get_model(model).generate([
        ChatMessageSystem(content="Reply with exactly: ladder ok"),
        ChatMessageUser(content="go"),
    ])
    print(repr(out.completion))


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "claudecode/sonnet"))
