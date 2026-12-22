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

    def test_orders(self):
        a,b,m=self.register("alice"),self.register("bob"),self.admin()
        p="/api/products"
        new={"name":"Lamp","stock":2,"price":500}
        self.call("POST",p,a,new,403)
        pid=self.call("POST",p,m,new)["id"]
        for u in (a,b):
            self.call("PUT","/api/cart",u,{"product":pid,"qty":2})
        self.call("POST","/api/orders",a,{"total":999},409)
        self.call("POST","/api/orders",a,{"total":1000})
        self.call("POST","/api/orders",b,{"total":1000},409)
        self.assertEqual(self.call("GET","/api/orders",b),[])
        self.assertEqual(self.call("GET","/api/cart",a)["items"],[])
        self.assertEqual(self.call("GET","/api/cart",b)["total"],1000)
        self.call("PATCH",p+"/"+str(pid),m,new)
        self.call("DELETE",p+"/"+str(pid),m)
        self.assertFalse(any(i["id"]==pid for i in self.call("GET",p,a)))

    def test_tracking_and_favorites(self):
        buyer=self.register("tester")
        other=self.register("second")
        with app.database() as sql:
            sql("UPDATE users SET role='admin' WHERE name='second'")
        p=self.call("GET","/api/products",buyer)[0]
        self.call("PUT","/api/wishlist",buyer,{"product":p["id"]})
        self.assertEqual(self.call("GET","/api/wishlist",buyer),[p["id"]])
        self.assertEqual(self.call("GET","/api/wishlist",other),[])
        self.call("PUT","/api/cart",buyer,{"product":p["id"],"qty":1})
        order=self.call("POST","/api/orders",buyer,{"total":p["price"]})
        url="/api/orders/"+str(order["id"])+"/advance"
        self.call("POST",url,buyer,{"step":1},403)
        self.call("POST",url,other,{"step":2},409)
        for i in (1,2,3):
            self.call("POST",url,other,{"step":i})
        self.assertEqual(self.call("GET","/api/orders",buyer)[0]["step"],3)
