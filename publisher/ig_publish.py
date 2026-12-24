#!/usr/bin/env python3
"""ig_publish.py - publish an approved Soul Blueprint post to Instagram (Unified Login token).

Stdlib only. Reads meta-social.config.json (access_token, ig_user_id) and a post spec:

  {
    "id": "2026-12-09-descendant",
    "type": "reel" | "carousel" | "image" | "story",   # story: 1 image or video (max 60 s), no caption
    "media": ["https://media.example/…/01.png", ...],   # public HTTPS URLs, in order
    "cover_url": "https://…/cover.jpg",                 # optional, reels only
    "caption": "…",
    "alt_text": ["…", ...],                             # image/carousel: one per media item (warns if missing)
    "ai_generated": false,                              # true: apply Meta's "AI info" label on IG
    "audio": {"audio_id": "…", "audio_volume": 25, "video_volume": 100, "title": "…"},  # reels only: Instagram music
    "approved": false,                                  # must be true to publish
    "account": "memento-magic"                          # optional: which account in the config; default "default"
  }

Usage:
  python3 ig_publish.py spec.json --config meta-social.config.json --check     # validate only, never posts
  python3 ig_publish.py spec.json --config meta-social.config.json --publish   # posts to IG, then FB Page if fb_page_id set
  python3 ig_publish.py spec.json --config meta-social.config.json --facebook-only  # FB Page only (backfill)
"""
import argparse, json, sys, time, urllib.error, urllib.parse, urllib.request
import uuid

API = "https://graph.facebook.com/v24.0"


def call(method, path, token, **params):
    data = None
    url = f"{API}/{path}"
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise SystemExit(f"Graph API error {e.code} on {path}: {body}")


def head_ok(url):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0 (Macintosh) SoulBlueprintPublisher/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200, r.headers.get("Content-Type", "")
    except Exception as e:
        return False, str(e)


def check(spec):
    problems = []
    t = spec.get("type")
    media = spec.get("media", [])
    cap = spec.get("caption", "")
    if t not in ("reel", "carousel", "image", "story"):
        problems.append(f"type must be reel, carousel, image or story, got {t!r}")
    if t == "carousel" and not (2 <= len(media) <= 20):
        problems.append(f"carousel needs 2-20 items, has {len(media)}")
    if t in ("reel", "image", "story") and len(media) != 1:
        problems.append(f"{t} needs exactly 1 media URL, has {len(media)}")
    if len(cap) > 2200:
        problems.append(f"caption is {len(cap)} chars (max 2200)")
    if cap.count("#") > 30:
        problems.append("more than 30 hashtags")
    if t in ("image", "carousel"):
        alts = spec.get("alt_text") or []
        if not alts:
            print("WARNING: no alt_text in spec; images go out without descriptions")
        elif len(alts) != len(media) or not all(a.strip() for a in alts):
            problems.append(f"alt_text needs one non-empty entry per image ({len(alts)} for {len(media)})")
        elif any(len(a) > 1000 for a in alts):
            problems.append("alt_text entries must be 1000 chars or fewer")
    for u in media + ([spec["cover_url"]] if spec.get("cover_url") else []):
        if not u.startswith("https://"):
            problems.append(f"not a public https URL: {u}")
            continue
        ok, info = head_ok(u)
        if not ok:
            problems.append(f"URL not reachable: {u} ({info})")
        elif t == "reel" and u in media and "video" not in info:
            problems.append(f"reel media is not served as video: {u} ({info})")
        elif t == "story" and "image" not in info and "video" not in info:
            problems.append(f"story media is not served as an image or video: {u} ({info})")
        elif t not in ("reel", "story") and "image" not in info:
            problems.append(f"not served as an image: {u} ({info})")
    return problems


def wait_ready(cid, token, timeout_s):
    start = time.time()
    while time.time() - start < timeout_s:
        st = call("GET", cid, token, fields="status_code,status").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SystemExit(f"container {cid} failed: {st}")
        time.sleep(5)
    raise SystemExit(f"container {cid} not ready after {timeout_s}s")


def is_video(url):
    return "video" in head_ok(url)[1]


def alt(spec, i):
    alts = spec.get("alt_text") or []
    return alts[i] if i < len(alts) else ""


def create(ig, token, spec, **p):
    """Create a container; add the AI label when asked, retrying without it if the API rejects it."""
    if spec.get("ai_generated"):
        try:
            return call("POST", f"{ig}/media", token, is_ai_generated="true", **p)["id"]
        except SystemExit as e:
            print(f"WARNING: is_ai_generated rejected ({e}); posting without it. Add the AI label in the app.")
    if "audio_configuration" in p:
        try:
            return call("POST", f"{ig}/media", token, **p)["id"]
        except SystemExit as e:
            print(f"WARNING: audio rejected ({e}); posting the reel without Instagram music.")
            p = {k: v for k, v in p.items() if k != "audio_configuration"}
    return call("POST", f"{ig}/media", token, **p)["id"]


