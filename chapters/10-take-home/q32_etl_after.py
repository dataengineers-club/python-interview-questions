"""Revenue by country from an orders CSV and a customers API."""
import argparse
import csv
import json
import logging
import urllib.request
from decimal import Decimal, InvalidOperation

log = logging.getLogger(__name__)
FIELDS = ("order_id", "customer_id", "amount")


def fetch_customers(url, opener=urllib.request.urlopen,
                    timeout=10):
    with opener(url, timeout=timeout) as response:
        data = json.load(response)
    countries = {}
    for customer in data["customers"]:
        countries[customer["id"]] = customer["country"]
    return countries


def load_orders(path):
    good, bad = [], []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            line = reader.line_num
            if not all(row.get(name) for name in FIELDS):
                bad.append({"line": line,
                            "reason": "missing field"})
                continue
            try:
                amount = Decimal(row["amount"])
            except InvalidOperation:
                amount = None
            if amount is None or not amount.is_finite():
                bad.append({"line": line, "reason": "bad amount"})
                continue
            good.append({"order_id": row["order_id"],
                         "customer_id": row["customer_id"],
                         "amount": amount})
    return good, bad


def add_country(orders, countries):
    matched, unmatched = [], []
    for order in orders:
        country = countries.get(order["customer_id"])
        if country is None:
            unmatched.append(order)
        else:
            matched.append({**order, "country": country})
    return matched, unmatched


def totals_by_country(orders):
    totals = {}
    for order in orders:
        country = order["country"]
        total = totals.get(country, Decimal(0))
        totals[country] = total + order["amount"]
    return dict(sorted(totals.items()))


def write_report(path, totals):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["country", "total"])
        for country, total in totals.items():
            writer.writerow([country, f"{total:.2f}"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--api-url", required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(levelname)s %(message)s")

    countries = fetch_customers(args.api_url)
    orders, bad = load_orders(args.orders)
    matched, unmatched = add_country(orders, countries)
    totals = totals_by_country(matched)
    write_report(args.out, totals)

    log.info("rows read: %d", len(orders) + len(bad))
    log.info("bad rows: %d", len(bad))
    log.info("unmatched orders: %d", len(unmatched))
    log.info("countries written: %d", len(totals))
    if bad or unmatched:
        log.warning("dropped %d bad rows, %d unmatched orders",
                    len(bad), len(unmatched))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
