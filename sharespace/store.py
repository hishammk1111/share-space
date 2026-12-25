import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from .catalogue import ADDITIONAL_SAMPLES, SAMPLES

ROOT = Path(__file__).resolve().parent.parent

def data_dir():
    return Path(os.environ.get("SHARESPACE_DATA", ROOT / "data"))

def connect():
    db = sqlite3.connect(data_dir() / "market.sqlite3", timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64*1024*1024)
    return salt + "." + digest.hex()

def password_matches(password, stored):
    return bool(stored) and hmac.compare_digest(stored, hash_password(password, stored.split(".")[0]))

def initialize():
    data_dir().mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE COLLATE NOCASE,
            password TEXT, verified INTEGER DEFAULT 0, admin INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS email_codes(user_id INTEGER PRIMARY KEY REFERENCES users, digest BLOB NOT NULL,
            sent INTEGER NOT NULL, attempts INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pickup(booking TEXT PRIMARY KEY REFERENCES bookings, slot TEXT NOT NULL,
            proposed_by INTEGER NOT NULL REFERENCES users, agreed INTEGER DEFAULT 0, collected INTEGER DEFAULT 0,
            revision INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS migrations(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS review_key(id INTEGER PRIMARY KEY CHECK(id=1), secret BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS photos(id TEXT PRIMARY KEY, content BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS listings(
            id INTEGER PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users, title TEXT NOT NULL,
            category TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('rent','sale')),
            price INTEGER NOT NULL CHECK(price>0), deposit INTEGER NOT NULL CHECK(deposit>=0),
            area TEXT NOT NULL, tags TEXT NOT NULL, description TEXT NOT NULL,
            photo TEXT NOT NULL, hidden INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS bookings(
            id TEXT PRIMARY KEY, buyer INTEGER NOT NULL REFERENCES users, listing INTEGER NOT NULL REFERENCES listings,
            start TEXT, end TEXT, days INTEGER NOT NULL, subtotal INTEGER NOT NULL, deposit INTEGER NOT NULL,
            total INTEGER NOT NULL, terms TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
            created INTEGER NOT NULL, expires INTEGER NOT NULL, request_key TEXT NOT NULL,
            gateway_order TEXT UNIQUE, payment TEXT UNIQUE, paid_at INTEGER,
            UNIQUE(buyer,request_key));
        CREATE INDEX IF NOT EXISTS booking_inventory ON bookings(listing,status,start,end);
        """)
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO review_key VALUES(1,randomblob(32))")
        if db.execute("INSERT OR IGNORE INTO migrations VALUES('local-email-v1')").rowcount:
            # A past campus review does not establish mailbox ownership.
            db.execute("UPDATE users SET verified=0")
            for sample in SAMPLES:
                db.execute("UPDATE listings SET area=? WHERE title=? AND owner IN (SELECT id FROM users WHERE email IS NULL) AND id NOT IN (SELECT listing FROM bookings)",
                           (sample[5],sample[0]))
        if not db.execute("INSERT OR IGNORE INTO migrations VALUES('catalogue-14-v1')").rowcount:
            return
        sellers = ["Meera S.", "Kabir M.", "Riya P."]
        samples = ADDITIONAL_SAMPLES if db.execute("SELECT 1 FROM users LIMIT 1").fetchone() else SAMPLES + ADDITIONAL_SAMPLES
        owners = []
        for name in sellers:
            seller = db.execute("SELECT id FROM users WHERE name=? AND email IS NULL ORDER BY id LIMIT 1", (name,)).fetchone()
            owners.append(seller["id"] if seller else db.execute("INSERT INTO users(name) VALUES(?)", (name,)).lastrowid)
        for index, (title, cat, kind, price, deposit, area, tags, desc, photo) in enumerate(samples):
            db.execute("""INSERT INTO listings(owner,title,category,kind,price,deposit,area,tags,description,photo)
                          VALUES(?,?,?,?,?,?,?,?,?,?)""",
                       (owners[index % len(owners)], title, cat, kind, price*100, deposit*100, area, tags, desc, f"/images/{photo}.webp"))
