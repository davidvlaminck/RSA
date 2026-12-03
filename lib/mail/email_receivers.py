"""Locating the mail receivers table inside a report workbook.

Reports used to declare a named range ``Overzicht!emails`` pointing at the rows
holding the receivers. That named range is not present in every workbook, so the
receivers are now found by looking for the table itself: a header row with an
``Email`` column, followed by one row per receiver. Blank rows in between are
skipped, because the sheet also contains the report description and the
instruction text above the table.

Expected layout (headers may appear on any row, columns may be in any order)::

    Emails
    De service laat toe om e-mails te versturen. ...
    Email | Frequentie | Laatst verzonden
    a@b.be| Wijziging | 2026-02-02 05:54:20
            |           |
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

EMAIL_ADDRESS_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

EMAIL_HEADERS = {'email', 'e-mail', 'emailadres', 'emailadres(s)', 'emails', 'mail'}
FREQUENCY_HEADERS = {'frequentie', 'frequency'}
LAST_SENT_HEADERS = {'laatst verzonden', 'laatstverzonden', 'last sent', 'lastsent'}

ALLOWED_FREQUENCIES = ('Dagelijks', 'Wekelijks', 'Maandelijks', 'Jaarlijks', 'Wijziging')


def _normalize(value: Any) -> str:
    return str(value).strip().lower() if value is not None else ''


def is_email_address(value: Any) -> bool:
    return bool(EMAIL_ADDRESS_RE.match(str(value).strip())) if value is not None else False


def find_email_table_header(rows: list[list[Any]]) -> tuple[int, int, int, int] | None:
    """Return ``(header_row, email_col, frequency_col, last_sent_col)``.

    Column indexes are 1-based and 0 means "not present". ``header_row`` is 1-based
    to match spreadsheet row numbering. Returns None when no header row is found.

    The sheet also carries a section heading reading just "Emails" above the real
    table, so a row is only accepted as the header when it also names the frequency
    column. The last such row wins, in case the table is repeated further down.
    """
    candidates: list[tuple[int, int, int, int]] = []
    for index, row in enumerate(rows):
        normalized = [_normalize(cell) for cell in row]
        email_col = next((i + 1 for i, cell in enumerate(normalized) if cell in EMAIL_HEADERS), 0)
        if not email_col:
            continue
        frequency_col = next((i + 1 for i, cell in enumerate(normalized) if cell in FREQUENCY_HEADERS), 0)
        last_sent_col = next((i + 1 for i, cell in enumerate(normalized) if cell in LAST_SENT_HEADERS), 0)
        if not last_sent_col:
            last_sent_col = email_col + 2
        if frequency_col:
            candidates.append((index + 1, email_col, frequency_col, last_sent_col))
    return candidates[-1] if candidates else None


def build_mail_receiver_entries(rows: list[list[Any]], sheet_name: str = '') -> list[dict[str, Any]]:
    """Turn the rows of a sheet into mail receiver entries.

    Only rows with a valid email address below the header count as a receiver, so
    the description and instruction rows above the table are ignored. Blank rows
    between receivers are skipped as well. Each entry carries the absolute cell of
    the "Laatst verzonden" column so the timestamp can be written back after
    sending.
    """
    header = find_email_table_header(rows)
    if header is None:
        return []
    header_row, email_col, frequency_col, last_sent_col = header

    entries: list[dict[str, Any]] = []
    for index in range(header_row, len(rows)):
        row = rows[index]
        email = row[email_col - 1] if len(row) >= email_col else None
        if not is_email_address(email):
            continue

        frequency = row[frequency_col - 1] if frequency_col and len(row) >= frequency_col else None
        frequency = str(frequency).strip() if frequency is not None else ''
        last_sent = row[last_sent_col - 1] if len(row) >= last_sent_col else None

        entries.append({
            'mail': str(email).strip(),
            'frequency': frequency,
            'last_update': _format_timestamp(last_sent),
            'cell': f'{_column_letter(last_sent_col)}{index + 1}',
            'sheet': sheet_name,
        })
    return entries


def to_named_range(entries: list[dict[str, Any]]) -> list[list[Any]]:
    """Convert entries to the ``[[mail, frequency, last_update], ...]`` shape send_mails expects."""
    return [[entry['mail'], entry['frequency'], entry['last_update']] for entry in entries]


def _format_timestamp(value: Any) -> str:
    """Render a "Laatst verzonden" cell as '%Y-%m-%d %H:%M:%S', empty when unusable.

    Excel hands back a datetime object while Google Sheets returns the already
    formatted string; send_mails parses this value, so both need to end up the same.
    """
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d 00:00:00')
    return str(value).strip()


def _column_letter(column: int) -> str:
    letters = ''
    while column > 0:
        column, remainder = divmod(column - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters
