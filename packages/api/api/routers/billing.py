"""Billing router for credit purchases and management."""

from datetime import datetime
from urllib.parse import urlsplit
from uuid import UUID

import stripe
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, HttpUrl, ValidationError
from supabase import create_client

from ..config import Settings, get_settings
from ..dependencies import CurrentUser, SupabaseClient
from ..services.credits import CreditService

router = APIRouter()

# Credit packages available for purchase
CREDIT_PLANS = [
    {"id": "credits_100", "credits": 100, "price_cents": 200, "description": "100 credits"},
    {"id": "credits_500", "credits": 500, "price_cents": 800, "description": "500 credits"},
    {"id": "credits_2000", "credits": 2000, "price_cents": 2500, "description": "2000 credits"},
]


class BalanceResponse(BaseModel):
    """Response for balance endpoint."""

    balance: int
    user_id: str


class PlanResponse(BaseModel):
    """Credit plan information."""

    id: str
    credits: int
    price_cents: int
    description: str
    available: bool


class CheckoutRequest(BaseModel):
    """Request to create a checkout session."""

    plan_id: str
    success_url: HttpUrl
    cancel_url: HttpUrl


class CheckoutResponse(BaseModel):
    """Response with checkout session URL."""

    checkout_url: str
    session_id: str


class TransactionResponse(BaseModel):
    """Transaction record."""

    id: str
    amount: int
    type: str
    stripe_payment_id: str | None
    created_at: datetime


class TransactionsListResponse(BaseModel):
    """List of transactions."""

    transactions: list[TransactionResponse]
    total: int


@router.get("/balance", response_model=BalanceResponse)
async def get_balance(user: CurrentUser, supabase: SupabaseClient):
    """Get current credit balance for the authenticated user."""
    credit_service = CreditService(supabase)
    balance = await credit_service.get_balance(user.id)

    return BalanceResponse(balance=balance, user_id=user.id)


def _configured_price(plan: dict, settings: Settings) -> str:
    if not settings.stripe_secret_key.strip() or not settings.stripe_webhook_secret.strip():
        return ""
    return getattr(settings, f"stripe_price_id_{plan['credits']}", "").strip()


@router.get("/plans", response_model=list[PlanResponse])
async def get_plans():
    """Expose the same prices and availability to every checkout screen."""
    settings = get_settings()
    return [
        PlanResponse(**plan, available=bool(_configured_price(plan, settings)))
        for plan in CREDIT_PLANS
    ]


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(request: CheckoutRequest, user: CurrentUser):
    settings = get_settings()
    plan = next((p for p in CREDIT_PLANS if p["id"] == request.plan_id), None)
    if not plan:
        raise HTTPException(400, "Invalid plan")
    price_id = _configured_price(plan, settings)
    if not price_id:
        raise HTTPException(503, "Purchases are unavailable for this plan.")
    for url in (request.success_url, request.cancel_url):
        parts = urlsplit(str(url))
        if f"{parts.scheme}://{parts.netloc}" not in settings.cors_origins:
            raise HTTPException(400, "Unrecognized checkout return address.")

    client = stripe.StripeClient(settings.stripe_secret_key)
    try:
        # A misconfigured price must never charge a different amount from the UI.
        price = await client.v1.prices.retrieve_async(price_id)
        if (
            not price.active
            or price.type != "one_time"
            or price.currency != "usd"
            or price.unit_amount != plan["price_cents"]
        ):
            raise HTTPException(503, "This checkout price is unavailable.")
        session = await client.v1.checkout.sessions.create_async(
            {
                "mode": "payment",
                "payment_method_types": ["card"],
                "line_items": [{"price": price_id, "quantity": 1}],
                "success_url": str(request.success_url),
                "cancel_url": str(request.cancel_url),
                "client_reference_id": user.id,
                "metadata": {
                    "user_id": user.id,
                    "plan_id": plan["id"],
                    "credits": str(plan["credits"]),
                },
            }
        )
    except stripe.StripeError as exc:
        raise HTTPException(502, "Could not start Stripe Checkout.") from exc
    if not session.url:
        raise HTTPException(502, "Stripe did not return a checkout link.")
    return CheckoutResponse(checkout_url=session.url, session_id=session.id)


class CheckoutMetadata(BaseModel):
    user_id: UUID
    plan_id: str
    credits: int


class PaidSession(BaseModel):
    id: str
    client_reference_id: UUID
    mode: str
    amount_total: int
    currency: str
    metadata: CheckoutMetadata


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(None, alias="Stripe-Signature"),
):
    """Fulfill paid Checkout sessions once, including concurrent webhook retries."""
    settings = get_settings()
    if not stripe_signature:
        raise HTTPException(400, "Missing Stripe-Signature header")
    if not settings.stripe_webhook_secret.strip():
        raise HTTPException(503, "Stripe webhooks are disabled.")
    try:
        event = stripe.Webhook.construct_event(
            await request.body(), stripe_signature, settings.stripe_webhook_secret
        ).to_dict()
    except stripe.SignatureVerificationError as exc:
        raise HTTPException(400, "Invalid signature") from exc
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise HTTPException(400, "Invalid event") from exc

    if event.get("type") not in (
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
    ):
        return {"status": "ignored"}
    try:
        session = event["data"]["object"]
        if session["payment_status"] != "paid":
            return {"status": "pending"}
        paid = PaidSession.model_validate(session)
    except (KeyError, TypeError, ValidationError) as exc:
        raise HTTPException(400, "Invalid checkout session") from exc

    plan = next((p for p in CREDIT_PLANS if p["id"] == paid.metadata.plan_id), None)
    if (
        not plan
        or not paid.id.startswith("cs_")
        or paid.mode != "payment"
        or paid.client_reference_id != paid.metadata.user_id
        or paid.metadata.credits != plan["credits"]
        or paid.amount_total != plan["price_cents"]
        or paid.currency != "usd"
    ):
        raise HTTPException(400, "Checkout details do not match the credit plan.")

    supabase = create_client(settings.supabase_url, settings.supabase_service_key)
    await CreditService(supabase).add_credits(
        str(paid.metadata.user_id), plan["credits"], stripe_payment_id=paid.id
    )
    return {"status": "ok"}


@router.get("/transactions", response_model=TransactionsListResponse)
async def get_transactions(
    user: CurrentUser,
    supabase: SupabaseClient,
    limit: int = 50,
    offset: int = 0,
):
    """Get transaction history for the authenticated user."""
    credit_service = CreditService(supabase)
    transactions = await credit_service.get_transactions(user.id, limit=limit, offset=offset)

    return TransactionsListResponse(
        transactions=[TransactionResponse(**t) for t in transactions],
        total=len(transactions),
    )
