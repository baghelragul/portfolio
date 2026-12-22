"""Run once before local startup to create fictional demo accounts."""
import os
import secrets
import time

if os.getenv("DATABASE_URL"):
    raise SystemExit("Demo is for local SQLite only")
import app
app.init()
with app.database() as sql:
    suffix=secrets.token_hex(3)
    for role in ("donor","ngo","admin"):
        name=role+"_"+suffix
        password=secrets.token_hex(8)
        uid=sql("INSERT INTO users(name,password,role) VALUES(?,?,?) RETURNING id", name,app.hash_password(password),role).fetchone()["id"]
        print(role,name,password)
        if role=="donor":
            for food,area,qty in [("Vegetable pulao","Paldi, Ahmedabad",12),("Roti and dal","Navrangpura, Ahmedabad",20)]:
                sql("INSERT INTO donations(donor,food,area,portions,deadline) VALUES(?,?,?,?,?)",uid,food,area,qty,int(time.time())+7200)
