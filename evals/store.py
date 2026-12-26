"""FreeBee ratings on the Mac: a small store, and the rules for what may be read back out of it."""
import json
import os
import re
import sqlite3
import time

HOME = os.path.expanduser(os.environ.get("FREEBEE_EVALS_HOME", "~/.freebee-evals"))
UUID = re.compile(r"^[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}$")
RATINGS = ("right", "wrong", "unsure")
REASONS = ("media", "speaker", "words", "summary", "todo")
NUMBERS = ("speechSeconds", "lines", "speakers", "mediaVoices", "todos")


class Bad(ValueError):
    pass


def connect():
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    path = os.path.join(HOME, "evals.db")
    if not os.path.exists(path):
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    # Words deleted here are overwritten, not left in free pages.
    db.execute("pragma secure_delete=on")
    db.execute(
        "create table if not exists evals (id text primary key, start text, build text, engine text, rating text, reasons text,"
        " guessed_media integer, is_media integer, demo integer, numbers text, example text, updated real)"
    )
    return db


def text(value, limit):
    if value is None:
        return None
    if not isinstance(value, str):
        raise Bad("expected text")
    return value[:limit]


def clean(report):
    """Keeps only known fields, so nothing unexpected (such as words outside `example`) is ever stored."""
    if not isinstance(report, dict) or report.get("rating") not in RATINGS:
        raise Bad("not a rating")
    start = report.get("start")
    if not isinstance(start, str) or not re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", start):
        raise Bad("bad start")
    numbers = {}
    for key in NUMBERS:
        value = report.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise Bad("bad number")
        numbers[key] = value
    example = report.get("example")
    if example is not None:
        if not isinstance(example, dict):
            raise Bad("bad example")
        example = {
            "title": text(example.get("title"), 500),
            "summary": text(example.get("summary"), 5000),
            "todos": [text(t, 1000) for t in example.get("todos") or []],
            "lines": [
                {"speaker": text(l.get("speaker"), 100), "text": text(l.get("text"), 10000), "media": l.get("media") is True}
                for l in example.get("lines") or []
            ],
        }
    flag = lambda v: None if v is None else int(v is True)
    engine = report.get("engine")
    return {
        "start": start,
        "build": re.sub(r"[^\w.-]", "", str(report.get("build", "?")))[:20],
        "engine": re.sub(r"[^\w .()-]", "", engine)[:40] if isinstance(engine, str) else None,
        "rating": report["rating"],
        "reasons": [r for r in REASONS if r in (report.get("reasons") or [])],
        "guessed_media": flag(report.get("guessedMedia")),
        "is_media": flag(report.get("isMedia")) or 0,
        "demo": flag(report.get("demo")) or 0,
        "numbers": numbers,
        "example": example,
    }


def save(db, id, report):
    r = clean(report)
    with db:
        db.execute(
            "insert or replace into evals values (?,?,?,?,?,?,?,?,?,?,?,?)",
            (id.upper(), r["start"], r["build"], r["engine"], r["rating"], json.dumps(r["reasons"]), r["guessed_media"], r["is_media"],
             r["demo"], json.dumps(r["numbers"]), json.dumps(r["example"]) if r["example"] else None, time.time()),
        )


def delete(db, id):
    with db:
        db.execute("delete from evals where id=?", (id.upper(),))


def _rows(db, days, demo):
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days * 86400))
    return db.execute("select * from evals where start>=? and demo=? order by start desc", (since, int(demo))).fetchall()


def _score(rows):
    count = {r: sum(x["rating"] == r for x in rows) for r in RATINGS}
    judged = count["right"] + count["wrong"]
    reasons = {r: sum(r in json.loads(x["reasons"]) for x in rows) for r in REASONS}
    # Media detection, where the first guess is known and the user has said something about the conversation.
    known = [x for x in rows if x["guessed_media"] is not None and x["rating"] != "unsure"]
    wrong = [x for x in known if "media" in json.loads(x["reasons"])]
    return {
        "rated": len(rows), **count,
        "percent_right": round(100 * count["right"] / judged) if judged else None,
        "problems": {k: v for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]) if v},
        "tv_or_media": {
            "judged": len(known),
            "missed": sum(not x["guessed_media"] for x in wrong),
            "called_media_by_mistake": sum(bool(x["guessed_media"]) for x in wrong),
        },
        "shared_examples": sum(x["example"] is not None for x in rows),
    }


def summary(db, days=30, demo=False):
    rows = _rows(db, days, demo)
    builds = sorted({x["build"] for x in rows}, key=lambda b: [int(p) if p.isdigit() else 0 for p in b.split(".")])
    return {
        "days": days, **_score(rows),
        "by_build": {b: _score([x for x in rows if x["build"] == b]) for b in builds},
        "note": "Only conversations the user rated, so not a fair sample of everything recorded.",
    }


def listing(db, days=30, rating=None, reason=None, limit=50, demo=False):
    out = []
    for x in _rows(db, days, demo):
        reasons = json.loads(x["reasons"])
        if (rating and x["rating"] != rating) or (reason and reason not in reasons):
            continue
        out.append({
            "id": x["id"], "start": x["start"], "build": x["build"], "engine": x["engine"], "rating": x["rating"], "reasons": reasons,
            "guessed_media": None if x["guessed_media"] is None else bool(x["guessed_media"]), "is_media": bool(x["is_media"]),
            **json.loads(x["numbers"]), "shared": x["example"] is not None,
        })
    return {"total": len(out), "ratings": out[:limit]}


def example(db, id):
    row = db.execute("select example from evals where id=?", (str(id).upper(),)).fetchone()
    if row is None or row["example"] is None:
        raise Bad("That conversation isn't shared. Only the user can share one, in FreeBee.")
    return json.loads(row["example"])
