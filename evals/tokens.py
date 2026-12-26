"""Access tokens for the MCP server: each has a name, its own scopes and, if wanted, an end date.

    python3 tokens.py create NAME --scope summary:read [--scope ratings:read] [--scope examples:read] [--days 90]
    python3 tokens.py list
    python3 tokens.py revoke NAME

A token is shown once, when it's made. Only its hash is stored.
"""
import argparse
import hashlib
import os
import secrets
import sys
import time

import store

SCOPES = {
    "summary:read": "the scorecard: totals and percentages",
    "ratings:read": "each rated conversation's time, rating, reasons and counts, without words",
    "examples:read": "the words of conversations the user chose to share",
}


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _table(db):
    db.execute(
        "create table if not exists tokens (name text primary key, hash text unique, scopes text, created real, expires real, used real)"
    )


def create(db, name, scopes, days=None):
    _table(db)
    unknown = set(scopes) - set(SCOPES)
    if unknown or not scopes:
        raise store.Bad(f"Choose from these scopes: {', '.join(SCOPES)}")
    if not name or len(name) > 60:
        raise store.Bad("Give the token a short name.")
    if days is not None and days <= 0:
        raise store.Bad("Days must be more than 0.")
    if db.execute("select 1 from tokens where name=?", (name,)).fetchone():
        raise store.Bad(f"There's already a token named {name}. Revoke it first.")
    token = "fbe_" + secrets.token_urlsafe(32)
    now = time.time()
    with db:
        db.execute(
            "insert into tokens values (?,?,?,?,?,null)",
            (name, _digest(token), " ".join(s for s in SCOPES if s in scopes), now, now + days * 86400 if days else None),
        )
    return token


def scopes_for(db, token):
    """The token's scopes, or None if it's unknown, revoked or expired."""
    _table(db)
    row = db.execute("select name, scopes, expires, used from tokens where hash=?", (_digest(token),)).fetchone()
    now = time.time()
    if row is None or (row["expires"] is not None and row["expires"] <= now):
        return None
    if now - (row["used"] or 0) > 60:
        with db:
            db.execute("update tokens set used=? where name=?", (now, row["name"]))
    return set(row["scopes"].split())


def revoke(db, name):
    _table(db)
    with db:
        return db.execute("delete from tokens where name=?", (name,)).rowcount > 0


def main():
    parser = argparse.ArgumentParser(description="Access tokens for the FreeBee ratings MCP server.")
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("create", help="make a token and show it once")
    make.add_argument("name")
    make.add_argument("--scope", action="append", choices=list(SCOPES), required=True)
    make.add_argument("--days", type=int, help="stop working after this many days")
    make.add_argument("--env-file", help="save it as FREEBEE_EVALS_TOKEN in this file instead of showing it")
    commands.add_parser("list", help="names, scopes and dates; never the tokens")
    commands.add_parser("revoke", help="stop a token working right away").add_argument("name")
    args = parser.parse_args()
    db = store.connect()
    day = lambda t: time.strftime("%Y-%m-%d", time.localtime(t)) if t else None
    if args.command == "create":
        token = create(db, args.name, args.scope, args.days)
        if args.env_file:
            save_env(args.env_file, token)
            print(f"Saved the token for {args.name} in {args.env_file}")
        else:
            print(token)
    elif args.command == "revoke":
        print("Revoked." if revoke(db, args.name) else "No token has that name.")
    else:
        _table(db)
        for t in db.execute("select * from tokens order by created"):
            print(f"{t['name']}: {t['scopes']} | made {day(t['created'])} | expires {day(t['expires']) or 'never'} | last used {day(t['used']) or 'never'}")


def save_env(path, token):
    path = os.path.expanduser(path)
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    lines = [l for l in lines if not l.startswith("FREEBEE_EVALS_TOKEN=")] + [f"FREEBEE_EVALS_TOKEN={token}"]
    part = path + ".freebee-new"
    with os.fdopen(os.open(part, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(part, path)


if __name__ == "__main__":
    try:
        main()
    except store.Bad as error:
        sys.exit(str(error))
