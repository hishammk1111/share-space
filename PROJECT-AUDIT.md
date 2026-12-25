# ShareSpace audit · 25 December 2026

**Local rehearsal passed. The planned public payment launch has blockers.** The supplied demo login fails on a fresh installation, the gateway explicitly rejects live keys, and the repository lacks the requested Render Blueprint. The existing test suite passed all 11 tests. Browser writes used a disposable database on port 8014.

## Findings and smallest useful changes

| Priority | Evidence and consequence | Change and acceptance check |
|---|---|---|
| Launch blocker | Only test keys are accepted. Activity displays booking status (“Confirmed” or “Returned”) even when the payment has been captured. Swapping in live keys makes checkout unavailable. See `sharespace/gateway.py:18`, `static/app.js:7`, `static/app.js:271`. | Decide whether this release stays test-only. Display payment state separately from booking state. Verify the captured test payment ID and amount against the merchant dashboard before claiming the payment milestone. |
| Launch blocker | No `render.yaml`. The supplied startup command listens on loopback port 8000. The default database directory is inside the checkout. A clean checkout seeds an empty database on startup through the CLI. See `app.py:25`, `app.py:31`, `sharespace/store.py:13`. | Supply a production start command that initializes the schema, binds the service port, and uses the planned single worker. Configure persistent storage through SHARESPACE_DATA and verify a listing and receipt survive a redeploy. |
| High | A late captured payment can enter review. The existing late-capture test reaches that state. The administrator sees “requires administrator review” but has no action to resolve it. See `sharespace/market.py:145`, `sharespace/web.py:149`, `static/app.js:283`. | Give the operator a documented resolution process with a durable outcome. Check that the original competing reservation and both payment records remain traceable. |
| High | On 25 Dec the buyer proposed 28 Dec at 15:00, the moderator accepted, and the buyer could immediately mark the item collected. The administrator could also mark a separate rental returned before any recorded pickup. A return takes the reservation out of the active inventory check. See `sharespace/market.py:179`, `sharespace/web.py:146`, `sharespace/market.py:11`. | Define whether early handovers and returns without a recorded pickup are allowed. If handover follows the scheduled slot, enforce that sequence on the server and test inventory after each transition. |
| Demo blocker | The specified Aarav credentials produced “The email or password did not match” on a fresh installation. The seeder creates sample seller identities without login credentials. New account registration and subsequent login both worked. See `sharespace/store.py:72`. | Use registration in the demo script or provide an opt-in local demo account. Verify the documented path on a fresh database. |
| Test command | `python3 -m unittest test_sharespace -v` failed to import the module. `python3 -m unittest discover -v` ran all 11 tests successfully. The current suite already uses temporary directories. See `tests/test_marketplace.py:72`, `README.md:93`. | Align the acceptance script with discovery, or provide the required test entry point. Keep all 11 tests. |
| Mobile layout | At a nominal 320 px width, the catalogue measured 334 px across a 305 px content viewport. Rental detail measured 348 px across the same viewport. At 360 px, detail still overflowed by 3 px. The detail image and checkout form extended past the right edge. See `static/styles.css:5`. | Give grid children shrinkable widths and stack paired date inputs where necessary. Retest browse and checkout at 320 and 360 px with no horizontal scrolling. |
| Keyboard navigation | Tabbing from search reached “All items”. Opening an item then left focus on BODY after the catalogue was replaced. The main landmark already accepts programmatic focus. See `static/index.html:15`, `static/app.js:350`. | Move focus to the new heading or main landmark on page navigation. Preserve the user's place for in-page filter updates. Verify with keyboard and screen reader. |
| Filter behavior | Applying a valid date range automatically checked “Available only” even though the checkbox had been clear. The expression explicitly forces this on every date-range submission. See `static/app.js:98`. | Honor the checkbox independently, or label the date controls to explain that reserved listings will be excluded. Verify both checked and unchecked cases with a reserved item. |
| Operational risk | Order creation and verification email delivery perform external calls inside SQLite write transactions. A slow provider can hold up unrelated writes. This follows from the transaction boundaries. No provider outage or production latency was measured. See `sharespace/market.py:70`, `sharespace/market.py:99`, `sharespace/verification.py:35`, `sharespace/verification.py:49`. | Split external I/O from the write transaction while retaining a durable reservation, idempotent retry and OTP cooldown. Verify with a delayed fake provider and two simultaneous users. |

