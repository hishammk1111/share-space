# ShareSpace

A local buy, sell and rent marketplace for a college demonstration. One Python process serves the interface and JSON API. SQLite stores the catalogue, accounts, photos, reservations, accepted rental terms and payment receipts. Fourteen sample listings are ready on first launch.

## Run it

On this machine, open a terminal in the project folder and run:

```bash
python3 app.py
```

Open [ShareSpace on localhost](http://127.0.0.1:8000). The default mode is **Local rehearsal**. A rehearsal creates a booking and a clearly labelled simulated receipt. Browse and rehearse offline. Accounts and bookings persist across restarts in `data/market.sqlite3`. Use Ctrl+C in the server terminal to stop it.

For a fresh Linux or macOS installation, use Python 3.10+ and install the project dependency first:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

If port 8000 is occupied, run `python3 app.py --port 8001` and open that port. Set `SHARESPACE_DATA` to a different directory to keep a separate rehearsal database. The server listens on loopback and is intended for a single-machine demo.

## Zero to 100 implementation map

| Milestone | What happens in the system | How to demonstrate it |
| --- | --- | --- |
| 0–15 | Create the local schema and seed the catalogue. Create an account, store a salted password hash and establish a cookie session. | Register as a student. Sign out and back in. |
| 15–35 | An owner publishes a photo, description, use-case tags, pickup area and sale or daily price. The catalogue supports text, type, category, area, maximum price and availability filters. | Add an item from one account and find it from a second account. |
| 35–50 | A buyer selects a sale item or an inclusive rental date range. The app shows the subtotal, deposit and agreement. The server calculates the amount in integer paise and checks inventory in a database transaction. | Book a two-day camera rental. Try the same dates from another account. |
| 50–65 | Fit a content-based TF-IDF model to visible listing text. Rank available sale accessories by cosine similarity and show their strongest shared terms. | Open the camera, bridal outfit and dumbbells. Explain the recommendations. |
| 65–85 | Complete a local rehearsal or create a Razorpay test order. Verify captured gateway payments on the server. Save the booking, amount, mode, payment reference and accepted terms. | Open **My activity → Receipt and booking details**. Repeat with test keys for the payment rubric. |
| 85–95 | An administrator reviews accounts, hides or republishes listings, inspects orders and confirms rental returns. Owners can confirm returns for their listings. | Confirm a return and check that the item can be booked for those dates again. |
| 95–100 | Run automated checks, rehearse the browser flow, then perform one gateway transaction and match its payment ID to the Razorpay Test Mode dashboard. | The final external check requires the merchant's test credentials and internet access. |

## Local pickup and optional email verification

Sellers enter a public landmark and city. The listing and receipt open that location in Google Maps. Buyers can browse and book without sharing phone numbers, home addresses or device location. The sample landmarks are in Bengaluru. Each new seller chooses their own locality.

After checkout, either participant proposes a pickup time in **My activity**. The other opens **Refresh activity** to accept or propose a different time. Rental pickup is scheduled on the first rental day. After inspecting and receiving the item, the buyer selects **I collected the item**. For a fictional sample seller, a separate administrator can act as seller from **Admin**. The demo uses local collection and has no courier integration.

Email verification is optional. To deliver codes, set the SMTP settings shown in `.env.example` locally, using a STARTTLS-capable mail provider and a permitted sender address. Restart the app. In **Your account**, send the code, then enter the six digits from the inbox. Codes expire after ten minutes, allow five guesses and have a one-minute resend cooldown. A successful check adds an **Email verified** badge. It establishes access to the mailbox. Inspect the physical item at handover. Earlier campus approvals do not carry over as email verification.

## A five-minute rubric walkthrough

1. Create a local buyer account. Open **Mirrorless camera kit** and scroll to **Goes with this item**. The tripod is for sale and shares camera, photography and travel terms.
2. Select two consecutive days and accept the rental agreement. The server computes ₹350 × 2 + ₹1,000 deposit = **₹1,700**. Show the deposit and the final total before confirming.
3. Choose **Confirm local rehearsal** to practise. Open the receipt in **My activity**. The reference starts with `DEMO-`. For the assessed gateway transaction, use the test setup below and a fresh available date or sale item.
4. From another account, try renting the camera for the same dates. ShareSpace rejects the overlap. For a sale, one confirmed purchase consumes the single unit.
5. For an admin demo, register an account and promote it from a second terminal in this project directory. Substitute that account's email:

   ```bash
   python3 app.py --make-admin student@example.edu
   ```

   Refresh the browser and open **Admin**. Inspect email verification status, hide or publish a listing, inspect the transaction reference, or confirm receipt of a returned rental.

## Add Razorpay at the end

1. Get a **Test Mode** Key ID and Key Secret from your Razorpay account. Configure automatic capture for the test checkout. See the [Razorpay Standard Checkout integration guide](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/).
2. Copy `.env.example` to `.env` in this folder. Fill the two blank values using a local editor. Use plain values without quotes. The key ID begins with `rzp_test_`. The secret stays on the server. Environment variables with the same names take precedence.
3. Restart `python3 app.py`. The checkout form now displays **Razorpay Test Mode**. Open **Gold-tone jhumka earrings** for a single ₹260 test purchase, or choose a rental and review its total.
4. Choose **Continue to Razorpay** and complete one documented test payment. Check the receipt in ShareSpace and find the same order ID, payment ID and amount in the Test Mode dashboard. Capture a screenshot of each for the evaluation.
5. If the checkout closes or a callback is interrupted, open **My activity**. Use **Resume checkout** within the 15-minute hold, or **Check payment status** to reconcile a captured payment against the server's stored order. Failed or unconfirmed attempts do not create a paid receipt. See [Fetch payments for an order](https://razorpay.com/docs/api/orders/fetch-payments/).

The browser receives the public key ID and server-created order. The server checks the callback HMAC using its stored order ID, then checks the captured payment's ID, order, amount, currency and refund amount. A repeated verification returns the existing receipt. An expired checkout that was later captured enters manual review if another booking now conflicts. Rehearsals retain their original label after switching modes.

## Explain the ML in the viva

Each visible product is one document. The model tokenises its title, category, description and activity tags. Tags count twice to emphasise intended use. For term *t* in *N* listings, smoothed inverse document frequency is `1 + ln((1 + N) / (1 + df(t)))`. Multiply this by the term count and L2-normalise each vector. A dot product of the normalised vectors gives cosine similarity.

The currently selected rental or purchase is the query. Eligible candidates are available sale items that share at least one activity tag or the same category. The app excludes the source item, ranks the candidates by score and displays up to three positive matches. The explanation uses the terms with the largest contributions to the score. This handles new listings immediately. Match quality depends on useful descriptions and tags.

| Demo input | Expected first recommendation |
| --- | --- |
| Mirrorless camera kit | Compact travel tripod |
| Embroidered bridal lehenga | Gold-tone jhumka earrings |
| Dumbbell pair | Resistance band set |

All three pairs are checked in the tests. They are curated demonstration cases. To evaluate generalisation, ask classmates to label suitable accessories for previously unseen listings, then measure how many of each listing's top three suggestions they judged useful.

## Suggested next improvements

- **First priority — recommendation evaluation.** Collect independent relevance judgements across categories. Use those results to tune the tag weight and candidate filter.
- **Second priority — rental returns.** Add a return-condition photo if the rubric gives marks for the rental lifecycle.
- **If the app moves beyond the demo**, add payment webhooks and a refund ledger. This version records the deposit in the total and the physical return separately. A return does not issue a refund. Escrow, payouts, voice search and image recognition are future extensions.

## Verify and locate the implementation

```bash
python3 -m unittest discover -v
```

The tests create temporary databases. Gateway tests replace the remote API with representative responses and exercise server-side verification. Completing one external Razorpay Test Mode checkout is the remaining merchant-account check.

| File | Responsibility |
| --- | --- |
| `app.py` | Local server, optional payment settings and admin promotion |
| `sharespace/store.py` | Schema, sample data, password hashing and database connections |
| `sharespace/web.py` | Browser API, sessions, photo ingestion, activity and admin routes |
| `sharespace/market.py` | Availability, rental totals, reservations, settlement and reconciliation |
| `sharespace/gateway.py` | Razorpay Orders and Payments requests and signature checking |
| `sharespace/catalogue.py` | Sample catalogue, TF-IDF vectors, cosine ranking and match explanations |
| `static/` | Browser interface and locally bundled sample product images |
| `tests/test_marketplace.py` | End-to-end API checks for the demo flows |

<details>
<summary>Sample photo provenance</summary>

The first nine WebP photos in `static/images/` came from one generated contact sheet. The five additional photos used the built-in image generator with this prompt for each subject (teal canvas daypack, mahogany soprano ukulele, blue cast iron kettlebell, folding wooden stool, compact black binoculars): “Square studio product photo of a single [subject], fully visible, centered on matte sand background, soft angled daylight, no lettering or logos.” They depict fictional catalogue items. Uploaded photos are kept in SQLite.

**Generation prompt**

> Use case: product-mockup. Create one square editorial product photography contact sheet for a college marketplace catalogue: exact seamless 3 columns by 3 rows of equal square cells, no margins or gutters. Each cell has one independent full, centered object occupying about 70% of its own square, product studio photograph, distinctive shadows, tactile finish, soft angled sunlight, matte seamless colored cyclorama. Top row left to right: a beautiful retro silver-and-black mirrorless digital camera with attached black lens on salmon terracotta background; a small olive-green camping dome tent on light warm beige; a natural blond acoustic guitar diagonally placed on dusty blue. Middle row left to right: richly embroidered wine-colored Indian bridal lehenga skirt and matching blouse on a headless mannequin on warm sand; a pair of ornate golden Indian jhumka earrings on muted pink; a set of charcoal dumbbells on muted sage green. Bottom row left to right: a rolled set of colorful fitness resistance bands on pale yellow; a single black portable three-legged camera tripod on foggy blue grey; a simple metal olive-green angled desk lamp on pale warm stone. All nine images must be fully photographic, not illustrations. Smooth plain backgrounds in every cell, all subjects entirely inside their respective squares. No borders, lettering, logos or watermarks.

</details>
