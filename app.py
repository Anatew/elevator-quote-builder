"""Run a local elevator quote demo with an itemized catalog and SQLite history."""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
CURRENCY = "INR"
PRICING_VERSION = "demo-1"
MAX_BODY = 8192
MODELS = {
    "passenger": {"label": "Passenger", "base": 720000, "capacities": [450, 630, 800, 1000]},
    "freight": {"label": "Freight", "base": 1180000, "capacities": [1000, 1500, 2000]},
    "stretcher": {"label": "Stretcher", "base": 1040000, "capacities": [1000, 1275, 1600]},
}
OPTIONS = {
    "monitoring": {"label": "IoT fault monitoring", "price": 48000},
    "backup": {"label": "Power-failure rescue", "price": 65000},
    "service": {"label": "Annual service plan", "price": 39000},
}
MIN_STOPS = 2
MAX_STOPS = 24


def build_quote(request):
    if not isinstance(request, dict):
        raise ValueError("Quote data must be a JSON object.")
    customer = request.get("customer")
    if not isinstance(customer, str) or not 1 <= len(customer.strip()) <= 80:
        raise ValueError("Enter a customer name of 1 to 80 characters.")
    model = request.get("model")
    if not isinstance(model, str) or model not in MODELS:
        raise ValueError("Select a valid elevator type.")
    stops = request.get("stops")
    if type(stops) is not int or not MIN_STOPS <= stops <= MAX_STOPS:
        raise ValueError(f"Enter a whole number between {MIN_STOPS} and {MAX_STOPS} for stops.")
    capacity = request.get("capacity_kg")
    specification = MODELS[model]
    if type(capacity) is not int or capacity not in specification["capacities"]:
        raise ValueError("Select an available capacity for this elevator type.")
    extras = request.get("options", [])
    if not isinstance(extras, list) or any(not isinstance(key, str) or key not in OPTIONS for key in extras):
        raise ValueError("Select only supported options.")
    if len(extras) != len(set(extras)):
        raise ValueError("Select each option once.")

    items = [{"label": specification["label"] + " elevator, first two stops", "amount": specification["base"]}]
    if stops > MIN_STOPS:
        items.append({"label": f"Additional stops × {stops - MIN_STOPS}",
                      "amount": 68000 * (stops - MIN_STOPS)})
    excess = capacity - specification["capacities"][0]
    if excess:
        items.append({"label": "Capacity upgrade", "amount": excess * 250})
    for key, option in OPTIONS.items():
        if key in extras:
            items.append({"label": option["label"], "amount": option["price"]})

    return {
        "customer": customer.strip(),
        "model": model,
        "model_label": specification["label"],
        "stops": stops,
        "capacity_kg": capacity,
        "options": [key for key in OPTIONS if key in extras],
        "items": items,
        "total": sum(item["amount"] for item in items),
        "currency": CURRENCY,
        "pricing_version": PRICING_VERSION,
    }


def initialize(database):
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL,
                snapshot TEXT NOT NULL
            )
        """)


def save_quote(database, quote):
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(sqlite3.connect(database)) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO quotes (created_at, snapshot) VALUES (?, ?)",
            (created_at, json.dumps(quote, ensure_ascii=False)),
        )
        return {**quote, "id": cursor.lastrowid, "created_at": created_at}


def recent_quotes(database):
    with closing(sqlite3.connect(database)) as connection:
        rows = connection.execute(
            "SELECT id, created_at, snapshot FROM quotes ORDER BY id DESC LIMIT 25"
        ).fetchall()
    return [{**json.loads(snapshot), "id": quote_id, "created_at": created_at}
            for quote_id, created_at, snapshot in rows]


def handler_for(database):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, body, content_type="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def respond_json(self, status, payload):
            self.respond(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/":
                self.respond(HTTPStatus.OK, (ROOT / "index.html").read_bytes(),
                             "text/html; charset=utf-8")
            elif path == "/api/options":
                self.respond_json(HTTPStatus.OK, {
                    "models": MODELS, "options": OPTIONS, "currency": CURRENCY,
                    "min_stops": MIN_STOPS, "max_stops": MAX_STOPS,
                })
            elif path == "/api/quotes":
                try:
                    quotes = recent_quotes(database)
                except sqlite3.Error:
                    self.respond_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Quote history is unavailable."})
                    return
                self.respond_json(HTTPStatus.OK, quotes)
            else:
                self.respond_json(HTTPStatus.NOT_FOUND, {"error": "Route not found."})

        def do_POST(self):
            path = urlsplit(self.path).path
            if path not in ("/api/preview", "/api/quotes"):
                self.respond_json(HTTPStatus.NOT_FOUND, {"error": "Route not found."})
                return
            if self.headers.get_content_type() != "application/json":
                self.respond_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Send application/json."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_BODY:
                    raise ValueError("Quote request size is invalid.")
                payload = json.loads(self.rfile.read(length))
                quote = build_quote(payload)
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.respond_json(HTTPStatus.BAD_REQUEST, {"error": "Send a valid JSON request."})
                return
            except ValueError as exc:
                self.respond_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            if path == "/api/preview":
                self.respond_json(HTTPStatus.OK, quote)
                return
            try:
                saved = save_quote(database, quote)
            except sqlite3.Error:
                self.respond_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Quote could not be saved."})
                return
            self.respond_json(HTTPStatus.CREATED, saved)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "quotes.sqlite3")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    try:
        initialize(args.db)
        with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(args.db)) as server:
            print(f"Quote builder: http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
