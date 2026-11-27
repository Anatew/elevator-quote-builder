# Elevator Quote Builder

A local pre-sales demo that converts project requirements into an itemized elevator estimate. Select a model, capacity, floor stops, and add-ons such as IoT fault monitoring. Save an estimate and reopen its original breakdown from SQLite.

## Run the demo

With Python 3.11 or newer:

```sh
python app.py
```

Open [http://127.0.0.1:8001](http://127.0.0.1:8001). Try a passenger elevator with six stops, a 630 kg capacity, and IoT fault monitoring. Preview, save, then reload the page to check that the estimate persists.

```sh
python -m unittest -v
```

## JSON API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/options` | Read the catalog and supported inputs |
| POST | `/api/preview` | Calculate an estimate |
| POST | `/api/quotes` | Calculate and save an estimate |
| GET | `/api/quotes` | Return the latest 25 saved estimates |

Example request body:

```json
{"customer":"Demo Towers","model":"passenger","stops":6,"capacity_kg":630,"options":["monitoring"]}
```

The server validates all inputs and calculates prices using integer rupee amounts. Saved records retain the line items, total, and pricing version. The catalog uses fictional figures and excludes installation-specific costs and taxes. The IoT option is a quote line item. This local demo uses no real customer data or device connections.

![Elevator Quote Builder demo](docs/dashboard.png)