def publish(spec, token, ig):
    t, media, cap = spec["type"], spec["media"], spec.get("caption", "")
    if t == "story":
        # Stories take no caption and no stickers through the API.
        if is_video(media[0]):
            cid = call("POST", f"{ig}/media", token, media_type="STORIES", video_url=media[0])["id"]
            wait_ready(cid, token, 600)
        else:
            cid = call("POST", f"{ig}/media", token, media_type="STORIES", image_url=media[0])["id"]
            wait_ready(cid, token, 120)
        pub = call("POST", f"{ig}/media_publish", token, creation_id=cid)
        return pub["id"], "(story: no permalink; check the profile)"
    if t == "image":
        cid = create(ig, token, spec, image_url=media[0], caption=cap, alt_text=alt(spec, 0))
        wait_ready(cid, token, 120)
    elif t == "reel":
        p = dict(media_type="REELS", video_url=media[0], caption=cap, share_to_feed="true")
        au = spec.get("audio") or {}
        if au.get("audio_id"):
            # Instagram Audio API (Facebook Login only): licensed music from Meta's catalogue.
            p["audio_configuration"] = json.dumps({"audio_id": str(au["audio_id"]),
                                                   "audio_volume": int(au.get("audio_volume", 25)),
                                                   "video_volume": int(au.get("video_volume", 100))})
        if spec.get("cover_url"):
            p["cover_url"] = spec["cover_url"]
        cid = create(ig, token, spec, **p)
        wait_ready(cid, token, 600)
    else:
        kids = []
        for i, u in enumerate(media):
            k = call("POST", f"{ig}/media", token, image_url=u, is_carousel_item="true",
                     alt_text=alt(spec, i))["id"]
            wait_ready(k, token, 120)
            kids.append(k)
        cid = create(ig, token, spec, media_type="CAROUSEL", children=",".join(kids), caption=cap)
        wait_ready(cid, token, 180)
    pub = call("POST", f"{ig}/media_publish", token, creation_id=cid)
    link = call("GET", pub["id"], token, fields="permalink").get("permalink")
    return pub["id"], link


# ---------- Facebook Page cross-post ----------
# Graph API posts to Instagram do NOT trigger the app's "share to Facebook" setting,
# so we post to the linked Page ourselves. Config (accounts.default):
#   "fb_page_id": "<page id>"                      (required to enable cross-posting)
#   "fb_page_access_token": "<page token>"         (optional; else fetched with access_token,
#                                                   which then needs pages_manage_posts on the Page)
RUPLOAD = "https://rupload.facebook.com/video-upload/v24.0"


def page_token(acct):
    if acct.get("fb_page_access_token"):
        return acct["fb_page_access_token"]
    r = call("GET", acct["fb_page_id"], acct["access_token"], fields="access_token")
    if "access_token" not in r:
        raise SystemExit("could not get a Page access token: the token needs pages_manage_posts "
                         "and the Page must be assigned to the system user")
    return r["access_token"]


