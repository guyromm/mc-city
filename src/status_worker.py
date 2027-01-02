#!/usr/bin/env python3
"""Poll the mc-city control API (127.0.0.1:8767) and keep minecraft.server_status current for the web UI.

Runs forever, one check every STATUS_EVERY seconds (default 5, for the live player map); exits non-zero on a DB error so the tmux loop
restarts it. A dead BDS is not an error: it is written as online=false, and after DOWN_AFTER s the Claude pane is told (once
per outage).

Also keeps the operators: BDS keys permissions.json by xuid, known only once a player has connected, so every name in
MC_OPERATORS (comma-separated, from .env) that shows up in a "Player connected: NAME, xuid: X" line is written into
permissions.json as operator and applied with `permission reload`.

And watches the one outside login that can expire unseen, the Xbox account behind the console listing: if
~/mcxb/logs/latest.log stops updating for 10 min or asks for a microsoft.com/link sign-in, it records
`login-check xbox --fail` (ok hourly otherwise); resource-manager alerts (#65/30/1), I flag guy with --human (he signs in, never me).
"""
import json, os, re, socket, subprocess, sys, time
from pathlib import Path
import psycopg

EVERY = int(os.environ.get("STATUS_EVERY", "5"))      # players for the live map; log reads only every SLOW s
SLOW = 30
HOME = Path.home()
STATE = HOME / "agent/city/state.json"
PROPS = HOME / "mc-bds/server/server.properties"
SERVER_LOG = HOME / "mc-bds/server.log"
PERMS = HOME / "mc-bds/server/permissions.json"
XBOX_LOG = HOME / "mcxb/logs/latest.log"
XBOX_OUT = HOME / "logs/xbox.log"   # the worker's own copy: latest.log is rotated at midnight
XBOX_STALE = 600   # MCXboxBroadcast logs "Updated session!" every ~30 s; 10 min of silence = the console listing is down
DOWN_AFTER = 300   # a restart or a deploy takes well under this
DOWN_MSG = "game server offline for 5 min (no ping on 127.0.0.1:8767): see ~/mc-bds/server.log and window w-bds"
SIGNAL_MSG = ("Xbox friend session: NetherNet signalling failed and has not restarted for 5 min, so nobody can join through it: "
              "source ~/tmux.sh; stop xbox; start xbox")
OPERATORS = {n.strip().lower() for n in os.environ.get("MC_OPERATORS", "").split(",") if n.strip()}


def mcs(*reqs, timeout=10):
    """Send requests (raw console lines or dicts) to bds.py; return the parsed replies."""
    with socket.create_connection(("127.0.0.1", 8767), timeout=timeout) as s:
        f = s.makefile("rw")
        out = []
        for r in reqs:
            f.write((json.dumps(r) if isinstance(r, dict) else r) + "\n"); f.flush()
            out.append(json.loads(f.readline()))
        return out


def prop(name):
    try:
        for line in PROPS.read_text().splitlines():
            if line.startswith(name + "="): return line.split("=", 1)[1].strip()
    except OSError:
        pass


def version():
    try:   # "Version: 1.26.63.1" near the top of the newest start in server.log
        with SERVER_LOG.open("rb") as f:
            f.seek(max(0, SERVER_LOG.stat().st_size - 2_000_000))
            hits = re.findall(rb"Version: ([0-9.]+)", f.read())
        return hits[-1].decode() if hits else None
    except OSError:
        return None


def plots():
    try: return len(json.loads(STATE.read_text()).get("built", {}))
    except (OSError, ValueError): return None


def sync_operators():
    if not OPERATORS: return
    try:
        with SERVER_LOG.open("rb") as f:
            f.seek(max(0, SERVER_LOG.stat().st_size - 2_000_000))
            seen = {m[1].decode(): m[0].decode() for m in re.findall(rb"Player connected: ([^,\n]+), xuid: (\d+)", f.read())}
        perms = json.loads(PERMS.read_text() or "[]")
    except (OSError, ValueError):
        return
    have = {p.get("xuid") for p in perms if p.get("permission") == "operator"}
    add = [(x, n) for x, n in seen.items() if n.lower() in OPERATORS and x not in have]
    if not add: return
    perms = [p for p in perms if p.get("xuid") not in {x for x, _ in add}] + [{"permission": "operator", "xuid": x} for x, _ in add]
    PERMS.write_text(json.dumps(perms, indent=2) + "\n")
    try:
        mcs("permission reload")
    except OSError:
        pass   # applied at the next start anyway
    print("operator:", ", ".join(f"{n} ({x})" for x, n in add), flush=True)


