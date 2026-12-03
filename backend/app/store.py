"""The fake-door credit store (docs/design/karma-store.md, Part 3): the
packs it offers, at the prices we'd really charge, and where people come to
it from. Nothing is sold yet. "Continue to payment" only records that
someone tried (app.routers.store), and tells them payments aren't live."""
from dataclasses import dataclass

# Whether the store offers packs and "Continue to payment" (the fake door).
# Off until the site is big enough for credits to be worth buying: with
# under ~10 people voting a day they'd buy almost nothing, and the few clicks
# would measure curiosity, not demand. Until then the store explains credits
# and only offers "email me when they're available". Turn it on at ~10
# people voting a day (docs/design/karma-store.md, "Before critical mass").
CHECKOUT_OPEN = False


@dataclass(frozen=True)
class Pack:
    id: str
    credits: int
    price_cents: int


# One set of prices, no price testing: with this few users, price arms
# would be too small to compare.
PACKS = {pack.id: pack for pack in (Pack("25", 25, 500), Pack("60", 60, 1000), Pack("150", 150, 2000))}

# Where a link to the store was, carried as ?from=, so we learn which moment
# makes people want credits. Anything else is recorded as OTHER_SOURCE.
STORE_SOURCES = ("header", "allocate_credits", "karma_test_limit", "out_of_karma", "compare")
OTHER_SOURCE = "other"


def store_source(value: str | None) -> str:
    return value if value in STORE_SOURCES else OTHER_SOURCE
