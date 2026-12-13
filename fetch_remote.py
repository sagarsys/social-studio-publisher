#!/usr/bin/env python3
"""Download the remote post queue from the media host into remote_specs/.

The social-studio Scheduler uploads approved post specs to R2 (it cannot push to git).
queue.json lists them: {"specs": [{"id": "...", "url": "https://.../spec.json"}]}.
A spec in specs/ (this repo) always wins over a remote spec with the same id.
Never fails the run: a broken queue only means no remote posts this time.
"""
import json, os, sys, time, urllib.request

cfg = json.load(open("cloud.json"))
url = cfg.get("remote_queue")
os.makedirs("remote_specs", exist_ok=True)
if not url:
    print("remote queue: off"); sys.exit(0)
local = {json.load(open(os.path.join("specs", f)))["id"] for f in os.listdir("specs") if f.endswith(".json")}

def get(u):
    sep = "&" if "?" in u else "?"
    req = urllib.request.Request(f"{u}{sep}t={int(time.time())}", headers={"User-Agent": "SoulBlueprintPublisher/1.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

try:
    q = get(url)
except Exception as e:
    print(f"remote queue: could not load ({e})"); sys.exit(0)
n = 0
for item in q.get("specs", []):
    sid = item.get("id", "")
    if not sid or "/" in sid or sid in local:
        continue
    try:
        s = get(item["url"])
    except Exception as e:
        print(f"remote spec {sid}: could not load ({e})"); continue
    if s.get("id") != sid:
        print(f"remote spec {sid}: id mismatch, skipped"); continue
    json.dump(s, open(os.path.join("remote_specs", sid + ".json"), "w"), indent=1)
    n += 1
print(f"remote queue: {n} spec(s) loaded")
