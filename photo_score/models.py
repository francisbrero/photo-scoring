"""Active OpenRouter model IDs and cache revisions.

Bump the relevant revision when changing prompts or preprocessing. The API
is deployed independently and mirrors the desktop identity in openrouter.py.
"""

DEFAULT_VISION_MODEL = "google/gemini-3.1-flash-lite"
SECOND_OPINION_MODEL = "qwen/qwen3-vl-235b-a22b-instruct"
CLI_REVISION = "review-v2"
CLOUD_REVISION = "cloud-v2"
