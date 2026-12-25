"""Exercise the same WSGI endpoints the browser uses, against a temporary database."""
import base64
import hashlib
import hmac
import io
import json
import math
import os
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

from PIL import Image

from sharespace import gateway, market, verification
from sharespace.catalogue import recommend
from sharespace.store import connect, initialize
from sharespace.web import application

class Client:
    def __init__(self):
        self.cookie = ""

    def call(self, path, form=None, code=200):
        env = {}
        setup_testing_defaults(env)
        env["PATH_INFO"], _, env["QUERY_STRING"] = path.partition("?")
        env["HTTP_COOKIE"] = self.cookie
        if form is not None:
            body = json.dumps(form).encode()
            env.update({"REQUEST_METHOD":"POST", "CONTENT_TYPE":"application/json",
                        "CONTENT_LENGTH":str(len(body)), "wsgi.input":io.BytesIO(body), "HTTP_X_SHARESPACE":"1"})
        result = {}
        def start(status, headers):
            result["code"] = int(status.split()[0])
            for name, value in headers:
                if name=="Set-Cookie":
                    self.cookie = value.split(";")[0]
        raw = b"".join(application(env,start))
        assert result["code"] == code, (path,result["code"],raw[:300])
        return json.loads(raw) if path.startswith("/api/") else raw

    def register(self, name):
        return self.call("/api/register", {"name":name, "email":name+"@example.test", "password":"campus-demo-123"})


class RecommendationTest(unittest.TestCase):
    def test_cosine_matches_hand_calculation(self):
        shared = {"category": "Photography", "tags": "travel", "description": "", "available": True}
        camera = {**shared, "id": 1, "title": "Camera", "kind": "rent"}
        tripod = {**shared, "id": 2, "title": "Tripod", "kind": "sale"}
        result, = recommend(camera, [camera, tripod])

        # In the order [photography, travel, camera, tripod], the unnormalised
        # vectors are [1, 2, rare, 0] and [1, 2, 0, rare]. Both tags count twice.
        rare = 1 + math.log(3 / 2)
        dot_product = 1 * 1 + 2 * 2
        squared_length = 1 ** 2 + 2 ** 2 + rare ** 2
        expected_cosine = dot_product / squared_length
        self.assertEqual(result["score"], round(expected_cosine, 4))
        self.assertEqual(result["matched"], ["travel", "photography"])


class MarketplaceTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"SHARESPACE_DATA":directory.name, "RAZORPAY_KEY_ID":"", "RAZORPAY_KEY_SECRET":""})
        env.start()
        self.addCleanup(env.stop)
        initialize()
        self.client = Client()
        self.buyer = self.client.register("Student")
        self.admin = Client()
        reviewer = self.admin.register("Reviewer")
        with closing(connect()) as db, db:
            db.execute("UPDATE users SET admin=1 WHERE id=?", (reviewer["id"],))
        self.day = (market.today()+timedelta(days=1)).isoformat()
        self.end = (market.today()+timedelta(days=2)).isoformat()
        self.form = {"listing":1, "start":self.day, "end":self.end, "accepted":True,
                     "request_key":"test-checkout-0001", "mode":"rehearsal"}

    def test_email_otp(self):
        with patch.dict(os.environ, {"SMTP_HOST":"mail.example.test","SMTP_FROM":"demo@example.test"}), patch.object(verification, "send_code") as send:
            self.client.call("/api/verification", {"action":"send"})
            address, code = send.call_args.args
            self.assertEqual(address, self.buyer["email"])
            self.client.call("/api/verification", {"action":"send"}, 429)
            wrong = "000000" if code != "000000" else "111111"
            for _ in range(5):
                self.client.call("/api/verification", {"action":"confirm","code":wrong}, 400)
            self.client.call("/api/verification", {"action":"confirm","code":code}, 400)
            with closing(connect()) as db, db:
                db.execute("UPDATE email_codes SET sent=0")
            self.client.call("/api/verification", {"action":"send"})
            code = send.call_args.args[1]
            self.client.call("/api/verification", {"action":"confirm","code":code})
            self.assertTrue(self.client.call("/api/session")["user"]["verified"])

    def test_agreed_local_pickup(self):
        row = self.book()
        url = "/api/bookings/"+row["id"]+"/pickup"
        proposal = {"action":"propose","slot":self.day+"T15:00","revision":0}
        self.client.call(url,proposal)
        self.client.call(url,proposal,409)
        accept = {"action":"accept","revision":1}
        self.client.call(url,accept,409)
        outsider = Client()
        outsider.register("Outsider")
        outsider.call(url,accept,403)
        self.admin.call(url,accept)
        self.client.call(url,{"action":"collect","revision":2})
        saved = self.client.call("/api/activity")["orders"][0]
        self.assertEqual((saved["slot"],saved["agreed"],saved["collected"]), (proposal["slot"],1,1))

    def book(self, **kwargs):
        return self.client.call("/api/bookings", {**self.form, **kwargs})

    def test_catalogue_matches(self):
        for selected, accessory in [(1,8),(4,5),(6,7)]:
            data = self.client.call(f"/api/listings/{selected}")
            self.assertEqual(data["related"][0]["id"],accessory)
            self.assertTrue(data["related"][0]["matched"])
            self.assertGreater(data["related"][0]["score"],0)
        self.assertEqual(self.client.call("/api/listings/3")["related"],[])
        self.book(listing=8)
        self.assertEqual(self.client.call("/api/listings/1")["related"],[])

    def test_buy_rent_conflicts_and_idempotency(self):
        row = self.book(total=1)
        self.assertEqual((row["total"],row["days"],row["status"]), (170000,2,"confirmed"))
        self.assertTrue(row["payment"].startswith("DEMO-"))
        self.assertEqual(row["id"],self.book()["id"])
        other = Client()
        other.register("Other")
        other.call("/api/bookings", {**self.form,"start":self.end},409)
        self.assertEqual(other.call("/api/activity")["orders"],[])
        items = other.call(f"/api/listings?start={self.day}&end={self.end}")
        self.assertFalse(next(i for i in items if i["id"]==1)["available"])
        later = (market.today()+timedelta(days=3)).isoformat()
        other.call("/api/bookings",{**self.form,"start":later,"end":later})
        self.book(listing=5,request_key="test-purchase-0001")
        other.call("/api/bookings",{**self.form,"listing":5,"request_key":"test-purchase-0002"},409)
        self.assertEqual(len(self.client.call("/api/activity")["orders"]),2)

    def test_date_and_agreement_validation(self):
        for changes in ({"accepted":False},{"start":"2020-01-01"},{"end":None},{"end":"yesterday"},{"mode":"other"}):
            self.client.call("/api/bookings",{**self.form,**changes},409 if "mode" in changes else 400)
        self.assertFalse(self.client.call("/api/activity")["orders"])
        self.assertEqual(self.book(end=self.day)["days"],1)

    def test_owner_upload_and_admin(self):
        img = io.BytesIO()
        Image.new("RGB",(60,60),"blue").save(img,"JPEG")
        form = {"title":"Travel camera bag","description":"Padded camera bag for travel.","kind":"rent",
                "price":10000,"deposit":20000,"tags":"travel photography","area":"Main Gate","category":"Photography",
                "photo":"data:image/jpeg;base64,"+base64.b64encode(img.getvalue()).decode()}
        item = self.client.call("/api/listings",form)["id"]
        photo = self.client.call(f"/api/listings/{item}")["item"]["photo"]
        self.assertTrue(self.client.call(photo).startswith(b"\xff\xd8"))
        self.client.call("/api/listings",{**form,"photo":"data:image/png;base64,notapicture"},400)
        self.client.call("/api/bookings",{**self.form,"listing":item},400)
        self.client.call("/api/admin",code=403)
        other = Client()
        other.register("Renter")
        row = other.call("/api/bookings",{**self.form,"listing":item})
        other.call(f"/api/bookings/{row['id']}/return",{},403)
        self.client.call(f"/api/bookings/{row['id']}/return",{})
        self.assertEqual(self.client.call("/api/activity")["orders"][0]["status"],"returned")
        with closing(connect()) as db, db:
            db.execute("UPDATE users SET admin=1 WHERE id=?",(self.buyer["id"],))
        self.client.call(f"/api/admin/listings/{item}",{"enabled":True})
        self.client.call(f"/api/listings/{item}",code=404)
        self.client.call(f"/api/admin/users/{self.buyer['id']}",{"enabled":True},404)
        self.assertFalse(self.client.call("/api/session")["user"]["verified"])

    def test_login_logout(self):
        self.client.call("/api/logout",{})
        self.client.call("/api/activity",code=401)
        self.client.call("/api/login",{"email":"Student@example.test","password":"bad"},401)
        self.client.call("/api/login",{"email":"Student@example.test","password":"campus-demo-123"})
        self.assertEqual(self.client.call("/api/session")["user"]["id"],self.buyer["id"])

    def test_test_mode_cannot_fall_back_silently(self):
        with patch.dict(os.environ,{"RAZORPAY_KEY_ID":"rzp_test_sample"}):
            self.client.call("/api/bookings",self.form,503)
        with patch.dict(os.environ,{"RAZORPAY_KEY_ID":"rzp_live_example","RAZORPAY_KEY_SECRET":"sample"}):
            self.client.call("/api/bookings",self.form,503)
        self.assertEqual(self.client.call("/api/activity")["orders"],[])

    def test_gateway_verification_and_retry(self):
        with patch.dict(os.environ,{"RAZORPAY_KEY_ID":"rzp_test_sample","RAZORPAY_KEY_SECRET":"sample"}), patch.object(gateway,"request") as remote:
            remote.return_value={"id":"order_123","amount":170000,"currency":"INR"}
            row=self.book(mode="razorpay_test")
            self.assertEqual(row["id"],self.book(mode="razorpay_test")["id"])
            remote.assert_called_once_with("orders",{"amount":170000,"currency":"INR","receipt":row["id"]})
            self.assertEqual(row["status"],"pending")
            url=f"/api/bookings/{row['id']}/verify"
            response={"razorpay_order_id":"order_123","razorpay_payment_id":"pay_123","razorpay_signature":"0"*64}
            self.client.call(url,response,400)
            response["razorpay_signature"]=hmac.new(b"sample",b"order_123|pay_123",hashlib.sha256).hexdigest()
            captured={"id":"pay_123","order_id":"order_123","status":"captured","currency":"INR","amount":170000}
            for mismatch in ({"amount":1},{"status":"authorized"},{"order_id":"order_999"},{"amount_refunded":170000}):
                remote.return_value={**captured,**mismatch}
                self.client.call(url,response,409)
            remote.return_value=captured
            self.assertEqual(self.client.call(url,response)["status"],"confirmed")
            self.assertEqual(self.client.call(url,response)["payment"],"pay_123")
            self.assertEqual(len(self.client.call("/api/activity")["orders"]),1)

    def test_late_capture_recovery(self):
        with patch.dict(os.environ,{"RAZORPAY_KEY_ID":"rzp_test_sample","RAZORPAY_KEY_SECRET":"sample"}), patch.object(gateway,"request") as remote:
            remote.return_value={"id":"order_first","amount":170000,"currency":"INR"}
            row=self.book(mode="razorpay_test")
            with closing(connect()) as db, db:
                db.execute("UPDATE bookings SET expires=0 WHERE id=?", (row["id"],))
            self.assertEqual(self.client.call("/api/activity")["orders"][0]["status"],"expired")
            remote.return_value={"id":"order_next","amount":170000,"currency":"INR"}
            self.book(mode="razorpay_test",request_key="different-checkout-key")
            remote.return_value={"items":[{"id":"pay_late","order_id":"order_first","currency":"INR","status":"captured","amount":170000}]}
            url=f"/api/bookings/{row['id']}/reconcile"
            result=self.client.call(url,{})
            self.assertEqual((result["payment"],result["status"]),("pay_late","review"))
