from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session

from app.allocation import karma_tests
from app.analytics import Visit, get_visit, record_event
from app.auth import get_current_user
from app.db import get_session
from app.models import User
from app.schemas import NotifyOptIn, PackRead, PurchaseIntent
from app import store
from app.store import PACKS, store_source

router = APIRouter(prefix="/store", tags=["store"])


def _pack(pack_id: str):
    pack = PACKS.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="No such pack")
    return pack


@router.get("/packs", response_model=list[PackRead])
def list_packs():
    return [PackRead(id=pack.id, credits=pack.credits, price_cents=pack.price_cents) for pack in PACKS.values()]


@router.post("/intent", status_code=204)
def record_purchase_intent(
    intent: PurchaseIntent,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Someone clicked "Continue to payment". Payments aren't live, so this
    only records it, with the price and the user's karma tests looked up
    here rather than taken from the browser. Changes no balances."""
    if not store.CHECKOUT_OPEN:
        raise HTTPException(status_code=409, detail="Checkout isn't open yet")
    pack = _pack(intent.pack)
    record_event(
        session,
        visit,
        "purchase_intent",
        current_user.id,
        pack=pack.id,
        credits=pack.credits,
        price_cents=pack.price_cents,
        **{"from": store_source(intent.from_)},
        karma_tests_active=len(karma_tests(session, current_user)),
    )
    session.commit()
    return Response(status_code=204)


@router.post("/notify", status_code=204)
def opt_in_to_credits_email(
    opt_in: NotifyOptIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    visit: Visit = Depends(get_visit),
):
    """Email me when credits are available. The account's email is the
    address; the report lists everyone who asked."""
    pack_properties = {} if opt_in.pack is None else {"pack": _pack(opt_in.pack).id}
    record_event(session, visit, "purchase_notify_opt_in", current_user.id, **pack_properties)
    session.commit()
    return Response(status_code=204)
