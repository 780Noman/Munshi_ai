"""Tenant routing: phone_number_id → business (PLAN §4)."""

from munshi_api import db
from munshi_shared.phone import normalize_pk_phone


async def business_by_phone_number_id(phone_number_id: str) -> dict | None:
    row = await db.fetchrow(
        "select * from businesses where phone_number_id = $1", phone_number_id
    )
    return dict(row) if row else None


async def get_or_create_customer(business_id: str, wa_phone: str,
                                 profile_name: str | None = None) -> dict:
    phone = normalize_pk_phone(wa_phone) if wa_phone.lstrip("+").startswith(("92", "0", "3")) \
        else wa_phone  # non-PK numbers kept raw (tourists / overseas Pakistanis)
    row = await db.fetchrow(
        """insert into customers (business_id, wa_phone, name, last_seen_at)
           values ($1, $2, $3, now())
           on conflict (business_id, wa_phone)
           do update set last_seen_at = now(),
                         name = coalesce(customers.name, excluded.name)
           returning *""",
        business_id, phone, profile_name,
    )
    return dict(row)


async def get_or_create_conversation(business_id: str, customer_id: str) -> dict:
    row = await db.fetchrow(
        """insert into conversations (business_id, customer_id)
           values ($1, $2)
           on conflict (business_id, customer_id)
           do update set updated_at = now()
           returning *""",
        business_id, customer_id,
    )
    return dict(row)


async def is_owner_phone(business_id: str, wa_phone: str) -> bool:
    """Owner-command allowlist (D4). Exact E.164 match only — never inferred."""
    try:
        phone = normalize_pk_phone(wa_phone)
    except ValueError:
        phone = wa_phone
    return bool(await db.fetchval(
        """select 1 from business_members
           where business_id = $1 and wa_phone = $2""",
        business_id, phone,
    ))
