"""Owner daily 8pm digest (D4): today's numbers, tomorrow's schedule,
needs_human list. Sent by the worker; also on-demand via 'digest' command."""

from datetime import timedelta

from munshi_api import db
from munshi_api.agent.owner import notify_owner
from munshi_shared.i18n import t
from munshi_shared.money import rupees
from munshi_shared.timeutil import KARACHI, fmt_local_time, utcnow


async def send_daily_digest(business: dict) -> None:
    lang = business.get("default_lang", "ur_roman")
    now_local = utcnow().astimezone(KARACHI)
    today = now_local.date()
    tomorrow = today + timedelta(days=1)

    stats = await db.fetchrow(
        """select
             count(*) filter (where status in ('confirmed','completed')
                              and (starts_at at time zone 'Asia/Karachi')::date = $2) as today_count,
             count(*) filter (where status = 'no_show'
                              and (starts_at at time zone 'Asia/Karachi')::date = $2) as today_noshow,
             count(*) filter (where status = 'pending_deposit') as pending_deposits
           from bookings where business_id = $1""",
        business["id"], today,
    )
    secured = await db.fetchval(
        """select coalesce(sum(s.deposit_paisa),0) from bookings b
           join services s on s.id = b.service_id
           where b.business_id = $1 and b.deposit_state = 'verified'
             and (b.starts_at at time zone 'Asia/Karachi')::date = $2""",
        business["id"], today,
    )
    tomorrow_rows = await db.fetch(
        """select b.starts_at, s.name_en, st.name as staff_name, c.name as customer_name
           from bookings b
           join services s on s.id = b.service_id
           join staff st on st.id = b.staff_id
           join customers c on c.id = b.customer_id
           where b.business_id = $1 and b.status in ('confirmed','pending_deposit')
             and (b.starts_at at time zone 'Asia/Karachi')::date = $2
           order by b.starts_at""",
        business["id"], tomorrow,
    )
    needs_human = await db.fetch(
        """select c.name, c.wa_phone from conversations conv
           join customers c on c.id = conv.customer_id
           where conv.business_id = $1 and conv.needs_human limit 5""",
        business["id"],
    )

    lines = [t("owner_digest_header", lang, business=business["name"]),
             f"• Aj: {stats['today_count']} bookings, {stats['today_noshow']} no-show",
             f"• Deposits secured: {rupees(int(secured or 0))}",
             f"• Pending deposits: {stats['pending_deposits']}"]
    lines.append(f"\n🗓 Kal ({tomorrow:%a %d %b}): {len(tomorrow_rows)} bookings")
    for b in tomorrow_rows[:10]:
        lines.append(f"  {fmt_local_time(b['starts_at'])} {b['name_en']} — "
                     f"{b['customer_name'] or '?'} ({b['staff_name']})")
    if needs_human:
        lines.append("\n🙋 Needs human:")
        for n in needs_human:
            lines.append(f"  {n['name'] or n['wa_phone']}")

    await notify_owner(business, "\n".join(lines))
