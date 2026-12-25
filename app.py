import argparse
import os
from contextlib import closing
from wsgiref.simple_server import make_server

from sharespace.store import ROOT, connect, initialize
from sharespace.web import application

def load_settings():
    settings = ROOT / ".env"
    if settings.is_file():
        for line in settings.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in {"RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "SMTP_HOST", "SMTP_PORT", "SMTP_FROM", "SMTP_USER", "SMTP_PASSWORD"}:
                os.environ.setdefault(key.strip(), value.strip())


def main():
    parser = argparse.ArgumentParser(description="Run the local ShareSpace college demo")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--make-admin", metavar="EMAIL", help="promote an existing local account, then exit")
    args = parser.parse_args()
    load_settings()
    initialize()
    if args.make_admin:
        with closing(connect()) as db, db:
            if not db.execute("UPDATE users SET admin=1 WHERE email=?", (args.make_admin.strip(),)).rowcount:
                parser.exit(1, "Register this account in ShareSpace first.\n")
        print("Administrator access enabled. Refresh the browser.")
        return
    with make_server("127.0.0.1", args.port, application) as server:
        print(f"ShareSpace is running at http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()

if __name__ == "__main__":
    main()
