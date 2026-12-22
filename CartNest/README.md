# CartNest

A small retail store with an inventory console, per-user cart and atomic demo checkout. Prices are whole INR. No money changes hands.

## Run locally

Extract the whole folder. Open it in VS Code. Use Python 3.11+ in the terminal. On Windows replace python with py -3 if needed.

    python app.py

Open http://127.0.0.1:18091/ and register. Windows users can also double-click start.bat. This mode needs no pip packages. SQLite data stays in local.db. Stop with Ctrl+C. Local tokens reset on restart. Use a separate browser tab for each role.

## Demo walkthrough

1. Register a customer and add two different items. Change quantities, place an order and inspect order history.
2. Register a second user called manager. Promote it below. Sign back in to create, edit or archive products and see all orders.
3. Reduce stock below a customer's cart quantity. Checkout rejects the entire order without taking any stock. Archived products stay in order history.

Promote only a username you personally registered. Stop the local server, run the following, then start it again.

    python app.py promote manager

## Test

    python -m unittest -v

Tests exercise the WSGI JSON interface with a temporary SQLite database. The tests ignore DATABASE_URL and do not modify your demo data.

## REST reference

Use JSON bodies. POST /api/register and POST /api/login return token, name and role. Use a username with 3–32 ASCII letters, digits, dots, underscores or hyphens and a password of 10–128 characters. Registration example

    {"name":"demo_user","password":"sample-only-812","role":"customer"}

Public registration allows customer only. Login takes name and password. For every other route set Authorization to Bearer followed by a space and the token. The HS256 JWT lasts one hour. The UI keeps it in memory. Sign out clears the page but does not revoke an issued token.

| Endpoint | Body or result |
|---|---|
| GET /api/products | Active catalog, including archived entries for admins |
| POST /api/products | Admin only. {"name":"Tray","price":450,"stock":8} |
| PATCH /api/products/1 | Admin only. {"price":420,"stock":4} also reactivates |
| DELETE /api/products/1 | Admin archives item |
| GET /api/cart | Items and current total |
| PUT /api/cart | {"product":1,"qty":2} sets quantity. Use zero to remove |
| POST /api/orders | {"total":698} use the current cart total |
| GET /api/orders | Own orders, or all orders for admin |

PostgreSQL locks cart and product rows during checkout. The server calculates prices, verifies total and stock, saves a purchase snapshot and clears purchased lines within one transaction.

Errors include HTTP 400 for invalid input, 401 for login errors, 403 for role violations and 409 for conflicts.

## PostgreSQL and Docker deployment

Install Docker with Compose v2. From the project folder, generate random secrets once and run the containers.

    python configure.py
    docker compose up --build -d
    docker compose logs web

For Docker, open http://127.0.0.1:8001/. Stop the local SQLite server before using Docker. PostgreSQL starts with its own separate data volume. Register manager again inside this version and promote using

    docker compose exec web python app.py promote manager

Stop with docker compose down. Keep .env private. The container runs Waitress on loopback through the host port. For a private Linux server copy the source, generate fresh secrets there, run Compose and use an SSH tunnel from your laptop.

    ssh -L 8001:127.0.0.1:8001 user@your-server

## Scope

This is a learning project using Python WSGI and SQL. app.py contains routing, authentication and transactions. schema.sql defines tables. frontend/ui.js connects the browser to the API. Use fictional data. Before public deployment add HTTPS, request throttling, account verification, security review, backups and production monitoring. No payment gateway or shipping service is connected.

## Wishlist and fulfillment
Use GET /api/wishlist for saved product IDs. PUT or DELETE /api/wishlist accepts {"product":1}. To advance an order as an admin, POST /api/orders/1/advance with {"step":1} to pack, then 2 to ship and 3 to deliver. The server rejects skipped and repeated transitions. These are simulated fulfillment events.
