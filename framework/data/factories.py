"""Synthetic, collision-resistant test data built with Faker."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass

from faker import Faker

SEED = int(os.getenv("FAKER_SEED", "20261028"))


def faker_for(test_id: str) -> Faker:
    """Deterministic per-test Faker so failures are reproducible."""
    fake = Faker("en_GB")
    fake.seed_instance(f"{SEED}:{test_id}")
    return fake


def unique_suffix() -> str:
    """Collision-resistant across parallel xdist workers."""
    return f"{os.getenv('PYTEST_XDIST_WORKER', 'gw0')}-{uuid.uuid4().hex[:8]}"


@dataclass(frozen=True)
class ContactMessage:
    name: str
    email: str
    topic: str
    message: str


@dataclass(frozen=True)
class ItemPayload:
    name: str
    price: float

    def as_json(self) -> dict[str, object]:
        return {"name": self.name, "price": self.price}


def contact_message(fake: Faker) -> ContactMessage:
    return ContactMessage(
        name=fake.name()[:50],
        email=fake.email(),
        topic=fake.random_element(["sales", "support", "other"]),
        message=fake.paragraph(nb_sentences=2),
    )


def item_payload(fake: Faker) -> ItemPayload:
    return ItemPayload(
        name=f"QA-{fake.word()}-{unique_suffix()}",
        price=float(fake.pydecimal(left_digits=3, right_digits=2, positive=True)),
    )
