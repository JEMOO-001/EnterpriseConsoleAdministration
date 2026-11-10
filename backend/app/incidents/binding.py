"""Full original/operator assertion identity without inferring health or cause."""

from datetime import timedelta

from app.incidents.models import plain_text


def text_valid(value, maximum, multiline=False):
    try:
        return isinstance(value, str) and len(value) <= maximum and plain_text(value, multiline) == value
    except ValueError:
        return False


def members_valid(members, at):
    if len({member.id for member in members}) != len(members):
        return False
    for member in members:
        if member.verified_opening:
            if (
                member.probe is None
                or member.anchor_id is None
                or member.opened_at is None
                or member.opened_at > at
                or ((member.current_state != "unknown") != (member.policy_revision is not None))
                or (member.policy_revision is not None and member.policy_revision < 1)
            ):
                return False
        elif (
            member.probe is not None
            or member.opened_at is not None
            or member.anchor_id is not None
            or member.policy_revision is not None
            or member.current_state != "unknown"
        ):
            return False
    return True


def record_valid(record):
    return (
        text_valid(record.title, 120)
        and members_valid(record.members, record.changed_at)
        and record.status == ("resolved" if record.action == "resolve" else "open")
        and (record.action == "resolve" or record.revision <= 100)
        and (
            record.id == record.incident_id
            and record.revision == 1
            and record.note is None
            and all(member.verified_opening for member in record.members)
            if record.action == "create"
            else record.revision >= 2 and text_valid(record.note, 1000, True)
        )
    )


def original_valid(preview):
    return (
        preview.state == "preview"
        and preview.result is None
        and preview.expires_at - preview.created_at == timedelta(minutes=2)
        and preview.revision <= 100
        and text_valid(preview.title, 120)
        and members_valid(preview.members, preview.created_at)
        and preview.proposed_status == ("resolved" if preview.action == "resolve" else "open")
        and (preview.action != "note" or preview.revision < 100)
        and (
            preview.id == preview.incident_id
            and preview.revision == 0
            and preview.note is None
            and all(member.verified_opening for member in preview.members)
            if preview.action == "create"
            else preview.revision >= 1 and text_valid(preview.note, 1000, True)
        )
    )


def result_matches(preview, result):
    return (
        record_valid(result)
        and result.id == preview.id
        and result.incident_id == preview.incident_id
        and result.revision == preview.revision + 1
        and result.action == preview.action
        and result.status == preview.proposed_status
        and result.title == preview.title
        and result.note == preview.note
        and result.members == preview.members
        and preview.created_at <= result.changed_at < preview.expires_at
    )
