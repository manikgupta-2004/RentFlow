"""Pure business-logic helpers for rent classification, billing months, and overdue rules."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import re

MONTH_RE = re.compile(r"^(\d{4})-(\d{2})(?:-\d{2})?$")


def parse_billing_month(raw_month):
    """Parse 'YYYY-MM' (or 'YYYY-MM-01') into date(year, month, 1)."""
    if not raw_month or not isinstance(raw_month, str):
        raise ValueError("Billing month must be formatted as YYYY-MM")
    match = MONTH_RE.match(raw_month.strip())
    if not match:
        raise ValueError("Billing month must be formatted as YYYY-MM")
    year = int(match.group(1))
    month = int(match.group(2))
    if year < 2000 or year > 2100 or month < 1 or month > 12:
        raise ValueError("Billing month year or month is out of valid range")
    return date(year, month, 1)


def parse_positive_money(raw_amount, field_name="Amount"):
    """Parse a positive monetary value rounded to 2 decimal places."""
    try:
        amount = Decimal(str(raw_amount))
        if not amount.is_finite() or amount <= 0:
            raise ValueError(f"{field_name} must be greater than 0")
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid positive number") from exc


def classify_rent_payment(amount_paid, expected_rent):
    """Classify a payment against expected monthly rent."""
    paid = Decimal(str(amount_paid)).quantize(Decimal("0.01"))
    expected = Decimal(str(expected_rent)).quantize(Decimal("0.01"))
    if paid == expected:
        return "matched"
    if paid < expected:
        return "underpaid"
    return "overpaid"


def is_month_overdue(billing_month_date, today=None, grace_period_days=5):
    """Return True once the grace period past the 1st of billing_month_date has elapsed.

    Rent is due on the 1st. With a 5-day grace period, days 1..5 are within grace
    and day 6+ (due_date + grace_period_days) is overdue.
    """
    ref_today = today or date.today()
    cutoff = billing_month_date + timedelta(days=int(grace_period_days))
    return ref_today >= cutoff


def get_active_rent_alerts(cursor, grace_period_days, owner_id, ref_date=None):
    """Return active (non-dismissed) rent alerts for the current month past grace period."""
    today = ref_date or date.today()
    month_date = date(today.year, today.month, 1)
    past_grace = is_month_overdue(
        month_date, today=today, grace_period_days=grace_period_days
    )

    if not past_grace:
        return {
            "billing_month": month_date.isoformat()[:7],
            "past_grace_period": False,
            "grace_period_days": int(grace_period_days),
            "count": 0,
            "alerts": [],
        }

    cursor.execute(
        """
        SELECT
            u.id AS unit_id,
            u.unit_number,
            u.address,
            u.tenant_name,
            u.monthly_rent,
            rp.amount_paid,
            rp.classification
        FROM units u
        LEFT JOIN rent_payments rp
            ON rp.unit_id = u.id AND rp.billing_month = %s
        LEFT JOIN rent_alert_dismissals rad
            ON rad.unit_id = u.id AND rad.billing_month = %s
        WHERE u.owner_id = %s
          AND u.is_archived = 0
          AND (rp.id IS NULL OR rp.classification = 'underpaid')
          AND rad.id IS NULL
        ORDER BY u.unit_number ASC
        """,
        (month_date, month_date, owner_id),
    )

    alerts = []
    for row in cursor.fetchall():
        monthly_rent = Decimal(str(row["monthly_rent"])).quantize(Decimal("0.01"))
        paid = (
            Decimal(str(row["amount_paid"])).quantize(Decimal("0.01"))
            if row["amount_paid"] is not None
            else Decimal("0.00")
        )
        shortfall = max(Decimal("0.00"), monthly_rent - paid)
        alerts.append(
            {
                "unit_id": row["unit_id"],
                "unit_number": row["unit_number"],
                "address": row["address"],
                "tenant_name": row["tenant_name"],
                "monthly_rent": float(monthly_rent),
                "amount_paid": float(paid),
                "shortfall": float(shortfall),
                "status": "underpaid" if row["classification"] == "underpaid" else "unpaid",
                "billing_month": month_date.isoformat()[:7],
            }
        )

    return {
        "billing_month": month_date.isoformat()[:7],
        "past_grace_period": True,
        "grace_period_days": int(grace_period_days),
        "count": len(alerts),
        "alerts": alerts,
    }
