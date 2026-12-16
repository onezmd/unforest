"""Shared helpers for unforest agents: headless Claude call, JSON extraction, open-space events."""
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

DEFAULT_MODEL = os.environ.get("N9LA_MODEL", "sonnet")


def ask_claude(system, prompt, model=DEFAULT_MODEL, timeout=900):
    """Run `claude -p` with no tools, no user settings and our own system prompt; return (text, usage)."""
    if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        raise RuntimeError("Set CLAUDE_CODE_OAUTH_TOKEN: source ~/.config/<prefix>/claude.env (see common/noms.py)")
    command = ["claude", "-p", "--model", model, "--tools", "", "--setting-sources", "",
               "--no-session-persistence", "--output-format", "json", "--system-prompt", system]
    with tempfile.TemporaryDirectory() as empty:  # no project CLAUDE.md can leak in
        result = subprocess.run(command, input=prompt.encode("utf-8"), capture_output=True,
                                cwd=empty, timeout=timeout, check=False)
    try:
        envelope = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"claude -p failed (exit {result.returncode}): {result.stderr.decode()[-500:]}") from None
    if envelope.get("is_error"):
        raise RuntimeError(f"claude -p error: {envelope.get('result', '')[:500]}")
    return envelope["result"], envelope.get("usage", {})


def tokens(usage):
    total_in = sum(usage.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    return total_in, usage.get("output_tokens", 0)


def json_object(text):
    """Extract the outermost JSON object from a model answer."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("No JSON object in the answer.")
    return json.loads(text[start:end + 1])


def event(out, agent, state, message):
    """Append one status line for the open-space UI."""
    line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "agent": agent, "state": state, "message": message}
    with open(Path(out) / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
