# Chapter 4 rules (source of truth for the text)

## Q06 spec: Keep the latest record per key (Medium, chapter 04-cleaning-dedup-time)

File: `companion/chapters/04-cleaning-dedup-time/q06_latest_per_key.py`

```python
def latest_per_key(records, key="customer_id", ts="updated_at", tie="ingest_id") -> list[dict]:
```

Rules (state them in the question text):

1. `records` is any iterable of dicts, possibly a one-shot generator. Iterate it once. Memory may grow with the number of distinct keys, not with the number of records (no sorting or materializing the whole input).
2. Return one dict per distinct value of `key`: the record with the latest `ts`.
3. `ts` values are ISO 8601 strings that may carry different UTC offsets (`2026-03-05T14:30:00+01:00`, `2026-03-05T13:30:00Z`). Compare them as instants. A timestamp without an offset is treated as UTC.
4. Equal instants: the record with the larger `tie` value wins. Every record that has the `key` field also has the `tie` field (a record without it raises `KeyError`).
5. A record whose `ts` is missing, `None` or an empty string only wins when no record with that key has a timestamp; among those, the larger `tie` wins.
6. Records without the `key` field are skipped.
7. Output is sorted by key value ascending. Returned dicts have the same content as the input dicts (do not reformat timestamps, do not add fields). Never mutate the input dicts.

Demo: running the file as a script prints the result for this sample, one line per record as `<customer_id> <city> <updated_at>` (spec v2, 2026-11-30: v1 printed whole dicts, which broke the 66-character limit):

```python
SAMPLE = [
    {"ingest_id": 1, "customer_id": 101, "city": "Lisbon",  "updated_at": "2026-03-01T09:00:00Z"},
    {"ingest_id": 2, "customer_id": 101, "city": "Porto",   "updated_at": "2026-03-05T14:30:00+01:00"},
    {"ingest_id": 3, "customer_id": 102, "city": "Leeds",   "updated_at": "2026-03-02T08:15:00Z"},
    {"ingest_id": 4, "customer_id": 102, "city": "York",    "updated_at": "2026-03-02T09:15:00+01:00"},
    {"ingest_id": 5, "customer_id": 103, "city": "Bonn",    "updated_at": None},
    {"ingest_id": 6, "customer_id": 103, "city": "Cologne", "updated_at": "2026-02-20T10:00:00"},
    {"ingest_id": 7, "customer_id": 104, "city": "Oslo",    "updated_at": ""},
]
```

## Q07 spec: Normalize messy values and count what changed (Medium)

File: `companion/chapters/04-cleaning-dedup-time/q07_normalize_values.py`

```python
def clean_rows(rows, numeric=(), text=(), lower=()):
    """Return (cleaned_rows, changes) where changes is a collections.Counter."""
```

Rules (state them in the question text):

1. `rows` is an iterable of dicts whose values are strings or `None`. Return new dicts, same keys, same order of rows. Never mutate the input. Fields missing from a row are not added.
2. Null tokens, for every field: if the value stripped and lowercased is one of `""`, `"n/a"`, `"na"`, `"null"`, `"none"`, `"-"`, the output is `None` and `changes["null_token"]` goes up by one. A value that is already `None` stays `None` and is not counted.
3. Fields in `numeric` become `decimal.Decimal`. Strip spaces first. Amounts come in US style (`1,234.50`) or European style (`1.234,50`): if the last `,` or `.` has one or two digits after it (at the end), it is the decimal separator; every other `,` or `.` is a thousands separator and is removed (`"1,234"` is `1234`, `"12,5"` is `12.5`, `"1.234.567"` is `1234567`). A leading `-` is allowed. If the result is not a finite decimal number, the output is `None` and `changes["invalid_number"]` goes up. If a separator was removed or a comma became the decimal point, count `changes["number_format"]`. (Simplified 2026-12-05: one rule instead of a list of separator cases.) "A finite decimal number" means whatever `decimal.Decimal()` accepts, so underscores (`"1_000"`), exponents (`"1e3"` becomes `1E+3`) and non-ASCII digits (`"\u0663"`) pass as numbers and are not counted as a format change; pre-validate with `re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", ...)` if only ASCII digits may pass (2026-12-05, review C15).
4. Fields in `lower`: strip, collapse runs of whitespace to one space, lowercase. Count `changes["lowercased"]` when the result differs from the input.
5. Fields in `text`: strip and collapse runs of whitespace to one space. Count `changes["whitespace"]` when the result differs.
6. Any other field passes through unchanged (rule 2 still applies). Each field value is counted at most once, under the first rule that applies (null token first).

