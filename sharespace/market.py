import os
import re
import secrets
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from . import gateway

TERMS = "I agree to collect the item in the listed area and return it in the same condition by the last rental day. The displayed deposit is included in the checkout total. Deposit returns are handled separately by the owner."
ACTIVE = "(b.status='confirmed' OR (b.status='pending' AND b.expires>?))"
LISTINGS = """SELECT l.*, u.name AS owner_name, u.verified AS owner_verified, (u.email IS NULL) AS demo_owner FROM listings l JOIN users u ON l.owner=u.id"""
BOOKINGS = """SELECT b.*, l.title, l.kind, l.area, l.owner, l.photo, u.name AS buyer_name, p.slot, p.proposed_by, p.agreed, p.collected, COALESCE(p.revision,0) AS revision, (seller.email IS NULL) AS demo_owner
              FROM bookings b JOIN listings l ON b.listing=l.id JOIN users u ON u.id=b.buyer JOIN users seller ON seller.id=l.owner LEFT JOIN pickup p ON p.booking=b.id"""

class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()

def dates(start, end):
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        raise Problem("Choose a start date and an end date.")
    if first < today() or last < first:
        raise Problem("Choose today or later and end on or after the start date.")
    if last.year > 9998:
        raise Problem("Choose a valid end date.")
    return first.isoformat(), last.isoformat(), (last-first).days + 1

def catalogue(db, start=None, end=None):
    if start or end:
        start, end, _ = dates(start, end)
    else:
        start = end = today().isoformat()
    rows = db.execute(f"""SELECT items.*, NOT EXISTS(
        SELECT 1 FROM bookings b WHERE b.listing=items.id AND {ACTIVE}
        AND (items.kind='sale' OR (b.start<=? AND b.end>=?))) AS available
        FROM ({LISTINGS}) AS items WHERE hidden=0 ORDER BY id""", (int(time.time()), end, start))
    return [dict(row) for row in rows]

def blocked(db, listing, start, end, skip=""):
    return db.execute(f"""SELECT 1 FROM bookings b WHERE b.listing=? AND {ACTIVE} AND b.id!=?
                          AND (b.start IS NULL OR (b.start<=? AND b.end>=?)) LIMIT 1""",
                      (listing, int(time.time()), skip, end, start)).fetchone() is not None

def booking_dto(row):
    record = dict(row)
    record.pop("request_key", None)
    if record["status"] == "pending" and record["expires"] <= time.time():
        record["status"] = "expired"
    if record["status"] == "pending" and record["mode"] == "razorpay_test":
        record["key_id"] = os.environ.get("RAZORPAY_KEY_ID", "")
    return record

def booking(db, ident):
    row = db.execute(BOOKINGS + " WHERE b.id=?", (ident,)).fetchone()
    if not row:
        raise Problem("Booking could not be found.", 404)
    return row

