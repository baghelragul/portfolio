import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory()
os.environ.pop("DATABASE_URL",None)
os.environ["LOCAL_DB"]=os.path.join(tmp.name,"test.db")
import app
app.init()


class Workflow(unittest.TestCase):
    def call(self,method,path,token="",data=None,status=200):
        body=json.dumps(data).encode() if data is not None else b""
        code=[]
        path,_,query=path.partition("?")
        env={"PATH_INFO":path,"REQUEST_METHOD":method,"QUERY_STRING":query,
             "HTTP_AUTHORIZATION":"Bearer "+token,"CONTENT_LENGTH":str(len(body)),
             "wsgi.input":io.BytesIO(body)}
        result=json.loads(app.app(env,lambda s,h:code.append(int(s[:3])))[0])
        self.assertEqual(code,[status],result)
        return result

    def register(self,name,role=None):
        payload={"name":name,"password":"Testing1234","role":role or app.ROLES[0]}
        return self.call("POST","/api/register",data=payload)["token"]

    def admin(self):
        token=self.register("manager")
        with app.database() as sql:
            sql("UPDATE users SET role='admin' WHERE name='manager'")
        return token

    def test_auth(self):
        self.call("POST","/api/register",data={"name":"bad","role":"admin","password":"Testing1234"},status=400)
        token=self.register("alex")
        self.call("GET","/api/missing",token+"x",status=401)
        with patch("app.time.time",return_value=9999999999):
            self.call("GET","/api/missing",token,status=401)
        self.call("POST","/api/login",data={"name":"alex","password":"invalid"},status=401)
        self.assertIn("token",self.call("POST","/api/login",data={"name":"alex","password":"Testing1234"}))

    def test_pickup(self):
        d,n,n2,m=self.register("donor"),self.register("help","ngo"),self.register("team","ngo"),self.admin()
        p="/api/donations"
        data={"area":"Paldi, Ahmedabad","food":"Rice","portions":10,"deadline":int(app.time.time())+3600}
        self.call("POST",p,n,data,403)
        item=self.call("POST",p,d,data)
        self.assertEqual(len(self.call("GET",p+"?area=PALDI",n)),1)
        self.assertEqual(self.call("GET",p+"?area=Surat",n),[])
        url=p+"/"+str(item["id"])+"/"
        self.call("POST",url+"request",n)
        self.call("POST",url+"request",n2,status=409)
        self.call("POST",url+"approve",n,status=403)
        self.call("POST",url+"approve",d)
        self.call("POST",url+"collect",n2,status=409)
        self.call("POST",url+"collect",n)
        self.call("GET","/api/dashboard",n,status=403)
        self.assertEqual(self.call("GET","/api/dashboard",m)["counts"][0]["portions"],10)
        self.call("POST",p,d,data)
        with patch("app.time.time",return_value=data["deadline"]+5):
            fresh=app.token(1)
            self.assertEqual(self.call("GET","/api/donations",fresh),[])
