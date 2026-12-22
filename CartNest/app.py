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
    from socketserver import ThreadingMixIn
    from wsgiref.simple_server import WSGIServer

    class LocalServer(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    try:
        server = make_server("127.0.0.1", port, app, server_class=LocalServer)
    except OSError:
        server = make_server("127.0.0.1", 0, app, server_class=LocalServer)
    with server:
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()

ROLES = ("customer",)


CATALOG = ['Linen journal', 'Studio tote', 'Brass bookmark', 'Ceramic mug', 'Pocket notebook', 'Canvas shopper', 'Copper marker', 'Tea cup', 'Sketch pad', 'Weekend bag', 'Steel page clip', 'Espresso cup', 'Travel diary', 'City carryall', 'Oak bookmark', 'Coffee tumbler', 'Grid planner', 'Market bag', 'Leaf page clip', 'Stoneware mug', 'Recipe book', 'Cotton tote', 'Brass page clip', 'Clay cup', 'Daily planner', 'Beach tote', 'Silver marker', 'Enamel mug', 'Drawing book', 'Book bag', 'Wooden marker', 'Tall latte mug']

def seed(sql):
    for i, name in enumerate(CATALOG):
        price = [349,549,199,449][i % 4] + (i // 4)*40
        sql("INSERT INTO products(name,price,stock) VALUES(?,?,12) ON CONFLICT(name) DO NOTHING", name, price)


def route(sql, user, method, path, data):
    uid = user["id"]
    admin = user["role"] == "admin"
    if path == "/wishlist":
        if method == "GET":
            return [r["product"] for r in sql("SELECT product FROM favorites WHERE buyer=?",uid)]
        if method in ("PUT","DELETE"):
            pid = number(data,"product")
            if method == "PUT":
                check(sql("SELECT id FROM products WHERE id=? AND active=1",pid).fetchone(),"Unknown product",404)
                sql("INSERT INTO favorites VALUES(?,?) ON CONFLICT DO NOTHING",uid,pid)
            else:
                sql("DELETE FROM favorites WHERE buyer=? AND product=?",uid,pid)
            return {"saved":method=="PUT"}
    advance = re.fullmatch(r"/orders/([0-9]{1,9})/advance",path)
    if advance and method=="POST":
        check(admin,"Admin only",403)
        oid=int(advance[1])
        check(sql("SELECT id FROM orders WHERE id=?",oid).fetchone(),"Unknown order",404)
        step=number(data,"step",1,3)
        if step==1:
            row=sql("INSERT INTO tracking VALUES(?,1) ON CONFLICT DO NOTHING RETURNING step",oid).fetchone()
        else:
            row=sql("UPDATE tracking SET step=? WHERE purchase=? AND step=? RETURNING step",step,oid,step-1).fetchone()
        check(row,"Refresh orders before advancing",409)
        return dict(row)
    if path == "/products" and method == "GET":
        return rows(sql("SELECT * FROM products WHERE active=1 OR ?=1 ORDER BY id", int(admin)))
    if path == "/products" and method == "POST":
        check(admin, "Admin only", 403)
        item = sql("INSERT INTO products(name,price,stock) VALUES(?,?,?) ON CONFLICT(name) DO NOTHING RETURNING *",
                   field(data,"name"), number(data,"price"), number(data,"stock",0)).fetchone()
        check(item, "Product already exists", 409)
        return dict(item)
    match = re.fullmatch(r"/products/([0-9]{1,9})", path)
    if match and method in ("PATCH","DELETE"):
        check(admin, "Admin only", 403)
        pid = int(match[1])
        if method == "DELETE":
            item = sql("UPDATE products SET active=0 WHERE id=? RETURNING *",pid).fetchone()
        else:
            item = sql("UPDATE products SET price=?,stock=?,active=1 WHERE id=? RETURNING *",
                       number(data,"price"),number(data,"stock",0),pid).fetchone()
        check(item, "Unknown product",404)
        return dict(item)
    if path == "/cart" and method == "PUT":
        pid, qty = number(data,"product"), number(data,"qty",0,999)
        if qty:
            check(sql("SELECT id FROM products WHERE id=? AND active=1 AND stock>=?",pid,qty).fetchone(),
                  "Insufficient stock",409)
            sql("""INSERT INTO cart(buyer,product,qty) VALUES(?,?,?)
                   ON CONFLICT(buyer,product) DO UPDATE SET qty=excluded.qty""",uid,pid,qty)
        else:
            sql("DELETE FROM cart WHERE buyer=? AND product=?",uid,pid)
        return {"qty":qty}
    if (path,method) in (("/cart","GET"),("/orders","POST")):
        lock = " FOR UPDATE OF c,p" if DSN and method=="POST" else ""
        items = rows(sql("""SELECT p.*,c.qty FROM cart c JOIN products p ON p.id=c.product
                            WHERE c.buyer=? ORDER BY p.id"""+lock,uid))
        total = sum(i["price"]*i["qty"] for i in items)
        if method=="GET":
            return {"items":items,"total":total}
        check(items, "Empty cart",409)
        check(number(data,"total",1,10**15)==total, "Total changed. Refresh your cart.",409)
        for item in items:
            check(sql("""UPDATE products SET stock=stock-? WHERE id=? AND active=1
                        AND stock>=? RETURNING id""",item["qty"],item["id"],item["qty"]).fetchone(),
                  "Product unavailable. Update cart.",409)
            sql("DELETE FROM cart WHERE buyer=? AND product=?",uid,item["id"])
        return dict(sql("INSERT INTO orders(buyer,total,items,created) VALUES(?,?,?,?) RETURNING id,total",
                        uid,total,json.dumps(items),int(time.time())).fetchone())
    if path=="/orders" and method=="GET":
        result=rows(sql("SELECT o.*, COALESCE(t.step,0) AS step FROM orders o LEFT JOIN tracking t ON t.purchase=o.id WHERE o.buyer=? OR ?=1 ORDER BY o.id DESC",uid,int(admin)))
        for order in result:
            order["items"]=json.loads(order["items"])
        return result
    raise Error("Unknown endpoint",404)


if __name__=="__main__":
    main(18091)
