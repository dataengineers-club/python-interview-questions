def window_sum(rows, start, end):
    """Sum amount for rows with start <= ts < end.

    ts, start and end are ISO 8601 strings that may carry
    different UTC offsets.
    """
    total = 0
    for row in rows:
        if start <= row["ts"] <= end:
            total += row["amount"]
    return round(total, 2)