Demo: running the file prints each cleaned row on one line as `name | email | amount` (use `None` for missing), then the changes as `key: count` lines sorted by key, for this input (`numeric=("amount",)`, `text=("name",)`, `lower=("email",)`):

```python
ROWS = [
    {"name": "  Ana   Silva ", "email": "Ana@Example.COM", "amount": "1,234.50"},
    {"name": "Ben", "email": " ben@example.com", "amount": "1.234,50"},
    {"name": "N/A", "email": "null", "amount": "12,5"},
    {"name": "Cara", "email": "cara@example.com", "amount": "abc"},
    {"name": "Dev", "email": None, "amount": " 99 "},
]
```

## Q08 spec: Sessionize click events with a 30-minute gap (Medium)

File: `companion/chapters/04-cleaning-dedup-time/q08_sessionize.py`

```python
def sessionize(events, gap_minutes=30) -> list[dict]:
```

Rules (state them in the question text):

1. `events` is an iterable of dicts with `user_id` (str), `ts` (ISO 8601 string) and other fields. Input is in no particular order. Timestamps may carry different UTC offsets; compare them as instants; no offset means UTC. Events whose `ts` is missing, `None` or empty are skipped.
2. Within each user, order events by instant; equal instants keep their input order.
3. A user's first event starts session 1. A new session starts when the gap from the previous event of the same user is strictly greater than `gap_minutes`; a gap of exactly `gap_minutes` stays in the same session. Equal timestamps are always in the same session.
4. Return one dict per session: `{"session_id": f"{user_id}-{n}", "user_id": ..., "start": datetime, "end": datetime, "events": int, "duration_s": int}`. `n` counts from 1 per user in time order. `start` and `end` are aware datetimes in UTC. `duration_s` is whole seconds from start to end (0 for a one-event session).
5. Output sorted by `user_id`, then `start`.
6. `gap_minutes <= 0` raises `ValueError`.

Demo: running the file prints one line per session as `session_id start end events duration_s`, with start and end formatted as `HH:MM` UTC, for this input:

```python
EVENTS = [
    {"user_id": "u2", "ts": "2026-03-01T09:00:00Z", "event": "view"},
    {"user_id": "u1", "ts": "2026-03-01T11:31:00+01:00", "event": "click"},
    {"user_id": "u1", "ts": "2026-03-01T09:00:00Z", "event": "view"},
    {"user_id": "u1", "ts": "2026-03-01T09:30:00Z", "event": "view"},
    {"user_id": "u1", "ts": "2026-03-01T10:00:00Z", "event": "view"},
    {"user_id": "u2", "ts": "2026-03-01T09:00:00Z", "event": "click"},
    {"user_id": "u2", "ts": None, "event": "view"},
]
```

## Q09 spec: Daily counts in a time zone, half-open days, missing days filled (Medium)

File: `companion/chapters/04-cleaning-dedup-time/q09_daily_counts.py`

```python
def daily_counts(timestamps, tz="UTC", start=None, end=None) -> list[tuple[date, int]]:
```

Rules (state them in the question text):

1. `timestamps` is an iterable of ISO 8601 strings that may carry different UTC offsets; no offset means UTC. A value that cannot be parsed, including one that is not a string, raises `ValueError` whose message contains the bad value.
2. Convert each instant to the time zone `tz` (an IANA name for `zoneinfo.ZoneInfo`) and count it on that local calendar date. Days are half-open: from local midnight included to the next local midnight excluded, so an event exactly at midnight belongs to the new day.
3. A day is a calendar day in `tz`, so a daylight saving change gives a 23 or 25 hour day but still one row.
4. `start` and `end` are optional `datetime.date` values (inclusive). The output has one row for every date from `start` to `end`, with 0 for dates without events. When either is `None`, use the earliest or latest local date in the data. Events outside the range are ignored. No data and no range gives `[]`. `start > end` raises `ValueError`.
5. Output is a list of `(date, count)` tuples sorted by date.

Demo: running the file prints one line per day as `YYYY-MM-DD count` for `tz="America/New_York"` and these timestamps (US daylight saving time starts on 2026-03-08):

```python
TS = [
    "2026-03-08T04:59:59Z",
    "2026-03-08T05:00:00Z",
    "2026-03-09T03:59:00Z",
    "2026-03-09T04:00:00Z",
    "2026-03-11T12:00:00-05:00",
]
```

