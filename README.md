# ShareSpace

ShareSpace is a local buy/rent marketplace college project. This repository is a working local-first Django application with accounts, listings, natural-language search, English voice input, text-similarity recommendations, booking records, and a Razorpay Test Mode checkout path.

## Abstract

ShareSpace is a web-based local marketplace that brings buying and renting together on one platform. Users can create accounts, publish items with images, descriptions, locations, prices, and availability, then browse listings through search and filters. A natural-language search parser can recognise simple English phrases for item names, rental or purchase intent, locations, and price limits. Browser voice recognition can turn a spoken phrase into a search. A content-based recommendation module uses TF-IDF text features and cosine similarity to suggest listings with similar titles, categories, locations, and descriptions. Users can create rental or purchase bookings and review booking history. Razorpay Standard Checkout can be used in Test Mode, with payment signatures verified on the server before a booking is confirmed. An admin interface supports basic management of users, listings, bookings, and payment records. The project demonstrates how a local marketplace can organise listings and booking flows; it is a student prototype and does not provide production escrow, identity verification, messaging, or live payment settlement.

## Features included

- Registration, login, logout, password validation, and session handling.
- Listing create, edit, detail, image upload, category, location, buy/rent type, price, and deposit.
- Filters for type, category, location, and maximum price.
- Simple NLP query parsing for English text searches.
- Voice-to-text search using the browser Web Speech API where supported; normal text search is the fallback.
- TF-IDF and cosine-similarity recommendations using listing content.
- Rental bookings with inclusive date counting and overlap checks against confirmed bookings.
- Purchase booking flow and listing availability update after confirmation.
- Booking/payment history and Django admin screens.
- Razorpay Standard Checkout Test Mode with server-side signature verification.
- Local simulated payment path when no Razorpay keys are configured, clearly marked as not a real payment.

## Run it locally

Requirements: Python 3.12 or newer is recommended. Django 5.2 supports Python 3.10+, so Python 3.10 or 3.11 can use the 5.2 series. This project uses SQLite, which ships with Python.

### Windows PowerShell

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py createsuperuser
python manage.py runserver
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Sign up with two ordinary accounts to demonstrate an owner and renter. The sample owner (`demo_owner`) cannot log in; it exists to own starter listings. Admin is at `http://127.0.0.1:8000/admin/` after creating a superuser.

The initial schema is included. If the team later changes model fields, run `python manage.py makemigrations` and commit the generated migration file so all members use the same database structure.

## Razorpay Test Mode setup

1. Create/use a Razorpay account and select **Test Mode** in its dashboard.
2. Copy `.env.example` to `.env` if not already done.
3. Put the Test Mode Key ID and Key Secret in `.env` as `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`.
4. Keep `RAZORPAY_TEST_MODE=True`, restart Django, create a booking, and open checkout.
5. Check the payment result in the booking page and the test dashboard.

Never commit `.env`, share secret keys in chat, or use live keys for a college demonstration. Without keys, the app offers a separate local simulation button. It is not a gateway payment. Signature verification is performed on the server for the Razorpay path. The project uses the checkout callback for laptop-local confirmation; it does not claim to implement a publicly reachable webhook.

## Search examples

- `camera for rent in Kannur`
- `buy calculator under 600`
- `book in Kannur`

Voice search depends on browser support and microphone permission. If it is unavailable or the venue network blocks recognition, type the same phrase in the search box.

## Team plan

The four labels supplied are recorded as **H**, **A**, **AN**, and **FE**. See [`docs/TEAM_PLAN.md`](docs/TEAM_PLAN.md) for module ownership and collaboration steps, and [`docs/RUBRIC_MAP.md`](docs/RUBRIC_MAP.md) for a basic rubric outline.

## Important limits

- Laptop/local presentation setup; no public hosting configuration is included.
- SQLite is for the local demo. A public deployment should use PostgreSQL and production settings.
- No in-app messaging or identity document verification.
- A deposit is included in the test amount and stored in the booking record. The app does not hold real deposits in escrow or automatically refund them.
- Rental overlap checks are basic and confirm against already confirmed bookings. A production marketplace needs transaction locking, timeout/expiry logic, refunds, dispute handling, moderation, and stronger account controls.
- Test Mode only. Do not treat a browser success screen as proof of payment; the project verifies the returned signature server-side.

## Git workflow

Use one shared repository. Keep `main` runnable. Create small branches such as `h-listings`, `a-data-model`, `an-payments`, and `fe-search`. Open a pull request, get one teammate to review it, then merge. Never commit `.env`, `db.sqlite3`, uploaded images, or passwords.

## Suggested presentation order

1. Problem and objective.
2. Browse/filter and natural-language/voice search.
3. Listing details and recommendations.
4. Account, booking dates, and total calculation.
5. Razorpay Test Mode or clearly labelled local simulation.
6. Booking history and admin.
7. Architecture, ER diagram, module split, limitations, and next steps.
