#!/usr/bin/env python3
"""Serve one review folder on 127.0.0.1 (standard library only).

python3 serve.py --directory <review-dir> [--port 0]
Port 0 picks a free port; the URL is printed on the first line. Stop with Ctrl+C."""
import argparse, functools, http.server, sys

p = argparse.ArgumentParser()
p.add_argument("--directory", required=True)
p.add_argument("--port", type=int, default=0)
a = p.parse_args()
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=a.directory)
handler.func.extensions_map.update({".js": "text/javascript", ".mjs": "text/javascript", ".glb": "model/gltf-binary", ".json": "application/json"})
srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler)
print(f"http://127.0.0.1:{srv.server_address[1]}/", flush=True)
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
