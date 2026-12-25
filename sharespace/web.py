import base64
import binascii
import hashlib
import io
import json
import mimetypes
import re
import secrets
import sqlite3
import time
from contextlib import closing
from http.cookies import SimpleCookie
from http import HTTPStatus
from urllib.parse import parse_qs

from PIL import Image, ImageOps, UnidentifiedImageError

from . import gateway, market, verification
from .catalogue import CATEGORIES, recommend
from .market import Problem
from .store import ROOT, connect, hash_password, password_matches

STATIC = ROOT / "static"
SESSION_AGE = 7 * 86400
BODY_LIMIT = 6_000_000

def field(data, name, limit=120, minimum=1, strip=True):
    value = data.get(name, "")
    if not isinstance(value, str):
        raise Problem(f"Enter a valid {name}.")
    value = value.strip() if strip else value
    if not minimum <= len(value) <= limit:
        raise Problem(f"Enter {minimum} to {limit} characters for {name}.")
    return value

def session_token(env):
    cookies = SimpleCookie()
    cookies.load(env.get("HTTP_COOKIE", ""))
    token = cookies["ss_session"].value if "ss_session" in cookies else ""
    return hashlib.sha256(token.encode()).hexdigest()

def public_user(row):
    return {k: row[k] for k in ("id","name","email","verified","admin")} if row else None

def login(db, user_id, headers, env):
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=? OR token=?", (int(time.time()), session_token(env)))
    db.execute("INSERT INTO sessions VALUES(?,?,?)",
               (hashlib.sha256(token.encode()).hexdigest(), user_id, int(time.time()) + SESSION_AGE))
    headers.append(("Set-Cookie", f"ss_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_AGE}"))
    return public_user(db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())

def create_listing(db, user, form):
    title, desc = field(form,"title",80,3), field(form,"description",1200,10)
    area, tags = field(form,"area",60,2), field(form,"tags",240,2)
    kind, category = field(form,"kind"), field(form,"category")
    if kind not in ("rent","sale") or category not in CATEGORIES:
        raise Problem("Choose a listed category and offer type.")
    price, deposit = form.get("price"), form.get("deposit",0)
    if type(price) is not int or type(deposit) is not int or not 100 <= price <= 100_000_000 or not 0 <= deposit <= 100_000_000:
        raise Problem("Enter a price from ₹1 to ₹10,00,000 and a valid deposit.")
    photo = form.get("photo", "")
    if not isinstance(photo,str) or "," not in photo:
        raise Problem("Add a JPEG, PNG or WebP photo.")
    try:
        raw = base64.b64decode(photo.split(",",1)[1],validate=True)
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height > 20_000_000:
                raise Problem("Use a JPEG, PNG or WebP image under 20 megapixels.")
            im.thumbnail((1000,1000))
            photo_bytes = io.BytesIO()
            ImageOps.exif_transpose(im).convert("RGB").save(photo_bytes, "JPEG", quality=86)
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError, binascii.Error):
        raise Problem("The photo could not be read. Choose a smaller JPEG, PNG or WebP.")
    photo_id = secrets.token_hex(12)
    db.execute("INSERT INTO photos(id,content) VALUES(?,?)", (photo_id,photo_bytes.getvalue()))
    cur = db.execute("""INSERT INTO listings(owner,title,category,kind,price,deposit,area,tags,description,photo)
                        VALUES(?,?,?,?,?,?,?,?,?,?)""",
                     (user["id"],title,category,kind,price,deposit if kind=="rent" else 0,area,tags,desc,"/uploads/"+photo_id))
    return {"id": cur.lastrowid}

