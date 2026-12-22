import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from contextlib import contextmanager
from pathlib import Path
from wsgiref.simple_server import make_server

ROOT = Path(__file__).resolve().parent
DSN = os.getenv("DATABASE_URL")
SECRET = os.getenv("JWT_SECRET", "").encode() or secrets.token_bytes(48)
if DSN and len(os.getenv("JWT_SECRET", "")) < 32:
    raise RuntimeError("Set JWT_SECRET to at least 32 random characters")


class Error(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)


def check(condition, message, status=400):
    if not condition:
        raise Error(message, status)


@contextmanager
def database():
    if DSN:
        import psycopg
        from psycopg.rows import dict_row
        db = psycopg.connect(DSN, row_factory=dict_row)
    else:
        import sqlite3
        db = sqlite3.connect(os.getenv("LOCAL_DB", ROOT / "local.db"), timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
    try:
        def sql(statement, *args):
            if DSN:
                statement = statement.replace("?", "%s").replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
            return db.execute(statement, args)
        yield sql
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def rows(cursor):
    return [dict(row) for row in cursor.fetchall()]


def init():
    with database() as sql:
        sql("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL, role TEXT NOT NULL)""")
        for statement in (ROOT / "schema.sql").read_text().split(";"):
            if statement.strip():
                sql(statement)
        seed(sql)


def encode(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


HEADER = encode(b'{"alg":"HS256","typ":"JWT"}')


def sign(data):
    return encode(hmac.digest(SECRET, data.encode(), "sha256"))


def token(uid):
    payload = encode(json.dumps({"sub": str(uid), "exp": int(time.time()) + 3600}).encode())
    data = HEADER + "." + payload
    return data + "." + sign(data)


def identify(sql, authorization):
    try:
        scheme, value = authorization.split()
        head, payload, sig = value.split(".")
        if scheme != "Bearer" or head != HEADER or not hmac.compare_digest(sign(head+"."+payload), sig):
            raise ValueError()
        claims = json.loads(base64.urlsafe_b64decode(payload+"==="))
        if claims["exp"] > time.time():
            user = sql("SELECT id,name,role FROM users WHERE id=?", int(claims["sub"])).fetchone()
            if user:
                return dict(user)
    except (ValueError, KeyError, TypeError):
        pass
    raise Error("Please sign in again", 401)


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600000).hex()


def field(data, key, limit=100):
    value = data.get(key)
    check(isinstance(value, str) and 0 < len(value.strip()) <= limit, "Invalid " + key)
    return value.strip()


def number(data, key, minimum=1, maximum=1000000):
    value = data.get(key)
    check(type(value) is int and minimum <= value <= maximum, "Invalid " + key)
    return value


def dispatch(method, path, data, authorization):
    with database() as sql:
        if method == "POST" and path in ("/register", "/login"):
            name = field(data, "name", 32).lower()
            check(re.fullmatch("[a-z0-9_.-]{3,32}", name), "Use 3-32 letters, digits, dots, underscores or hyphens")
            password = field(data, "password", 128)
            if path == "/register":
                check(len(password) >= 10, "Use 10 or more password characters")
                role = data.get("role", ROLES[0])
                check(role in ROLES, "Invalid role")
                saved = sql("INSERT INTO users(name,password,role) VALUES(?,?,?) ON CONFLICT(name) DO NOTHING RETURNING id",
                            name, hash_password(password), role).fetchone()
                check(saved, "Username taken", 409)
            user = sql("SELECT * FROM users WHERE name=?", name).fetchone()
            check(user and hmac.compare_digest(user["password"], hash_password(password, user["password"].split(":")[0])),
                  "Invalid credentials", 401)
            return {"token": token(user["id"]), "name": name, "role": user["role"]}
        user = identify(sql, authorization)
        return route(sql, user, method, path, data)


def app(env, start):
    from urllib.parse import parse_qsl
    path = env["PATH_INFO"]
    status, mime = 200, "application/json"
    try:
        if path in ("/", "/ui.js", "/style.css"):
            file = {"/":"index.html", "/ui.js":"ui.js", "/style.css":"style.css"}[path]
            mime = {"html":"text/html", "css":"text/css", "js":"text/javascript"}[file.split(".")[-1]]
            body = (ROOT / "frontend" / file).read_bytes()
        else:
            check(path.startswith("/api/"), "Unknown route", 404)
            size = int(env.get("CONTENT_LENGTH") or 0)
            check(0 <= size <= 16384, "Request too large", 413)
            data = json.loads(env["wsgi.input"].read(size)) if size else dict(parse_qsl(env["QUERY_STRING"]))
            check(isinstance(data, dict), "Expected JSON object")
            result = dispatch(env["REQUEST_METHOD"], path[4:], data, env.get("HTTP_AUTHORIZATION", ""))
            body = json.dumps(result).encode()
    except Error as exc:
        status, body = exc.status, json.dumps({"error": str(exc)}).encode()
    except (ValueError, UnicodeError):
        status, body = 400, b'{"error":"Invalid input"}'
    except Exception:
        import traceback
        traceback.print_exc()
        status, body = 500, b'{"error":"Server error"}'
    from http import HTTPStatus
    start(f"{status} {HTTPStatus(status).phrase}", [("Content-Type", mime+"; charset=utf-8"),
          ("Cache-Control", "no-store"), ("X-Content-Type-Options","nosniff"),
          ("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'")])
    return [body]


def main(port):
    import sys
    init()
    if len(sys.argv) == 3 and sys.argv[1] == "promote":
        with database() as sql:
            if not sql("UPDATE users SET role='admin' WHERE name=? RETURNING id", sys.argv[2].lower()).fetchone():
                sys.exit("Register that username first")
        return
    print("Open http://127.0.0.1:" + str(port), flush=True)
    make_server("127.0.0.1", port, app).serve_forever()

ROLES = ("donor","ngo")


def seed(sql):
    # All listings must belong to registered donors.
    pass


def route(sql,user,method,path,data):
    uid, role = user["id"],user["role"]
    now = int(time.time())
    sql("UPDATE donations SET state='Expired' WHERE deadline<=? AND state IN ('Open','Requested','Approved')",now)
    if path=="/dashboard" and method=="GET":
        check(role=="admin","Admin only",403)
        return {"counts":rows(sql("""SELECT state,COUNT(*) AS listings,SUM(portions) AS portions
                                     FROM donations GROUP BY state ORDER BY state""")),
                "users":rows(sql("SELECT role,COUNT(*) AS total FROM users GROUP BY role"))}
    if path=="/donations" and method=="GET":
        area = data.get("area","")
        check(isinstance(area,str),"Invalid area")
        query = """SELECT d.*,u.name AS donor_name,n.name AS ngo_name FROM donations d
                   JOIN users u ON d.donor=u.id LEFT JOIN users n ON d.ngo=n.id
                   WHERE (?='admin' OR d.donor=? OR (?='ngo' AND (d.state='Open' OR d.ngo=?)))
                   ORDER BY d.deadline"""
        return [d for d in rows(sql(query,role,uid,role,uid)) if area.strip().casefold() in d["area"].casefold()]
    if path=="/donations" and method=="POST":
        check(role=="donor","Donors only",403)
        deadline = number(data,"deadline",now+1,now+604800)
        return dict(sql("""INSERT INTO donations(donor,food,area,portions,deadline)
                        VALUES(?,?,?,?,?) RETURNING *""",uid,field(data,"food"),field(data,"area"),
                        number(data,"portions",1,10000),deadline).fetchone())
    match = re.fullmatch(r"/donations/([0-9]{1,9})/(request|approve|reject|collect|cancel|release)",path)
    if match and method=="POST":
        did, action = int(match[1]),match[2]
        # Each transition checks state and ownership in a single atomic update.
        rules = {
            "request":("ngo","Open","Requested","ngo IS NULL"),
            "release":("ngo","Requested","Open","ngo=?"),
            "approve":("donor","Requested","Approved","donor=?"),
            "reject":("donor","Requested","Open","donor=?"),
            "collect":("ngo","Approved","Collected","ngo=?")
        }
        if action=="cancel":
            check(role in ("admin","donor"),"Donors or admin only",403)
            row=sql("""UPDATE donations SET state='Cancelled' WHERE id=? AND (donor=? OR ?='admin')
                     AND state IN ('Open','Requested','Approved') RETURNING *""",did,uid,role).fetchone()
        else:
            required,old,new,owner=rules[action]
            check(role==required,"Wrong role",403)
            assignment = "ngo=?" if action=="request" else ("ngo=NULL" if new=="Open" else "ngo=ngo")
            args = [uid,new,did,old,now] if action=="request" else [new,did,old,now,uid]
            row=sql(f"""UPDATE donations SET {assignment},state=? WHERE id=? AND state=?
                         AND deadline>? AND {owner} RETURNING *""",*args).fetchone()
        check(row,"Unavailable, expired or not yours",409)
        return dict(row)
    raise Error("Unknown endpoint",404)


if __name__=="__main__":
    main(18092)
