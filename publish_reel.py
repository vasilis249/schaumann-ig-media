#!/usr/bin/env python3
"""Ανεβάζει στο @agrinerra το reel που έχει το ημερολόγιο (queue.json) για σήμερα, ένα τη μέρα.

    python3 publish_reel.py              # έλεγχος: τι έχει σήμερα και γιατί, δεν δημοσιεύει τίποτα
    python3 publish_reel.py --publish    # δημοσιεύει ΕΝΑ reel και γράφει το log.json

Θέλει IG_ACCESS_TOKEN στο περιβάλλον. Δεν το τυπώνει ποτέ. Δεν ξαναδοκιμάζει δημοσίευση στα τυφλά:
πρώτα κοιτάζει τι είναι ήδη στο Instagram.
"""
import argparse, datetime as dt, json, os, pathlib, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
D = pathlib.Path(__file__).resolve().parent
API = "https://graph.instagram.com/v22.0/"
REPO = "vasilis249/schaumann-ig-media"
MIN_HOURS = 16  # ένα τη μέρα, με περιθώριο αν το χθεσινό βγήκε αργά
TRAILER = "\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01UaQEVB1ju6WBdwzd73FG2U"


def git(*a, cwd=D, raw=False):
    r = subprocess.run(["git", *a], cwd=cwd, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"git {a[0]}: {r.stderr.decode()[-300:]}")
    return r.stdout if raw else r.stdout.decode().strip()


def call(path, post=False, tries=3, **p):
    p["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    q = urllib.parse.urlencode(p)
    for n in range(tries):
        try:
            req = urllib.request.Request(API + path, q.encode()) if post else API + path + "?" + q
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read()).get("error", {})
            except ValueError:
                err = {}
            raise RuntimeError(f"{path}: {err.get('message', e.reason)} (code {err.get('code', e.code)})") from None
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if n == tries - 1:
                raise RuntimeError(f"{path}: δίκτυο ({type(e).__name__})") from None
            time.sleep(5 * (n + 1))


def first(s):
    return (s or "").strip().split("\n")[0].strip()


def live(caption):
    """Το reel με αυτή την πρώτη γραμμή, αν είναι ήδη στο προφίλ."""
    for m in call("me/media", fields="id,timestamp,permalink,caption,media_product_type", limit=50)["data"]:
        if m.get("media_product_type") == "REELS" and first(m.get("caption")) == first(caption):
            return m


def cdn(name):
    """Commit χωρίς ιστορικό με μόνο το σημερινό reel (το jsDelivr θέλει < 50 MB ανά commit)."""
    files = [f"reels/{name}.mp4", f"covers/{name}.jpg"]
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        for f in files:
            (t / f).parent.mkdir(parents=True, exist_ok=True)
            (t / f).write_bytes(git("show", f"HEAD:{f}", raw=True))
        git("init", "-q", "-b", "cdn-reels", cwd=t)
        git("add", ".", cwd=t)
        git("-c", "user.name=Claude", "-c", "user.email=noreply@anthropic.com", "commit", "-qm", f"CDN {name}{TRAILER}", cwd=t)
        git("push", "-qf", git("remote", "get-url", "origin"), "cdn-reels", cwd=t)
        sha = git("rev-parse", "HEAD", cwd=t)
    urls = [f"https://cdn.jsdelivr.net/gh/{REPO}@{sha}/{f}" for f in files]
    for u, want in zip(urls, ("video/mp4", "image/jpeg")):
        for n in range(10):
            try:
                with urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=150) as r:
                    got = r.headers.get("content-type", "")
                break
            except (urllib.error.URLError, TimeoutError) as e:
                got = f"{getattr(e, 'code', e)}"
                time.sleep(30)
        if want not in got:
            sys.exit(f"Το CDN δεν δίνει το αρχείο ({got}): {u}. Τίποτα δεν στάλθηκε στο Instagram.")
    return urls


