"""Reads dates from typed questions and says so when one is ambiguous, instead of guessing."""
import calendar
import re
from datetime import date, timedelta

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))


class AmbiguousDate(ValueError):
    pass


def _day(y: int, m: int, d: int) -> date:
    try:
        return date(y, m, d)
    except ValueError as exc:
        raise AmbiguousDate(f"{y}-{m:02d}-{d:02d} isn't a real date.") from exc


def find_dates(text: str, today: date, assume_next: bool = False) -> list[date]:
    """Every single day named in the text, in order. `assume_next` fills a missing year with the next occurrence."""
    text, found = text.lower(), []
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", text):
        found.append((m.start(), _day(*map(int, m.groups()))))
    for m in re.finditer(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text):
        a, b, y = map(int, m.groups())
        if a <= 12 and b <= 12 and a != b:
            raise AmbiguousDate(f"{m.group()} could be read two ways. Write the month as a word or use YYYY-MM-DD.")
        found.append((m.start(), _day(y, a, b) if a <= 12 else _day(y, b, a)))
    for m in re.finditer(rf"\b({_MONTH})\.? (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (\d{{4}}))?", text):
        month, day = MONTHS[m.group(1)], int(m.group(2))
        if m.group(3):
            value = _day(int(m.group(3)), month, day)
        elif assume_next:
            value = _day(today.year, month, day)
            value = value if value >= today else _day(today.year + 1, month, day)
        else:
            raise AmbiguousDate(f"Which year do you mean by {m.group().title()}?")
        found.append((m.start(), value))
    for word, offset in (("today", 0), ("tomorrow", 1)):
        for m in re.finditer(rf"\b{word}\b", text):
            found.append((m.start(), today + timedelta(days=offset)))
    return [d for _, d in sorted(found)]


def find_period(text: str, today: date) -> tuple[date, date] | None:
    low = text.lower()
    if re.search(r"\b(recent(ly)?|lately|last quarter|this quarter|last year|past year|last month|fiscal)\b", low):
        raise AmbiguousDate("That period could mean different dates. Give a year, a quarter such as Q3 2026, or a start and end date.")
    if m := re.search(r"\bq([1-4]) (\d{4})\b", low):
        q, y = int(m.group(1)), int(m.group(2))
        end = date(y, q * 3, calendar.monthrange(y, q * 3)[1])
        return date(y, q * 3 - 2, 1), min(end, today)
    days = find_dates(text, today)
    if len(days) == 2:
        return days[0], days[1]
    if m := re.search(rf"\b({_MONTH}) (\d{{4}})\b", low):
        y, mo = int(m.group(2)), MONTHS[m.group(1)]
        return date(y, mo, 1), min(date(y, mo, calendar.monthrange(y, mo)[1]), today)
    if "this year" in low:
        return date(today.year, 1, 1), today
    if m := re.search(r"\b(?:in|during|for) (20\d{2})\b", low):
        y = int(m.group(1))
        return date(y, 1, 1), min(date(y, 12, 31), today)
    return None
