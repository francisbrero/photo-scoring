"""Credit service for managing user credit balances and transactions."""

import asyncio

from supabase import Client


class InsufficientCreditsError(Exception):
    """Raised when user doesn't have enough credits for an operation."""

    def __init__(self, required: int, available: int):
        self.required = required
        self.available = available
        super().__init__(f"Insufficient credits: required {required}, available {available}")


class CreditService:
    """Service for credit balance management and transaction logging."""

    def __init__(self, supabase: Client):
        self.supabase = supabase

    async def get_balance(self, user_id: str) -> int:
        """A read must not create a zero balance that suppresses the first-use trial."""
        query = self.supabase.table("credits").select("balance").eq("user_id", user_id)
        rows = (await asyncio.to_thread(query.execute)).data
        return rows[0]["balance"] if rows else 0

    async def _change(
        self, user_id: str, kind: str, amount: int, payment_id: str | None = None
    ) -> int:
        """Let Postgres lock the balance and write its ledger entry in one transaction."""
        if amount <= 0:
            raise ValueError("Credit amount must be positive")
        query = self.supabase.rpc(
            "apply_credit_change",
            {
                "p_user_id": user_id,
                "p_kind": kind,
                "p_amount": amount,
                "p_payment_id": payment_id,
            },
        )
        result = (await asyncio.to_thread(query.execute)).data
        if not result["applied"] and kind == "inference":
            raise InsufficientCreditsError(amount, result["balance"])
        return result["balance"]

    async def deduct_credit(self, user_id: str, amount: int = 1) -> int:
        return await self._change(user_id, "inference", amount)

    async def add_credits(self, user_id: str, amount: int, stripe_payment_id: str) -> int:
        return await self._change(user_id, "purchase", amount, stripe_payment_id)

    async def refund_credit(self, user_id: str, amount: int = 1) -> int:
        return await self._change(user_id, "refund", amount)

    async def grant_trial_credits(self, user_id: str, amount: int = 5) -> int:
        return await self._change(user_id, "trial", amount)

    async def get_transactions(self, user_id: str, limit: int = 50, offset: int = 0) -> list[dict]:
        """Get user's transaction history.

        Args:
            user_id: The user's ID
            limit: Maximum number of transactions to return
            offset: Number of transactions to skip

        Returns:
            List of transaction records, newest first
        """
        query = (
            self.supabase.table("transactions")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
        )
        return (await asyncio.to_thread(query.execute)).data or []