def save(log, name, m):
    log.append({"name": name, "id": m["id"], "permalink": m.get("permalink"), "timestamp": m.get("timestamp")})
    (D / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n")
    git("add", "log.json")
    git("-c", "user.name=Claude", "-c", "user.email=noreply@anthropic.com", "commit", "-qm", f"Ανέβηκε {name}{TRAILER}")
    git("push", "-q", "origin", "HEAD:reels")


def pick(plan, done, today):
    """(reel, σημειώσεις): το σημερινό του ημερολογίου.

    Αν έμεινε πίσω ένα εποχικό, παίρνει τη θέση του πρώτου reel που ισχύει όλο τον χρόνο (αυτό πάει στην πρώτη άδεια μέρα).
    """
    todo = [p for p in plan if p["reel"] not in done]
    end = lambda p: p["to"] or "9999"
    for p in todo:
        if not (p["from"] or "") <= p["date"] <= end(p):
            sys.exit(f"Λάθος στο queue.json: {p['reel']} στις {p['date']}, εκτός εποχής.")
    if len({p["date"] for p in todo}) < len(todo) or len({p["reel"] for p in plan}) < len(plan):
        sys.exit("Λάθος στο queue.json: δύο reels την ίδια μέρα, ή το ίδιο reel δύο φορές.")
    now = next((p for p in todo if p["date"] == today), None)
    late = sorted((p for p in todo if p["date"] < today <= end(p)), key=end)
    if late and (now is None or (late[0]["to"] and not now["to"])):
        now = late[0]
    notes = [f"Έμεινε πίσω: {p['reel']} ({p['date']}). " + ("Θα μπει μόνο του." if p in late else f"Η εποχή του πέρασε στις {p['to']}.")
             for p in todo if p["date"] < today and p is not now]
    after = min((p for p in todo if p["date"] > today), key=lambda p: p["date"], default=None)
    if after:
        notes.append(f"Μετά: {after['date']} {after['reel']}")
    days, row = {p["date"] for p in todo}, 0
    while str(dt.date.fromisoformat(today) + dt.timedelta(row)) in days:
        row += 1
    notes.append(f"Μένουν {len(todo)} reels. Συνεχόμενες μέρες με reel, μαζί με σήμερα: {row}.")
    if row < 30:
        notes.append("ΠΡΟΣΟΧΗ: λιγότερο από ένας μήνας με reel κάθε μέρα. Χρειάζονται καινούργια για την εποχή που έρχεται.")
    return now, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()
    if not os.environ.get("IG_ACCESS_TOKEN"):
        sys.exit("Λείπει το IG_ACCESS_TOKEN.")
    git("pull", "-q", "--ff-only", "origin", "reels")
    plan, log = (json.loads((D / f).read_text()) for f in ("queue.json", "log.json"))
    p, notes = pick(plan, {x["name"] for x in log}, str(dt.datetime.now(ZoneInfo("Europe/Athens")).date()))
    print("\n".join(notes))
    if not p:
        return print("Σήμερα το ημερολόγιο δεν έχει reel. Δεν ανεβάζω τίποτα.")
    name = p["reel"]
    caption = (D / "captions" / f"{name}.txt").read_text().strip()
    m = live(caption)
    if m:
        print("Ήταν ήδη στο Instagram, το γράφω στο log:", m["permalink"])
        return save(log, name, m)
    if log:
        last = dt.datetime.strptime(log[-1]["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        h = (dt.datetime.now(dt.timezone.utc) - last).total_seconds() / 3600
        if h < MIN_HOURS:
            sys.exit(f"Το προηγούμενο reel ανέβηκε πριν από {h:.0f} ώρες. Ένα τη μέρα: δεν ανεβάζω άλλο.")
    print(f"Σήμερα: {name} · {p['topic']} · {p['season']}: {p['why']}\n---\n{caption}\n---")
    if p.get("check"):
        print("ΠΡΙΝ ΑΝΕΒΕΙ:", p["check"])
    if not a.publish:
        return print("Έλεγχος OK. Για δημοσίευση: --publish")
    video, cover = cdn(name)
    # Η φωνή είναι ρεαλιστική και φτιαγμένη με AI: το Instagram ζητά την ετικέτα, αλλιώς δεν προτείνει το reel σε νέο κοινό (ανακοίνωση 2/12/2026).
    cid = call("me/media", True, media_type="REELS", video_url=video, cover_url=cover, caption=caption, share_to_feed="true", is_ai_generated="true")["id"]
    for _ in range(90):
        s = call(cid, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            sys.exit(f"Το Instagram απέρριψε το βίντεο: {s.get('status')}. Δεν δημοσιεύτηκε.")
        time.sleep(5)
    else:
        sys.exit("Το Instagram αργεί να επεξεργαστεί το βίντεο. Δεν δημοσιεύτηκε.")
    for n in range(6):
        try:
            mid = call("me/media_publish", True, tries=1, creation_id=cid)["id"]
            break
        except RuntimeError as e:
            if "(code 9007)" in str(e) and n < 5:  # δεν ήταν έτοιμο ακόμα, δεν βγήκε τίποτα
                time.sleep(10)
                continue
            time.sleep(20)
            m = live(caption)
            if m:
                print("Η απάντηση ήταν σφάλμα, αλλά το reel ανέβηκε:", m["permalink"])
                return save(log, name, m)
            sys.exit(f"Δεν δημοσιεύτηκε: {e}. Μη δοκιμάσεις ξανά χωρίς να δεις τι είναι στο προφίλ.")
    m = call(mid, fields="id,permalink,timestamp")
    print("Δημοσιεύτηκε:", m["permalink"])
    save(log, name, m)


if __name__ == "__main__":
    main()
