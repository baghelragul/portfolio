import secrets
with open(".env","x") as f:
    for key in ("JWT_SECRET","DB_PASSWORD"):
        print(key+"="+secrets.token_hex(32),file=f)