## Browser coverage

| Area | Observed |
|---|---|
| Catalogue | Fresh setup showed 14 listings. Searching “ukulele” yielded one. A nonsense search displayed the empty state. Clear restored the catalogue. Buy showed six sale listings. Selecting Outdoors narrowed the sale results to Canvas daypack. |
| Filters | A low maximum price produced zero matches. Reset restored results. A single date produced an inline chronological-range error. A complete date range applied successfully. |
| Authentication | Guest activity redirected to sign-in. Invalid demo credentials displayed an inline error. Registration returned the user to the requested activity page. Signing out and back in preserved both orders. |
| Publishing | Created a sale listing from the phone-width form with a real WebP upload and a fractional price of ₹25.50. The detail page showed the exact amount and disabled the owner's purchase control. |
| Rental | One camera rental day showed ₹1,350 including ₹1,000 deposit. Accepting the agreement and confirming rehearsal produced a receipt with a booking ID, DEMO reference, dates and terms. |
| Purchase | A ₹260 sale rehearsal produced a second order. Reopening its detail showed “Item reserved”. Refresh and subsequent sign-in retained the records. |
| Pickup and moderation | Buyer proposed a time. A separate moderator accepted on behalf of the sample seller. Buyer confirmed collection. Hide and Publish both toggled the audit listing. A rental return appeared in the buyer's activity. Timing exceptions are recorded above. |
| Account | With email delivery unconfigured, the account page displayed that state. OTP send, cooldown, rejection and successful verification ran in the automated suite with mocked delivery. |
| Responsive and accessibility | Checked desktop controls, tablet catalogue, phone-width listing creation, catalogue, activity and checkout. Inspected the rendered mobile filter panel, accessible names and tab behavior. The narrow-width and focus failures are recorded above. |

## Payment integrity

The automated gateway test confirmed a captured test fixture and repeated verification without creating a second order. It also rejected mismatched amounts, order IDs, refunded payments and an authorized-only payment. The server returns the stored booking when paid_at is already set. The browser's payment-failed listener only displays a notice and contains no order-status write. A late failure notice could still tell the shopper to retry even though a receipt already exists. A captured-then-failed callback sequence in the actual checkout widget remains unverified. Relevant code is in `sharespace/market.py:119`, `static/app.js:247` and `tests/test_marketplace.py`.

## Scale and verification limits

Ten sequential in-process requests per endpoint, with temporary SQLite data and synthetic repeated listing contents, gave these median times. They include application response serialization and test-client JSON decoding. They exclude networking, browser rendering and simultaneous shoppers.

| Listings | Catalogue | Single item detail |
|---:|---:|---:|
| 14 | 0.8 ms | 1.1 ms |
| 1,000 | 9.1 ms | 19.6 ms |

Each detail request loads the full catalogue and recomputes recommendation vectors. Browse returns the full catalogue and rebuilds matching cards on each search input. Measure realistic catalogue text and concurrent checkout traffic before drawing capacity conclusions. See `sharespace/web.py:94`, `sharespace/catalogue.py:68` and `static/app.js:52`.

Python compilation and JavaScript syntax checks passed. The 11 automated tests exercised authentication, recommendations, upload validation, role checks, pickup revisions, rental overlap, idempotency, OTP, gateway verification and late capture. Real SMTP delivery, provider checkout and dashboard reconciliation, Render deployment and persistence, sustained concurrent traffic, physical devices, cross-browser rendering and assistive-technology testing remain unverified. No application code, production settings or workspace marketplace records were changed during this audit.
