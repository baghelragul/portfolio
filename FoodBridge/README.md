# FoodBridge

A surplus-food pickup board for donors, NGOs and administrators. Search uses a case-insensitive locality or city substring. No GPS or maps.

## Run locally

Extract the whole folder. Open it in VS Code. Use Python 3.11+ in the terminal. On Windows replace python with py -3 if needed.

    python app.py

Open http://127.0.0.1:18092/ and register. Windows users can also double-click start.bat. This mode needs no pip packages. SQLite data stays in local.db. Stop with Ctrl+C. Local tokens reset on restart. Use a separate browser tab for each role.

## Demo walkthrough

1. Register a donor. List 10 portions of rice in Paldi, Ahmedabad and select a future pickup deadline within seven days.
2. Register an NGO in another tab. Search for Paldi and request pickup. Another NGO cannot reserve the same listing.
3. Refresh the donor tab. Approve or reject the request. The assigned NGO can refresh and confirm collection after approval.
4. Register manager and promote it below. Sign back in to see counts by user role, listings and portions by status. Only Collected portions represent completed pickups. Admin can cancel pending listings.
5. Deadlines use Unix seconds on the API. The browser converts local time. Expiry is evaluated on API access. Refresh to see changes.

Promote only a username you personally registered. Stop the local server, run the following, then start it again.

    python app.py promote manager

## Test

    python -m unittest -v

Tests exercise the WSGI JSON interface with a temporary SQLite database. The tests ignore DATABASE_URL and do not modify your demo data.

## REST reference

Use JSON bodies. POST /api/register and POST /api/login return token, name and role. Use a username with 3–32 ASCII letters, digits, dots, underscores or hyphens and a password of 10–128 characters. Registration example

    {"name":"demo_user","password":"sample-only-812","role":"donor"}

Choose donor or ngo at registration. Login takes name and password. For every other route set Authorization to Bearer followed by a space and the token. The HS256 JWT lasts one hour. The UI keeps it in memory. Sign out clears the page but does not revoke an issued token.

| Endpoint | Purpose |
|---|---|
| GET /api/donations?area=Paldi | Filter visible listings |
| POST /api/donations | Donor supplies food and area strings, portions integer and deadline in Unix seconds |
| POST /api/donations/1/request | NGO reserves open listing |
| POST /api/donations/1/release | Assigned NGO withdraws pending request |
| POST /api/donations/1/approve | Owner approves request |
| POST /api/donations/1/reject | Owner reopens listing |
| POST /api/donations/1/collect | Assigned NGO confirms approved pickup |
| POST /api/donations/1/cancel | Owner or admin cancels |
| GET /api/dashboard | Admin totals |

Actions need no body. Each state change checks ownership and previous state inside the database update.

Errors include HTTP 400 for invalid input, 401 for login errors, 403 for role violations and 409 for conflicts.

## PostgreSQL and Docker deployment

Install Docker with Compose v2. From the project folder, generate random secrets once and run the containers.

    python configure.py
    docker compose up --build -d
    docker compose logs web

Open the same URL as above. Stop the local SQLite server before using Docker. PostgreSQL starts with its own separate data volume. Register manager again inside this version and promote using

    docker compose exec web python app.py promote manager

Stop with docker compose down. Keep .env private. The container runs Waitress on loopback through the host port. For a private Linux server copy the source, generate fresh secrets there, run Compose and use an SSH tunnel from your laptop.

    ssh -L 18092:127.0.0.1:18092 user@your-server

## Scope

This is a learning project using Python WSGI and SQL. app.py contains routing, authentication and transactions. schema.sql defines tables. frontend/ui.js connects the browser to the API. Use fictional data. Before public deployment add HTTPS, request throttling, account verification, security review, backups and production monitoring. No NGO verification, food inspection, address matching or actual delivery service is provided.