# Media is uploaded to Facebook as bytes. Letting Facebook fetch the URL fails when the host's
# robots.txt blocks Meta's crawler (403 "Restricted by robots.txt", Dec 2026).
def fetch_media(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh) SoulBlueprintPublisher/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def fb_photo(page, token, url, **params):
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
             for k, v in params.items()]
    parts += [f'--{boundary}\r\nContent-Disposition: form-data; name="source"; filename="media.jpg"\r\n'
              'Content-Type: application/octet-stream\r\n\r\n'.encode(), fetch_media(url),
              f"\r\n--{boundary}--\r\n".encode()]
    req = urllib.request.Request(f"{API}/{page}/photos", method="POST", data=b"".join(parts),
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Graph API error {e.code} on {page}/photos: {e.read().decode(errors='replace')}")


def fb_upload_video(vid, token, url, what):
    body = fetch_media(url)
    req = urllib.request.Request(f"{RUPLOAD}/{vid}", method="POST", data=body,
                                 headers={"Authorization": "OAuth " + token, "offset": "0",
                                          "file_size": str(len(body)), "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Facebook {what} upload error {e.code}: {e.read().decode(errors='replace')}")


def fb_wait_video(vid, token, timeout_s=600):
    start = time.time()
    while time.time() - start < timeout_s:
        st = call("GET", vid, token, fields="status").get("status", {})
        if st.get("video_status") == "ready" or (st.get("publishing_phase") or {}).get("status") == "complete":
            return
        if st.get("video_status") == "error":
            raise SystemExit(f"Facebook video {vid} failed: {st}")
        time.sleep(10)


def publish_facebook(spec, acct):
    page = acct["fb_page_id"]
    tok = page_token(acct)
    t, media, cap = spec["type"], spec["media"], spec.get("caption", "")
    if t == "story":
        if is_video(media[0]):
            vid = call("POST", f"{page}/video_stories", tok, upload_phase="start")["video_id"]
            fb_upload_video(vid, tok, media[0], "story")
            r = call("POST", f"{page}/video_stories", tok, upload_phase="finish", video_id=vid)
        else:
            photo = fb_photo(page, tok, media[0], published="false")["id"]
            r = call("POST", f"{page}/photo_stories", tok, photo_id=photo)
        return r.get("post_id") or r.get("id") or "ok", "(story)"
    if t == "image":
        r = fb_photo(page, tok, media[0], message=cap, alt_text_custom=alt(spec, 0))
        post_id = r.get("post_id") or r["id"]
    elif t == "carousel":
        ids = [fb_photo(page, tok, u, published="false",
                    alt_text_custom=alt(spec, i))["id"] for i, u in enumerate(media)]
        params = {"message": cap}
        for i, fid in enumerate(ids):
            params[f"attached_media[{i}]"] = json.dumps({"media_fbid": fid})
        post_id = call("POST", f"{page}/feed", tok, **params)["id"]
    else:  # reel
        vid = call("POST", f"{page}/video_reels", tok, upload_phase="start")["video_id"]
        fb_upload_video(vid, tok, media[0], "reel")
        call("POST", f"{page}/video_reels", tok, upload_phase="finish", video_id=vid,
             video_state="PUBLISHED", description=cap)
        fb_wait_video(vid, tok)
        post_id = vid
    link = call("GET", post_id, tok, fields="permalink_url").get("permalink_url")
    return post_id, link


def crosspost_facebook(spec, acct):
    """Never raises: a Facebook problem must not make anyone re-run the Instagram publish."""
    if not acct.get("fb_page_id"):
        print("FACEBOOK SKIPPED: no fb_page_id in config (cross-posting not set up)")
        return
    try:
        try:
            pid, link = publish_facebook(spec, acct)
        except SystemExit as e:
            # A stored Page token dies when its user session is invalidated (OAuth code 190,
            # e.g. after a password change). Fetch a fresh one with access_token and retry once.
            if not (acct.get("fb_page_access_token") and '"code":190' in str(e)):
                raise
            print(f"WARNING: stored Page token rejected ({e}); retrying with a Page token fetched from access_token. "
                  "Delete or renew the FB_PAGE_ACCESS_TOKEN secret.")
            acct = {k: v for k, v in acct.items() if k != "fb_page_access_token"}
            pid, link = publish_facebook(spec, acct)
        print(f"FACEBOOK PUBLISHED {spec['id']}: post {pid} {link}")
    except SystemExit as e:
        print(f"FACEBOOK FAILED {spec['id']} (Instagram post is live, do not re-run --publish): {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--config", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--publish", action="store_true")
    g.add_argument("--facebook-only", action="store_true",
                   help="post only to the Facebook Page (backfill for a post already on Instagram)")
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    spec.setdefault("caption", "")
    name = spec.get("account", "default")
    acct = json.load(open(a.config))["accounts"].get(name)
    if not acct:
        print(f"NOT READY:\n- account {name!r} is not set up (its GitHub secrets are missing)")
        sys.exit(2)
    probs = check(spec)
    if probs:
        print("NOT READY:\n- " + "\n- ".join(probs))
        sys.exit(2)
    print(f"READY: {spec['id']} [{name}] ({spec['type']}, {len(spec['media'])} media, {len(spec['caption'])} chars)")
    if a.check:
        print("Facebook cross-post: " + ("on, Page " + acct["fb_page_id"] if acct.get("fb_page_id") else "OFF (no fb_page_id in config)"))
        return
    if spec.get("approved") is not True:
        sys.exit("Refusing to publish: spec is not marked approved:true")
    if a.facebook_only:
        crosspost_facebook(spec, acct)
        return
    mid, link = publish(spec, acct["access_token"], acct["ig_user_id"])
    print(f"PUBLISHED {spec['id']}: media {mid} {link}", flush=True)
    crosspost_facebook(spec, acct)


if __name__ == "__main__":
    main()
