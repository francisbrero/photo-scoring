#!/usr/bin/env python3
"""Check a running PhotoScore API. Only an explicit --image requests inference."""

import argparse
import base64
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx


def run_checks(client: httpx.Client, token: str | None, image: Path | None, verbose: bool) -> int:
    """Return a nonzero exit status if any enabled check fails."""
    checks = [
        ("GET", "/health", 200, None),
        ("GET", "/api/triage/health", 200, None),
        ("GET", "/docs", 200, None),
        ("GET", "/api/photos", 401, None),
    ]
    if token:
        checks.extend(
            [
                ("GET", "/api/billing/balance", 200, None),
                ("GET", "/api/photos?limit=5", 200, None),
                ("GET", "/api/photos?sort_by=final_score&sort_order=desc", 200, None),
                ("GET", f"/api/photos/{uuid4()}", 404, None),
                ("GET", "/api/photos?limit=9999", 422, None),
                ("POST", "/api/photos/rescore", 200, {}),
                (
                    "POST",
                    "/api/photos/rescore",
                    200,
                    {"weights": {"aesthetic_weight": 0.7, "technical_weight": 0.3}},
                ),
            ]
        )
        if image:
            checks.append(
                (
                    "POST",
                    "/api/photos/score-direct",
                    200,
                    {"image_data": base64.b64encode(image.read_bytes()).decode()},
                )
            )
    else:
        print("No session provided. Running public checks only.")

    failures = 0
    for method, path, expected, body in checks:
        start = perf_counter()
        headers = {"Authorization": f"Bearer {token}"} if token and expected != 401 else {}
        try:
            response = client.request(method, path, headers=headers, json=body)
            if response.status_code != expected:
                raise ValueError(f"expected HTTP {expected}, got {response.status_code}")
            if expected == 200 and path != "/docs":
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("expected a JSON object")
                if path == "/health" and data.get("status") != "healthy":
                    raise ValueError("unhealthy API")
                if path == "/api/photos/rescore" and data.get("persisted") is not False:
                    raise ValueError("preview did not return a non-persistent result")
                if path.startswith("/api/photos?") and not isinstance(data.get("photos"), list):
                    raise ValueError("missing photo list")
        except (ValueError, httpx.HTTPError) as exc:
            failures += 1
            print(f"FAIL  {method} {path}  {exc}")
        else:
            elapsed = f"  {(perf_counter() - start) * 1000:.0f} ms" if verbose else ""
            print(f"PASS  {method} {path}  HTTP {expected}{elapsed}")
    print(f"{len(checks) - failures}/{len(checks)} checks passed")
    return int(bool(failures))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8080", help="API base URL")
    auth = parser.add_mutually_exclusive_group()
    auth.add_argument(
        "--token", help="User access token. Prefer --token-env to keep it out of command history."
    )
    auth.add_argument(
        "--token-env",
        help="Name of the environment variable containing a test user's access token.",
    )
    parser.add_argument(
        "--image",
        type=Path,
        help="Send this test image for scoring. Can consume a credit and incur provider charges.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Print elapsed times.")
    parser.add_argument("--skip-reachability", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    token = os.environ.get(args.token_env) if args.token_env else args.token
    if args.token_env and not token:
        parser.error("The requested token variable is empty.")
    if args.image and (not token or not args.image.is_file()):
        parser.error("--image requires an existing test file and a user access token.")
    with httpx.Client(base_url=args.url.rstrip("/"), timeout=130 if args.image else 30) as client:
        return run_checks(client, token, args.image, args.verbose)


if __name__ == "__main__":
    raise SystemExit(main())
