"""Keep database writes offline during the final snapshot."""
def app(environ,start_response):
    if environ["PATH_INFO"]=="/health":
        start_response("200 OK",[("Content-Type","application/json")])
        return [b'{"maintenance":true}']
    start_response("503 Service Unavailable",[("Content-Type","text/html; charset=utf-8"),("Retry-After","120"),("Cache-Control","no-store")])
    return [b'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Misfits Baseball</title><body style="background:#071528;color:white;font:18px system-ui;padding:10vw"><strong style="color:#53cfff">MISFITS BASEBALL</strong><h1>Brief maintenance</h1><p>We are moving team records to our new database. Please try again in a few minutes.</p>']
