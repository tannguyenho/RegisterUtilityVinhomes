"""Đóng băng danh sách khung giờ × sân sẽ thử, đọc từ Vinhomes Resident lúc hẹn giờ.

Lúc mở cổng Vinhomes chậm và chưa cho đọc trước giờ mở, nên worker không đọc gì
trước lượt gửi đầu: mọi mã cần cho lệnh đặt được chụp sẵn ở đây.
"""
from datetime import date, datetime

from zoneinfo import ZoneInfo

from backend.models import BookingCandidate, BookingConfig
from backend.vinhomes_client import AuthenticationError, BookingError, VinhomesClient

MAX_CANDIDATES = 20
DAY_MS = 86_400_000
_DATE_FORMAT = "%d/%m/%Y %H:%M:%S"


class CandidateError(BookingError):
    """The saved selection cannot be turned into a booking list; the user must fix it."""


def build_candidates(
    client: VinhomesClient,
    config: BookingConfig,
    *,
    today: date | None = None,
) -> tuple[list[BookingCandidate], list[str]]:
    """Return candidates in try order (slot priority, then Vinhomes court order) and log notes."""
    utility_id = config.utility_id
    if utility_id is None or not config.time_constraint_ids:
        raise CandidateError("Choose a utility and at least one time slot first")
    notes: list[str] = []
    zone = ZoneInfo(config.timezone)
    target = datetime.strptime(config.booking_date, _DATE_FORMAT).date()

    shift_ms = 0
    try:
        slots = client.booking_times(utility_id, config.booking_date, config.timezone)
    except AuthenticationError:
        raise
    except BookingError:
        # Trước giờ mở Vinhomes trả HTTP 400 cho ngày đích. Mã khung giờ và mã sân
        # không đổi giữa các ngày, nên đọc danh mục của hôm nay rồi dời giờ bắt đầu.
        reference = today or datetime.now(zone).date()
        if reference == target:
            raise
        slots = client.booking_times(utility_id, reference.strftime(_DATE_FORMAT), config.timezone)
        shift_ms = (target - reference).days * DAY_MS
        notes.append(
            f"Target date not readable yet; courts listed from the {reference.strftime('%d/%m/%Y')} catalog"
        )

    by_id = {slot.id: slot for slot in slots}
    candidates: list[BookingCandidate] = []
    for time_constraint_id in config.time_constraint_ids:
        slot = by_id.get(time_constraint_id)
        if slot is None:
            raise CandidateError(f"Time slot {time_constraint_id} is not offered for this utility")
        places = client.places(utility_id, None, slot.from_time, time_constraint_id)
        if config.place_mode == "exact":
            places = [place for place in places if place.id == config.place_id]
            if not places:
                raise CandidateError(f"The chosen court is not offered in time slot {slot.label}")
        for place in places:
            candidates.append(
                BookingCandidate(
                    time_constraint_id=time_constraint_id,
                    slot_label=slot.label,
                    from_time=slot.from_time + shift_ms,
                    place_id=place.id,
                    place_utility_id=(
                        config.place_utility_id if config.place_mode == "exact" else place.place_utility_id
                    ),
                    place_name=place.name,
                )
            )

    if not candidates:
        raise CandidateError("Vinhomes Resident returned no courts for the chosen time slots")
    if len(candidates) > MAX_CANDIDATES:
        candidates = candidates[:MAX_CANDIDATES]
        notes.append(f"Candidate list capped at {MAX_CANDIDATES} courts")

    _check_tickets(client, config, candidates[0], notes)
    return candidates, notes


def _check_tickets(
    client: VinhomesClient,
    config: BookingConfig,
    first: BookingCandidate,
    notes: list[str],
) -> None:
    if first.place_utility_id is None:
        return
    try:
        ticket = client.ticket_info(
            config.booking_date, first.place_utility_id, first.time_constraint_id, config.timezone
        )
    except AuthenticationError:
        raise
    except BookingError:
        notes.append("Ticket limits could not be read yet; the saved ticket count was not checked")
        return
    min_ticket = ticket.details.get("minTicket")
    max_ticket = ticket.details.get("maxTicket")
    if isinstance(min_ticket, int) and config.resident_ticket < min_ticket:
        raise CandidateError(
            f"This utility requires at least {min_ticket} resident tickets, "
            f"but the saved selection has {config.resident_ticket}"
        )
    if isinstance(max_ticket, int) and config.resident_ticket > max_ticket:
        raise CandidateError(
            f"This utility allows at most {max_ticket} resident tickets, "
            f"but the saved selection has {config.resident_ticket}"
        )
