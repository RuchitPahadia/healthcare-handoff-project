"""Expected of a page that holds patient data: it cannot be framed, types are not sniffed, scripts are limited."""
import subprocess, time, urllib.request, os, re
A="WORK/security"
PY="PROJECT/.venv/Scripts/python"
if os.path.exists(A+"/hdr.db"): os.remove(A+"/hdr.db")
srv=subprocess.Popen([PY,A+"/serve.py","hdr","8218"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        try: urllib.request.urlopen("http://127.0.0.1:8218/api/auth/health"); break
        except OSError: time.sleep(.2)
    for p in ("/","/checks/x","/assets/a.js","/api/auth/health","/api/docs"):
        r=urllib.request.urlopen("http://127.0.0.1:8218"+p); h={k.lower():v for k,v in r.headers.items()}
        print(p, r.status, {k:h.get(k,"MISSING") for k in ("content-security-policy","x-frame-options","x-content-type-options")})
        if p=="/api/docs": print("  scripts on the app's own origin:", re.findall(r'<script src="([^"]+)"', r.read().decode()))
finally:
    srv.terminate(); srv.wait(10)