def reserve(db, user_id, form):
    key = form.get("request_key")
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9-]{12,80}", key):
        raise Problem("Reopen the item and try again.")
    db.execute("BEGIN IMMEDIATE")
    previous = db.execute("SELECT id FROM bookings WHERE buyer=? AND request_key=?", (user_id,key)).fetchone()
    if previous:
        return booking_dto(booking(db, previous["id"]))
    listing_id = form.get("listing")
    if type(listing_id) is not int:
        raise Problem("Choose a listing.")
    item = db.execute("SELECT * FROM listings WHERE id=? AND hidden=0", (listing_id,)).fetchone()
    if not item:
        raise Problem("This listing is unavailable.", 404)
    if user_id == item["owner"]:
        raise Problem("You own this listing.")
    start, end, days, terms = None, None, 1, ""
    if item["kind"] == "rent":
        start, end, days = dates(form.get("start"), form.get("end"))
        if form.get("accepted") is not True:
            raise Problem("Accept the rental agreement to continue.")
        terms = TERMS
    mode = gateway.mode()
    if mode != form.get("mode"):
        raise Problem("Checkout mode has changed. Refresh this page to review the total and mode.", 409)
    if blocked(db, item["id"], start, end):
        raise Problem("This item is already reserved for that selection. Check your activity or choose other dates.", 409)
    ident = "SS-" + secrets.token_hex(6).upper()
    now = int(time.time())
    subtotal = item["price"] * days
    total = subtotal + item["deposit"]
    order, payment, paid = None, None, None
    if mode == "razorpay_test":
        result = gateway.request("orders", {"amount": total, "currency": "INR", "receipt": ident})
        order = result.get("id", "")
        if (not re.fullmatch(r"order_[a-zA-Z0-9]+", order) or result.get("amount") != total
                or result.get("currency") != "INR"):
            raise gateway.GatewayError("Razorpay returned a different order or amount.")
        status = "pending"
    else:
        payment, status, paid = "DEMO-" + secrets.token_hex(6).upper(), "confirmed", now
    db.execute("""INSERT INTO bookings(id,buyer,listing,start,end,days,subtotal,deposit,total,terms,
                  mode,status,created,expires,request_key,gateway_order,payment,paid_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (ident,user_id,item["id"],start,end,days,subtotal,item["deposit"],total,terms,
                mode,status,now,now+900,key,order,payment,paid))
    return booking_dto(booking(db, ident))

def settle(db, user_id, ident, form, reconcile=False):
    row = booking(db, ident)
    if row["buyer"] != user_id:
        raise Problem("This booking belongs to another account.", 403)
    if row["mode"] != "razorpay_test":
        raise Problem("This is a local rehearsal.")
    if row["paid_at"]:
        return booking_dto(row)
    order = row["gateway_order"]
    if reconcile:
        payments = gateway.request("orders/" + order + "/payments").get("items", [])
    else:
        payment = form.get("razorpay_payment_id", "")
        signature = form.get("razorpay_signature", "")
        if (form.get("razorpay_order_id") != order or not isinstance(payment,str)
                or not re.fullmatch(r"pay_[a-zA-Z0-9]+", payment) or not isinstance(signature,str)
                or not re.fullmatch(r"[a-fA-F0-9]{64}", signature)
                or not gateway.signature_matches(order, payment, signature)):
            raise Problem("The Razorpay signature or order did not match.", 400)
        detail = gateway.request("payments/" + payment)
        payments = [detail] if detail.get("id") == payment else []
    match = next((p for p in payments if p.get("order_id") == order and p.get("currency") == "INR"
                  and p.get("status") == "captured" and p.get("amount") == row["total"]
                  and p.get("amount_refunded", 0) == 0 and re.fullmatch(r"pay_[a-zA-Z0-9]+", p.get("id",""))), None)
    if not match:
        raise Problem("No matching captured payment yet. Check payment status again from My activity.", 409)
    db.execute("BEGIN IMMEDIATE")
    row = booking(db, ident)
    if not row["paid_at"]:
        # An expired checkout can finish after someone else has reserved the same item.
        conflict = blocked(db, row["listing"], row["start"], row["end"], skip=ident)
        hidden = db.execute("SELECT hidden FROM listings WHERE id=?", (row["listing"],)).fetchone()[0]
        status = "review" if conflict or hidden else "confirmed"
        db.execute("UPDATE bookings SET status=?, payment=?, paid_at=? WHERE id=?",
                   (status, match["id"], int(time.time()), ident))
    return booking_dto(booking(db, ident))


def update_pickup(db, user, ident, form):
    db.execute("BEGIN IMMEDIATE")
    record = booking(db, ident)
    uid = user["id"]
    demo_reviewer = user["admin"] and record["demo_owner"]
    if uid not in (record["buyer"], record["owner"]) and not demo_reviewer:
        raise Problem("Only booking participants can arrange pickup.", 403)
    participant = record["owner"] if demo_reviewer and uid != record["buyer"] else uid
    if record["status"] != "confirmed" or record["collected"]:
        raise Problem("This booking is closed for pickup changes.", 409)
    if form.get("revision") != record["revision"]:
        raise Problem("Pickup details changed. Refresh My activity.", 409)
    action = form.get("action")
    if action == "propose":
        try:
            slot = datetime.strptime(form.get("slot", ""), "%Y-%m-%dT%H:%M")
        except (ValueError, TypeError):
            raise Problem("Choose a pickup date and time.")
        if slot <= datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None):
            raise Problem("Choose a future time in India.")
        if record["start"] and slot.date().isoformat() != record["start"]:
            raise Problem("Choose a time on the first rental day.")
        db.execute("INSERT OR REPLACE INTO pickup VALUES(?,?,?,0,0,?)",
                   (ident, slot.isoformat(timespec="minutes"), participant, record["revision"]+1))
    elif action == "accept" and record["slot"] and participant != record["proposed_by"] and not record["agreed"]:
        if record["slot"] <= datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%dT%H:%M"):
            raise Problem("Propose a new future pickup time.")
        db.execute("UPDATE pickup SET agreed=1, revision=revision+1 WHERE booking=?", (ident,))
    elif action == "collect" and uid == record["buyer"] and record["agreed"]:
        db.execute("UPDATE pickup SET collected=1, revision=revision+1 WHERE booking=?", (ident,))
    else:
        raise Problem("This pickup action is unavailable.", 409)
    return {"ok": True}
