"""Local HTTP smoke test, using a temporary database."""
import json
import os
import tempfile
import threading
import urllib.request

with tempfile.TemporaryDirectory() as tmp:
    os.environ.pop("DATABASE_URL",None)
    os.environ["LOCAL_DB"]=os.path.join(tmp,"smoke.db")
    import app
    app.init()
    with app.make_server("127.0.0.1",0,app.app) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        base="http://127.0.0.1:"+str(server.server_port)
        for path in ("/","/ui.js","/style.css"):
            assert urllib.request.urlopen(base+path).read()
        result=json.load(urllib.request.urlopen(base+"/api/register",json.dumps({"name":"tester","password":"demo_password"}).encode()))
        req=urllib.request.Request(base+"/api/donations",headers={"Authorization":"Bearer "+result["token"]})
        assert isinstance(json.load(urllib.request.urlopen(req)),list)
        server.shutdown()
        print("HTTP OK")
