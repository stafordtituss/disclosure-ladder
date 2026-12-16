"""Model provider that runs Claude through the local Claude Code CLI (`claude -p`).

Use `--model claudecode/sonnet` (or `claudecode/opus`, `claudecode/haiku`). It uses whatever
account the local `claude` command is signed in to, so no API key is needed. Each call is a
fresh, tool-less, non-persisted session with the given system prompt.
"""
import asyncio
import json
import os
import shutil

from inspect_ai.model import (
    ChatMessage,
    GenerateConfig,
    ModelAPI,
    ModelOutput,
    modelapi,
)
from inspect_ai.tool import ToolChoice, ToolInfo

CLAUDE = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or "claude"
TIMEOUT = float(os.environ.get("CLAUDE_CLI_TIMEOUT", "240"))


def _flatten(messages: list[ChatMessage]) -> tuple[str, str]:
    system = "\n\n".join(m.text for m in messages if m.role == "system")
    turns = [m for m in messages if m.role != "system"]
    if len(turns) == 1:
        return system, turns[0].text
    lines = ["Conversation so far (you are ASSISTANT; reply with ASSISTANT's next message only):", ""]
    for m in turns:
        lines.append(f"{'ASSISTANT' if m.role == 'assistant' else 'USER'}: {m.text}")
        lines.append("")
    return system, "\n".join(lines)


class ClaudeCodeAPI(ModelAPI):
    def __init__(self, model_name: str, base_url: str | None = None, api_key: str | None = None,
                 config: GenerateConfig = GenerateConfig(), **model_args) -> None:
        super().__init__(model_name=model_name, base_url=base_url, api_key=api_key, config=config)

    def max_connections(self) -> int:
        return int(os.environ.get("CLAUDE_CLI_PARALLEL", "2"))

    async def generate(self, input: list[ChatMessage], tools: list[ToolInfo], tool_choice: ToolChoice,
                       config: GenerateConfig) -> ModelOutput:
        system, prompt = _flatten(input)
        args = [CLAUDE, "-p", "--output-format", "json", "--model", self.model_name,
                "--tools", "", "--no-session-persistence", "--safe-mode", "--disable-slash-commands"]
        if system:
            args += ["--system-prompt", system]
        proc = await asyncio.create_subprocess_exec(
            *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(proc.communicate(prompt.encode()), timeout=TIMEOUT)
        except asyncio.TimeoutError:
            proc.kill()
            raise RuntimeError("claude -p timed out")
        if proc.returncode != 0:
            raise RuntimeError(f"claude -p failed ({proc.returncode}): {err.decode()[:500] or out.decode()[:500]}")
        try:
            data = json.loads(out.decode())
            text = data.get("result", "")
            if data.get("is_error"):
                raise RuntimeError(f"claude -p error: {text[:500]}")
        except json.JSONDecodeError:
            text = out.decode()
        return ModelOutput.from_content(model=self.model_name, content=text.strip())


@modelapi(name="claudecode")
def claudecode():
    return ClaudeCodeAPI
