try:
    import stripe
except ImportError:
    stripe = None

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import settings
from src.orders.models import Order, OrderStatusHistory
from src.orders.enums import OrderStatus, PaymentStatus
from src.common.exceptions import http_400


async def _find_order_for_stripe_event(
    session: AsyncSession, payment_intent: str | None, order_public_id: str | None
) -> Order | None:
    if order_public_id:
        result = await session.execute(
            select(Order).where(Order.public_id == order_public_id)
        )
        order = result.scalar_one_or_none()
        if order:
            return order
    if payment_intent:
        result = await session.execute(
            select(Order).where(Order.stripe_payment_intent_id == payment_intent)
        )
        return result.scalar_one_or_none()
    return None


async def process_stripe_webhook(
    session: AsyncSession, payload: bytes, sig_header: str
) -> dict:
    if stripe is None or not settings.STRIPE_WEBHOOK_SECRET:
        raise http_400("Stripe webhook is not configured on this server")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except (ValueError, getattr(stripe, "error", Exception).SignatureVerificationError):
        raise http_400("Invalid webhook signature")

    event_type = event.get("type")
    data = event.get("data", {}).get("object", {})
    metadata = data.get("metadata") or {}

    if event_type == "checkout.session.completed":
        payment_intent = data.get("payment_intent") or data.get("id")
        order = await _find_order_for_stripe_event(
            session, payment_intent, metadata.get("order_public_id")
        )
        if order:
            prev_status = order.status
            order.status = OrderStatus.CONFIRMED
            order.payment_status = PaymentStatus.PAID
            if payment_intent:
                order.stripe_payment_intent_id = str(payment_intent)
            session.add(order)
            session.add(
                OrderStatusHistory(
                    order_id=order.id,
                    from_status=prev_status,
                    to_status=OrderStatus.CONFIRMED,
                    changed_by="system:stripe_webhook",
                    note="Payment confirmed via Stripe webhook",
                )
            )
            await session.commit()
            await session.refresh(order)

        return {"received": True, "status": "confirmed"}

    if event_type == "payment_intent.payment_failed":
        payment_intent = data.get("id")
        order = await _find_order_for_stripe_event(
            session, payment_intent, metadata.get("order_public_id")
        )
        if order:
            order.payment_status = PaymentStatus.FAILED
            session.add(order)
            await session.commit()

        return {"received": True, "status": "failed"}

    return {"received": True, "type": event_type}
