import json
import urllib.request

API = "https://api.example.com/customers"
OUT = "/home/etl/output/report.csv"


def fetch_customers():
    data = urllib.request.urlopen(API).read()
    return json.loads(data)["customers"]


def load_orders(path="/home/etl/data/orders.csv"):
    rows = []
    for line in open(path):
        parts = line.strip().split(",")
        try:
            rows.append({"order_id": parts[0],
                         "customer_id": parts[1],
                         "amount": float(parts[2])})
        except:
            pass
    return rows


def add_country(orders, customers, cache={}):
    for o in orders:
        for c in customers:
            if c["id"] == o["customer_id"]:
                o["country"] = c["country"]
        cache[o["order_id"]] = o
    return list(cache.values())


def totals_by_country(orders):
    totals = {}
    for o in orders:
        if "country" not in o:
            continue
        country = o["country"]
        totals[country] = totals.get(country, 0) + o["amount"]
    return totals


def main():
    print("starting")
    customers = fetch_customers()
    orders = load_orders()
    orders = add_country(orders, customers)
    totals = totals_by_country(orders)
    with open(OUT, "w") as f:
        f.write("country,total\n")
        for k, v in totals.items():
            f.write(k + "," + str(v) + "\n")
    print("done")


main()
