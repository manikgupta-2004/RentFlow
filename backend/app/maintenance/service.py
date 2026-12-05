"""Maintenance request lifecycle rules, validation, and immutable history helpers."""

VALID_PRIORITIES = ("low", "medium", "high", "urgent")
VALID_STATUSES = ("Reported", "Triaged", "Scheduled", "Resolved")
STATUS_LOOKUP = {s.lower(): s for s in VALID_STATUSES}

ALLOWED_TRANSITIONS = {
    "Reported": {"Triaged"},
    "Triaged": {"Scheduled"},
    "Scheduled": {"Resolved"},
    "Resolved": {"Triaged"},
}


def normalize_priority(raw_priority, default="medium"):
    """Validate and normalize request priority."""
    value = (raw_priority or default).strip().lower()
    if value not in VALID_PRIORITIES:
        raise ValueError(
            f"Invalid priority '{raw_priority}'. Allowed: {', '.join(VALID_PRIORITIES)}"
        )
    return value


def normalize_status(raw_status):
    """Validate and normalize request status."""
    if not raw_status or not isinstance(raw_status, str):
        raise ValueError("Status is required")
    canonical = STATUS_LOOKUP.get(raw_status.strip().lower())
    if not canonical:
        raise ValueError(
            f"Invalid status '{raw_status}'. Allowed: {', '.join(VALID_STATUSES)}"
        )
    return canonical


def validate_status_transition(current_status, target_status, assigned_contractor_count):
    """Enforce Goal 4 lifecycle transition rules and return canonical target status."""
    target = normalize_status(target_status)

    if target == current_status:
        raise ValueError(f"Maintenance request is already in '{current_status}' status")

    allowed_next = ALLOWED_TRANSITIONS.get(current_status, set())
    if target not in allowed_next:
        if current_status == "Resolved" and target == "Reported":
            raise ValueError(
                "Invalid transition: reopening a Resolved request must return it to Triaged, not Reported"
            )
        raise ValueError(
            f"Invalid transition from {current_status} to {target}. "
            f"Allowed next status: {', '.join(sorted(allowed_next))}"
        )

    if target == "Scheduled" and int(assigned_contractor_count) < 1:
        raise ValueError(
            "Cannot move maintenance request to Scheduled without at least one assigned contractor"
        )

    return target


def append_history(
    cursor,
    request_id,
    event_type,
    actor_id,
    previous_status=None,
    new_status=None,
    target_user_id=None,
    note=None,
):
    """Append an immutable entry to maintenance_history (never updates or deletes)."""
    cursor.execute(
        """
        INSERT INTO maintenance_history (
            request_id, event_type, previous_status, new_status,
            actor_id, target_user_id, note
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            request_id,
            event_type,
            previous_status,
            new_status,
            actor_id,
            target_user_id,
            note,
        ),
    )
