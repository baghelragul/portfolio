from waitress import serve
from app import init, app

init()
serve(app, host="0.0.0.0", port=18092)
