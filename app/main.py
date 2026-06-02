import subprocess, sys, os

os.chdir(os.path.dirname(__file__) or ".")

# Write Caddyfile
caddyfile = """
{
    admin off
}

:8080 {
    reverse_proxy /api/* 127.0.0.1:8000
    templates
    file_server {
        root .. /web
        browse
    }
}
"""
with open("Caddyfile", "w") as f:
    f.write(caddyfile)

# Start Caddy in background
caddy_proc = subprocess.Popen(["caddy", "run", "--config", "Caddyfile"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# Start FastAPI
import uvicorn
from app.api import app
uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")

caddy_proc.terminate()