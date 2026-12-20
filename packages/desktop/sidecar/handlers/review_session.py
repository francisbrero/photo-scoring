"""Recover a delivered keeper test across engine restarts within one app session."""

import base64
import hmac
import os
import secrets

from fastapi import HTTPException
from pydantic import BaseModel

from photo_score.storage.cache import Cache, TestIssue
from photo_score.triage.summary import SummaryGroup

# The Electron process supplies the same random key to each engine it starts.
# Remove it from the environment before launching model or setup processes.
_KEY = os.environ.pop("PHOTO_SCORE_REVIEW_KEY", secrets.token_hex(32)).encode()


class DeliveredTest(BaseModel):
    """No file paths, previews, embeddings, or instructions to run a model."""

    job_id: str
    collection: str
    primary: str
    reports: list[SummaryGroup]
    mode: str
    criteria: str
    grouped: bool
    per_folder: bool
    blind: bool
    issue: TestIssue | None

    def receipt(self) -> str:
        # The renderer holds this in memory. An edited payload must never change
        # the measured recall, eligible extras or reference independence.
        data = self.model_dump_json().encode()
        tag = hmac.digest(_KEY, data, "sha256")
        return base64.b64encode(tag + data).decode("ascii")

    @classmethod
    def restore(cls, job_id: str, receipt: str) -> "DeliveredTest":
        try:
            raw = base64.b64decode(receipt, validate=True)
            tag, data = raw[:32], raw[32:]
            if hmac.compare_digest(tag, hmac.digest(_KEY, data, "sha256")):
                review = cls.model_validate_json(data)
                if job_id == review.job_id:
                    return review
        except ValueError:
            pass
        raise HTTPException(
            409, "This keeper test is no longer available. Run it again."
        )

    def reviewed_extras(self, opened: set[str] | None = None) -> list[str]:
        try:
            return sorted(
                Cache().reviewed_extras(
                    self.collection,
                    bytes.fromhex(self.primary),
                    (key for group in self.reports for key in group.eligible),
                    opened=opened or (),
                )
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
