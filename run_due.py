#!/usr/bin/env python3
"""Publish every approved spec whose time has come, once. Runs from GitHub Actions.
Ledger published.json is committed BEFORE each publish, so a re-run never posts twice."""
import glob, json, subprocess, sys, datetime as dt
from zoneinfo import ZoneInfo

def when(s):
    if "[" in s:
        base, tz = s[:-1].split("[")
        return dt.datetime.fromisoformat(base).replace(tzinfo=ZoneInfo(tz))
    return dt.datetime.fromisoformat(s)

def save(led, msg):
    json.dump(led, open("published.json", "w"), indent=1, sort_keys=True)
    subprocess.run(["git", "add", "published.json"], check=True)
    subprocess.run(["git", "commit", "-qm", msg], check=True)
    subprocess.run(["git", "push", "-q"], check=True)

def main():
    dry = "--dry-run" in sys.argv
    cfg = json.load(open("cloud.json"))
    start = dt.datetime.fromisoformat(cfg["post_from"].replace("Z", "+00:00"))
    late = dt.timedelta(minutes=cfg["max_late_minutes"])
    now = dt.datetime.now(dt.timezone.utc)
    led = json.load(open("published.json"))
    try:
        accounts = json.load(open("meta-social.config.json"))["accounts"]
    except FileNotFoundError:
        accounts = {"default": {}}
    failed = False
    deferred = set()  # put off by this run's time limit; the next run takes them
    began = dt.datetime.now(dt.timezone.utc)
    def due(f):
        return when(json.load(open(f))["scheduled_for"])
    files = glob.glob("specs/*.json") + glob.glob("remote_specs/*.json")
    # A "series" (e.g. the frames of one story set) must go out in order: a frame waits
    # while any earlier frame of its series has no ledger entry yet.
    series = {}
    for f in files:
        sp = json.load(open(f))
        if sp.get("series"):
            series.setdefault(sp["series"], []).append((when(sp["scheduled_for"]), sp["id"]))
    # Oldest first, so posts that come due in the same run go out in their scheduled order.
    for f in sorted(files, key=lambda f: (due(f), f)):
        s = json.load(open(f)); sid = s["id"]; t = when(s["scheduled_for"])
        if sid in led or t < start or t > now:
            continue
        if s.get("approved") is not True:
            print(f"SKIP {sid}: not approved"); continue
        acct = s.get("account", "default")
        if acct not in accounts:
            # Not recorded in the ledger, so it posts once the account's secrets are added.
            print(f"SKIP {sid}: account {acct!r} is not set up"); continue
        # The late check comes first, so a frame held below can never wait past its window unseen.
        if now - t > late:
            led[sid] = {"status": "missed", "due": t.isoformat()}
            print(f"MISSED {sid}: more than {cfg['max_late_minutes']} min late, not posting")
            failed = True
            if not dry: save(led, f"missed {sid}")
            continue
        if s.get("series"):
            frames = series[s["series"]]
            size = s.get("series_size")
            if size and len(frames) < size:
                # A frame file is missing this run (e.g. a remote download failed): hold them all.
                print(f"WAITING {sid}: only {len(frames)} of {size} frames of {s['series']} found this run")
                failed = True
                continue
            before = [i for (w, i) in frames if (w, i) < (t, sid) and i not in led]
            if before:
                print(f"WAITING {sid}: earlier frame(s) of {s['series']} not out yet: {', '.join(before)}")
                # Waiting behind a frame the time limit put off is a normal spillover, not a failure.
                if any(i not in deferred for i in before):
                    failed = True
                else:
                    deferred.add(sid)
                continue
        if dt.datetime.now(dt.timezone.utc) - began > dt.timedelta(minutes=10):
            # Leave room in the 30-minute job (checkout, the remote fetch and a slow video upload
            # all count): the rest goes out next run, still in order.
            print(f"WAITING {sid}: this run is near its time limit, next run takes it")
            deferred.add(sid)
            continue
        # Pre-flight check (no posting). If media is not online yet or the spec is invalid,
        # leave it out of the ledger so it is retried next run, until it is too late (then "missed").
        c = subprocess.run([sys.executable, "publisher/ig_publish.py", f, "--config", "meta-social.config.json", "--check"],
                           capture_output=True, text=True)
        if c.returncode != 0:
            print(f"WAITING {sid}: not ready, retrying next run\n" + (c.stdout + c.stderr).strip())
            failed = True
            continue
        if dry:
            print(f"WOULD PUBLISH {sid}"); continue
        led[sid] = {"status": "attempting", "at": now.isoformat()}
        save(led, f"attempting {sid}")
        r = subprocess.run([sys.executable, "publisher/ig_publish.py", f, "--config", "meta-social.config.json", "--publish"],
                           capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()
        print(out)
        ok = r.returncode == 0 and "PUBLISHED" in out
        led[sid] = {"status": "published" if ok else "failed", "at": now.isoformat(),
                    "log": "\n".join(l for l in out.splitlines() if "PUBLISHED" in l or "FAILED" in l or "error" in l.lower())[:1500]}
        save(led, f"{led[sid]['status']} {sid}")
        failed |= not ok
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
