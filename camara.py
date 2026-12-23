"""Camera bridge. http://localhost:18791 for this Mac; https on the home network for the phone.
The phone page answers only on the home Wi-Fi address and never serves images back. Images are kept in memory only."""
import http.server, pathlib, socket, ssl, subprocess, threading, time
HERE = pathlib.Path(__file__).parent
LAN = subprocess.run(["/usr/sbin/ipconfig", "getifaddr", "en0"], capture_output=True, text=True).stdout.strip(); PORT = 8000; EMPTY = {"jpg": b"", "t": 0.0, "n": 0}
NOTE = {"text": "Connected. Waiting for the scan to start.", "done": False}
SRC = {"mac": dict(EMPTY), "phone": dict(EMPTY)}
PAGE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Tree camera</title>
<style>body{font:18px system-ui;background:#111;color:#eee;margin:16px}video{width:100%;max-height:75vh;object-fit:contain;background:#000}button{font:inherit;padding:14px 22px}h1{font-size:22px}#s{font-size:30px;font-weight:600;min-height:2.4em}</style>
<h1>Tree camera</h1><p id=s>Tap Start, then Allow.</p><ol id=h style="line-height:1.6"><li>Stand about 2 metres away with the <b>whole tree</b> in view.</li><li>When it says <b>HOLD STILL</b>, stay still for about 6 seconds. The lights go red and blue.</li><li>Tree turns <b>green</b>: got it. Take <b>one small step sideways</b>, keep facing the tree.</li><li>Tree turns <b>orange</b>: too shaky, stay there and try again.</li><li>Go around as far as you can. Aim for <b>12 or more</b> views, some held higher and some lower.</li><li>Tap <b>I am done scanning</b>. The tree blinks 3 times and shows OK when the 3D map is ready.</li></ol><p><button id=b>Start camera</button></p><p><button id=d hidden>I am done scanning</button></p><video id=v autoplay muted playsinline></video>
<script>
window.onload=()=>{if(!navigator.mediaDevices)document.getElementById('s').textContent='Open this page with https'};
const s=document.getElementById('s'),v=document.getElementById('v'),c=document.createElement('canvas');let off=0,n=0;
document.getElementById('b').onclick=start;
document.getElementById('d').onclick=async e=>{await fetch('done',{method:'POST'});e.target.textContent='Finishing...';};
async function sync(){let best=1e9;for(let i=0;i<8;i++){const a=Date.now(),t=+await(await fetch('time',{cache:'no-store'})).text(),z=Date.now();if(z-a<best){best=z-a;off=t*1000-(a+z)/2;}}}
async function start(){try{let q={width:{ideal:1280},height:{ideal:720},frameRate:{ideal:30},facingMode:{ideal:'environment'}};
let m=await navigator.mediaDevices.getUserMedia({video:q,audio:false});
const u=(await navigator.mediaDevices.enumerateDevices()).find(d=>d.kind=='videoinput'&&/C505/.test(d.label));
if(u){m.getTracks().forEach(x=>x.stop());m=await navigator.mediaDevices.getUserMedia({video:{...q,deviceId:{exact:u.deviceId}},audio:false});}
v.srcObject=m;await v.play();document.getElementById('b').remove();document.getElementById('d').hidden=false;try{await navigator.wakeLock.request('screen')}catch(e){}
await sync();loop();}catch(e){s.textContent='Camera did not start: '+e.name+' '+e.message;}}
async function loop(){for(;;){try{const k=Math.min(1,1280/Math.max(v.videoWidth,v.videoHeight));c.width=v.videoWidth*k;c.height=v.videoHeight*k;c.getContext('2d').drawImage(v,0,0,c.width,c.height);
const t=(Date.now()+off)/1000,b=await new Promise(r=>c.toBlob(r,'image/jpeg',.85));const r=await fetch('frame',{method:'POST',headers:{'X-T':t},body:b});
s.textContent=r.ok?(await r.text()||'Connected'):'Not accepted';}catch(e){s.textContent='Connection lost, retrying...';await new Promise(r=>setTimeout(r,500));}
await new Promise(r=>setTimeout(r,25));}}
</script></html>"""
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"; timeout = 30; src = "mac"; base = "/"; hosts = ("localhost:18791", "127.0.0.1:18791"); scheme = "http"
    def out(self, body=b"", code=200, kind="text/plain", extra=()):
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", "no-store"); self.send_header("Referrer-Policy", "no-referrer")
        for k, x in extra: self.send_header(k, x)
        self.end_headers(); self.wfile.write(body)
    def name(self):
        return self.path[len(self.base):] if self.headers.get("Host") in self.hosts and self.path.startswith(self.base) else None
    def do_GET(self):
        n = self.name()
        if n == "": return self.out(PAGE.encode(), kind="text/html; charset=utf-8")
        if n == "time": return self.out(repr(time.time()).encode())
        if n == "done" and self.src == "mac": return self.out(b"1" if NOTE["done"] else b"0")
        if n == "latest.jpg" and self.src == "mac":
            p = SRC["phone"]; k = "phone" if time.time() - p["t"] < 3 else "mac"; d = SRC[k]
            if d["jpg"]: return self.out(d["jpg"], kind="image/jpeg", extra=[("X-T", str(d["t"])), ("X-N", str(d["n"])), ("X-Source", k)])
        self.out(code=404)
    def do_POST(self):
        if self.src == "mac" and self.name() == "note" and self.headers.get("X-Local") == "1":
            NOTE.update(text=self.rfile.read(int(self.headers["Content-Length"])).decode(), done=False if self.headers.get("X-Reset") else NOTE["done"]); return self.out()
        size = int(self.headers.get("Content-Length", 0))
        if self.name() not in ("frame", "done") or self.headers.get("Origin") not in [f"{self.scheme}://{h}" for h in self.hosts] or size > 4_000_000:
            self.close_connection = True; return self.out(code=403)
        body = self.rfile.read(size)
        if self.name() == "done": NOTE["done"] = True; return self.out()
        SRC[self.src] = {"jpg": body, "t": float(self.headers["X-T"]), "n": SRC[self.src]["n"] + 1}; self.out(NOTE["text"].encode() if self.src == "phone" else b"")
    def log_message(self, *a): pass
class Phone(H): src = "phone"; hosts = (f"{LAN}:{PORT}",); scheme = "https"
class TLS(http.server.ThreadingHTTPServer):
    daemon_threads = True
    def finish_request(self, sock, addr):
        sock.settimeout(15)
        if sock.recv(1, socket.MSG_PEEK) != b"\x16":  # typed without https: send them to it
            sock.recv(4096); sock.sendall(f"HTTP/1.1 302 Found\r\nLocation: https://{LAN}:{PORT}/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()); return
        with CTX.wrap_socket(sock, server_side=True) as s: self.RequestHandlerClass(s, addr, self)
    def handle_error(self, *a): pass
have = subprocess.run(["openssl", "x509", "-in", HERE / ".cert/cert.pem", "-noout", "-text"], capture_output=True, text=True).stdout
if f"IP Address:{LAN}\n" not in have: subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "90", "-subj", "/CN=Tree camera", "-addext", f"subjectAltName=IP:{LAN}",
                "-keyout", HERE / ".cert/key.pem", "-out", HERE / ".cert/cert.pem"], check=True, capture_output=True)
CTX = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); CTX.load_cert_chain(HERE / ".cert/cert.pem", HERE / ".cert/key.pem")
threading.Thread(target=TLS((LAN, PORT), Phone).serve_forever, daemon=True).start()
print(f"camera page ready on https://{LAN}:{PORT}", flush=True)
http.server.ThreadingHTTPServer(("127.0.0.1", 18791), H).serve_forever()
