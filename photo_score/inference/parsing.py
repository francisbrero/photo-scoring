"""Shared JSON extraction from model responses."""

import json


def extract_json_from_response(content: str) -> dict:
    """Read the first JSON object, allowing Markdown fences and trailing text."""
    start = content.find("{")
    if start == -1:
        raise ValueError("No JSON found in response")
    try:
        # The decoder respects nested objects, escaped quotes and braces in strings.
        obj, _ = json.JSONDecoder().raw_decode(content, start)
        return obj
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON in response") from exc
