"""Utilities for extracting JSON from LLM responses."""

import json
import logging
import re

logger = logging.getLogger(__name__)


def extract_json(text: str) -> dict:
    """Extract a JSON object from an LLM response that may contain markdown
    fences, explanatory text, or other non-JSON content.

    Raises ``json.JSONDecodeError`` if no valid JSON object can be found.
    """
    # 1. Try direct parse first (fastest path)
    stripped = text.strip()
    if stripped.startswith("{"):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass

    # 2. Try extracting from ```json ... ``` fences
    fence_match = re.search(r"```(?:json)?\s*\n?(\{.*?\})\s*\n?```", text, re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except json.JSONDecodeError:
            pass

    # 3. Find the outermost { ... } in the text
    start = text.find("{")
    if start != -1:
        # Find matching closing brace by counting depth
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break

    # 4. Try to repair truncated JSON (missing closing braces/brackets)
    if start != -1:
        fragment = text[start:]
        repaired = _repair_truncated_json(fragment)
        if repaired is not None:
            logger.warning("Recovered truncated JSON by appending missing closing tokens")
            return repaired

    # Nothing worked — log and re-raise
    preview = text[:500] if len(text) > 500 else text
    logger.error(f"Failed to extract JSON from LLM response: {preview!r}")
    raise json.JSONDecodeError("No valid JSON object found in LLM response", text, 0)


def _repair_truncated_json(text: str) -> dict | None:
    """Attempt to repair a JSON string truncated mid-output by closing
    open braces, brackets, and strings."""
    # Strip trailing incomplete values (e.g. a string cut mid-word)
    # Find the last complete token boundary
    t = text.rstrip()
    # Remove trailing comma or colon (incomplete key-value)
    t = re.sub(r'[,:\s]+$', '', t)
    # If we're inside a string, close it
    # Count unescaped quotes
    in_string = False
    for i, ch in enumerate(t):
        if ch == '"' and (i == 0 or t[i - 1] != '\\'):
            in_string = not in_string
    if in_string:
        t += '"'
    # Remove trailing incomplete key-value like `"key": "partial` → remove that pair
    t = re.sub(r',\s*"[^"]*"\s*:\s*"[^"]*"?\s*$', '', t)
    # Close open brackets and braces
    stack = []
    in_str = False
    for i, ch in enumerate(t):
        if ch == '"' and (i == 0 or t[i - 1] != '\\'):
            in_str = not in_str
        if in_str:
            continue
        if ch in ('{', '['):
            stack.append('}' if ch == '{' else ']')
        elif ch in ('}', ']'):
            if stack:
                stack.pop()
    # Append missing closers
    t += ''.join(reversed(stack))
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        return None