def xbox_problem():
    """The outside login (Xbox account AiryCargo2793): silence in its log, or a microsoft.com/link sign-in request."""
    try:
        age = time.time() - XBOX_LOG.stat().st_mtime
        with XBOX_LOG.open("rb") as f:
            f.seek(max(0, XBOX_LOG.stat().st_size - 20000)); tail = f.read()
    except OSError as e:
        return f"no xbox log ({e.__class__.__name__})"
    last_ok = tail.rfind(b"Updated session!")
    if re.search(rb"microsoft\.com/link", tail[last_ok + 1:] if last_ok >= 0 else tail):
        return "Xbox login needs guy: a microsoft.com/link sign-in code is in ~/mcxb/logs/latest.log"
    if age > XBOX_STALE:
        return f"xbox log silent for {int(age // 60)} min (session not updating)"
    return None


def signaling_dead():
    """The join signalling can fail while "Updated session!" goes on: true if the last failure has no start after it."""
    try:
        with XBOX_OUT.open("rb") as f:
            f.seek(max(0, XBOX_OUT.stat().st_size - 2_000_000)); tail = f.read()
    except OSError:
        return False   # a missing log is xbox_problem()'s business
    return tail.rfind(b"Failed to start NetherNet signaling") > tail.rfind(b"NetherNet signaling started")


XBOX_REPORT = 3600   # login-check period: ok once an hour, a change at once (resource-manager alerts on fail / 2x silence)


def login_check(problem):
    """Report the Xbox login to the board's central login health (guy 12-15, #65/30); board does the alerting."""
    cmd = ["/usr/local/bin/login-check", "xbox", "--fail" if problem else "--ok", "--every", "1 hour",
           "-m", problem or "console listing session updating"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode: print("login-check failed:", (r.stderr or r.stdout).strip()[:200], flush=True)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired) as e:
        print("login-check failed:", e, flush=True); return False


def tell_claude(msg):
    """notify_claude from tmux.sh, as backup.sh does."""
    try:
        r = subprocess.run(["bash", "-c", 'source "$1" >/dev/null && notify_claude "$2"', "notify",
                            str(Path(__file__).resolve().parent.parent / "tmux.sh"), msg], timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired) as e:
        print("notify failed:", e, flush=True); return False


def watch_down(online, off_since, told, now, msg=DOWN_MSG):
    """Return the new (off_since, told)."""
    if online:
        return None, False
    off_since = off_since or now
    if not told and now - off_since >= DOWN_AFTER:
        told = tell_claude(msg)
    return off_since, told


def check():
    try:
        ping, players, tour = mcs({"op": "ping"}, {"op": "players"}, {"op": "tour_status"})
        if not ping.get("ok"): raise OSError(f"ping: {ping}")
        return dict(online=True, players=players.get("result") or [], tour=tour.get("result"))
    except (OSError, ValueError) as e:
        return dict(online=False, players=[], tour=None)


def main():
    with psycopg.connect(os.environ["DBURI"], autocommit=True) as db:  # no fallback: a missing DBURI fails loudly
        last_slow, ver, xbox_last, xbox_sent = 0.0, None, "unset", 0.0
        off_since, told = None, False
        sig_since, sig_told = None, False
        while True:
            st = check()
            off_since, told = watch_down(st["online"], off_since, told, time.time())
            if time.time() - last_slow >= SLOW:      # these read up to 2 MB of server.log
                sync_operators(); ver = version() or ver; last_slow = time.time()
                sig_since, sig_told = watch_down(not signaling_dead(), sig_since, sig_told, time.time(), SIGNAL_MSG)
                xp = xbox_problem()                  # report a change at once, otherwise hourly
                if (xp != xbox_last or time.time() - xbox_sent >= XBOX_REPORT) and login_check(xp):
                    if xp != xbox_last: print("xbox:", xp or "ok", flush=True)
                    xbox_last, xbox_sent = xp, time.time()
            db.execute("""UPDATE minecraft.server_status SET online=%(online)s, players=%(players)s, tour=%(tour)s,
                            version=coalesce(%(version)s, version), max_players=%(max)s, plots_built=%(plots)s,
                            online_since=CASE WHEN NOT %(online)s THEN NULL WHEN online THEN online_since ELSE now() END,
                            checked_at=now()""",
                       dict(online=st["online"], players=json.dumps(st["players"]), tour=json.dumps(st["tour"]),
                            version=ver, max=int(prop("max-players") or 0) or None, plots=plots()))
            time.sleep(EVERY)


if __name__ == "__main__":
    main()