def api(db, method, path, query, data, env, headers):
    user = db.execute("""SELECT u.* FROM sessions s JOIN users u ON s.user_id=u.id
                         WHERE s.token=? AND s.expires>?""", (session_token(env), int(time.time()))).fetchone()
    if method == "GET" and path == "/api/session":
        try:
            mode = gateway.mode()
        except gateway.GatewayError:
            mode = "unconfigured"
        return {"email_delivery":verification.configured(), "user":public_user(user), "mode":mode, "today":market.today().isoformat(), "categories":CATEGORIES, "terms":market.TERMS}
    if method == "GET" and path == "/api/listings":
        return market.catalogue(db,query.get("start"),query.get("end"))
    if method == "GET" and (match := re.fullmatch(r"/api/listings/(\d+)",path)):
        catalogue = market.catalogue(db)
        item = next((i for i in catalogue if i["id"] == int(match[1])), None)
        if not item:
            raise Problem("This listing is unavailable.",404)
        periods = db.execute(f"""SELECT b.start,b.end FROM bookings b WHERE b.listing=? AND {market.ACTIVE}
                                 AND b.end>=? ORDER BY b.start""",(item["id"],int(time.time()),market.today().isoformat()))
        return {"item":item,"related":recommend(item,catalogue),"reserved":[dict(row) for row in periods]}
    if method == "POST" and path in ("/api/register","/api/login"):
        email = field(data,"email",254).casefold()
        password = field(data,"password",128,8 if path.endswith("register") else 1,strip=False)
        if path.endswith("register"):
            name = field(data,"name",70,2)
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
                raise Problem("Enter a valid email address.")
            try:
                uid = db.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",
                                 (name,email,hash_password(password))).lastrowid
            except sqlite3.IntegrityError:
                raise Problem("An account with that email already exists.",409)
        else:
            row = db.execute("SELECT id,password FROM users WHERE email=?", (email,)).fetchone()
            if not row or not password_matches(password,row["password"]):
                raise Problem("The email or password did not match.",401)
            uid = row["id"]
        return login(db,uid,headers,env)
    if not user:
        raise Problem("Sign in to continue.",401)
    uid = user["id"]
    if method == "POST" and path == "/api/logout":
        db.execute("DELETE FROM sessions WHERE token=?", (session_token(env),))
        headers.append(("Set-Cookie","ss_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"))
        return {"ok":True}
    if method == "POST" and path == "/api/verification":
        return verification.verify_email(db,user,data)
    if method == "POST" and path == "/api/listings":
        return create_listing(db,user,data)
    if method == "POST" and path == "/api/bookings":
        return market.reserve(db,uid,data)
    if method == "GET" and path == "/api/activity":
        orders = db.execute(market.BOOKINGS + " WHERE b.buyer=? OR l.owner=? ORDER BY b.created DESC, b.rowid DESC",(uid,uid))
        return {"orders":[market.booking_dto(r) for r in orders],
                "listings":[dict(r) for r in db.execute(market.LISTINGS+" WHERE l.owner=? ORDER BY l.id DESC",(uid,))]}
    if method == "POST" and (match := re.fullmatch(r"/api/bookings/(SS-[A-F0-9]{12})/(verify|reconcile|return|pickup)",path)):
        ident, action = match.groups()
        if action == "pickup":
            return market.update_pickup(db,user,ident,data)
        if action in ("verify","reconcile"):
            return market.settle(db,uid,ident,data,action=="reconcile")
        db.execute("BEGIN IMMEDIATE")
        record = market.booking(db,ident)
        if uid != record["owner"] and not user["admin"]:
            raise Problem("The owner or administrator confirms the return.",403)
        if record["kind"] != "rent" or record["status"] not in ("confirmed","returned"):
            raise Problem("Only a confirmed rental can be marked returned.")
        db.execute("UPDATE bookings SET status='returned' WHERE id=?", (ident,))
        return {"ok":True}
    if path.startswith("/api/admin"):
        if not user["admin"]:
            raise Problem("Administrator access is required.",403)
        if method=="GET" and path=="/api/admin":
            return {"users":[public_user(r) for r in db.execute("SELECT * FROM users WHERE email IS NOT NULL ORDER BY id DESC")],
                    "listings":[dict(r) for r in db.execute(market.LISTINGS+" ORDER BY l.id DESC")],
                    "orders":[market.booking_dto(r) for r in db.execute(market.BOOKINGS+" ORDER BY b.created DESC")]}
        if method=="POST" and (match:=re.fullmatch(r"/api/admin/(listings)/(\d+)",path)):
            kind, ident = match.groups()
            value = data.get("enabled")
            if type(value) is not bool:
                raise Problem("Select a valid state.")
            stmt = "UPDATE listings SET hidden=? WHERE id=?"
            if not db.execute(stmt,(value,ident)).rowcount:
                raise Problem("Record could not be found.",404)
            return {"ok":True}
    raise Problem("Page could not be found.",404)

def application(env, start_response):
    method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
    headers = [("X-Content-Type-Options","nosniff"),("Referrer-Policy","same-origin"),("Cache-Control","no-store")]
    code, mime = 200, "application/json; charset=utf-8"
    try:
        if method not in ("GET","POST"):
            raise Problem("Method unavailable.",405)
        if path.startswith("/api/"):
            data = {}
            if method=="POST":
                if env.get("CONTENT_TYPE","").split(";")[0] != "application/json" or env.get("HTTP_X_SHARESPACE") != "1":
                    raise Problem("Use the ShareSpace form to submit this request.",403)
                length = int(env.get("CONTENT_LENGTH") or 0)
                if not 0 < length <= BODY_LIMIT:
                    raise Problem("This submission is empty or too large. Use a photo smaller than 4 MB.",413)
                try:
                    data = json.loads(env["wsgi.input"].read(length))
                except (ValueError,UnicodeDecodeError):
                    raise Problem("Could not read the submitted form.")
                if not isinstance(data,dict):
                    raise Problem("The submitted form is invalid.")
            query = {k:v[0] for k,v in parse_qs(env.get("QUERY_STRING","")).items()}
            with closing(connect()) as db, db:
                result = api(db,method,path,query,data,env,headers)
            body = json.dumps(result).encode()
        elif method=="GET" and (m:=re.fullmatch(r"/uploads/([a-f0-9]{24})",path)):
            with closing(connect()) as db:
                row = db.execute("SELECT content FROM photos WHERE id=?", (m[1],)).fetchone()
            if not row:
                raise Problem("Photo could not be found.",404)
            mime, body = "image/jpeg", row[0]
        elif method=="GET" and (path in ("/","/app.js","/style.css","/styles.css") or re.fullmatch(r"/(?:images|photos)/[a-z]+\.webp",path)):
            # Existing listings can still reference the original /photos/ URLs.
            filename = {"/": "index.html", "/style.css": "styles.css"}.get(path, path[1:])
            if filename.startswith("photos/"):
                filename = "images/" + filename[len("photos/"):]
            asset = STATIC / filename
            if not asset.is_file():
                raise Problem("File could not be found.",404)
            mime, body = mimetypes.guess_type(asset)[0] or "application/octet-stream", asset.read_bytes()
        else:
            raise Problem("Page could not be found.",404)
    except (Problem,gateway.GatewayError) as exc:
        code = exc.status if isinstance(exc,Problem) else 503
        body = json.dumps({"error":str(exc)}).encode()
    headers += [("Content-Type",mime),("Content-Length",str(len(body)))]
    start_response(f"{code} {HTTPStatus(code).phrase}",headers)
    return [body]
