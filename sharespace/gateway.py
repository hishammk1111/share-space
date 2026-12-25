"""Razorpay Test Mode. Credentials are read only by this server."""
import base64
import hashlib
import hmac
import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

class GatewayError(Exception):
    pass

def mode():
    key = os.environ.get("RAZORPAY_KEY_ID", "")
    secret = os.environ.get("RAZORPAY_KEY_SECRET", "")
    if not key and not secret:
        return "rehearsal"
    if not key.startswith("rzp_test_") or not secret:
        raise GatewayError("Set a matching Razorpay Test Mode key ID and secret, then restart.")
    return "razorpay_test"

def request(path, payload=None):
    if mode() != "razorpay_test":
        raise GatewayError("This order needs its Razorpay Test Mode keys.")
    credentials = os.environ["RAZORPAY_KEY_ID"] + ":" + os.environ["RAZORPAY_KEY_SECRET"]
    auth = base64.b64encode(credentials.encode()).decode()
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request("https://api.razorpay.com/v1/" + path, data=body, headers={
        "Authorization": "Basic " + auth, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=8) as response:
            return json.load(response)
    except (URLError, TimeoutError, ValueError) as exc:
        raise GatewayError("Razorpay could not complete this request. Check your connection, test keys and activity before retrying.") from exc

def signature_matches(order, payment, signature):
    if mode() != "razorpay_test":
        raise GatewayError("Restore the Razorpay test keys to verify this payment.")
    expected = hmac.new(os.environ["RAZORPAY_KEY_SECRET"].encode(),
                        (order + "|" + payment).encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
