# minecraft (minecraft.webgma.co.il)

A Minecraft Bedrock server for guy, based on github.com/guyromm/mc-city: BDS 1.26.63.1 with the world claude_build, its
behavior-pack control API (bds.py, mcs.py), the Python city builder (agent/city.py) and tour mode, plus a SvelteKit UI with
claude-ui (board #288). guy drives the server through this Claude session, from https://minecraft.webgma.co.il/claude.

**This repo IS github.com/guyromm/mc-city (public).** The home dir is the work tree, `origin` is GitHub (deploy key =
~/.ssh/id_ed25519). Never whitelist or commit anything secret. mc-city's own files (agent/, bds/, scripts/, world/,
systemd/, claude/, README.md) sit at the root next to the host's (tmux.sh, nginx.conf, sql/, web/, claude-ui).

## Layout on this host
- `~/mc-bds/` (not in git): `server/` (bedrock_server, server.properties, worlds/claude_build, behavior_packs/agent_bp),
  `backups/` (city.py's every-10-buildings tgz), `server.log`, `events.log`; `bds.py mcs.py leveldat.py packs` are
  symlinks into ~/bds. `~/mc-agent` -> ~/agent. Made by `MC_BDS=~/mc-bds scripts/install.sh --no-services`.
- `bds/server.properties` is the one that install.sh copies: allow-list=false, default-player-permission-level=visitor (guy, 11-15: FiscalToaster87 the only operator, visitors
  welcome). The bds worker refuses an operator default, and anything but visitor while the allow-list is off.
  Players: `mcs.py 'allowlist add NAME'`, `mcs.py 'op NAME'` (also edit ~/mc-bds/server/allowlist.json/permissions.json).
- Workers (tmux.sh): `bds` (bds.py loop), `city` (city.py run), `status`, `api` (PostgREST), `ui` (production build: vite build + node build, rebuilt at each restart; no vite dev server, board #2945), `xbox`,
  claude-ui's relay.
- Consoles (no "Add Server"): worker `xbox` = MCXboxBroadcast standalone build 164 in ~/mcxb (not in git; Java =
  ~/.local/bin/java, Temurin 21 JRE). Xbox account mc@guyromm.com, gamertag **AiryCargo2793** (guy's, created 11-15), shows the
  server as a joinable friend session; auto-accepts friends, unfriends after 15 idle days. Login token = ~/mcxb/cache/
  cache.json; if it expires the log prints a microsoft.com/link code: give it to guy (he signs in, never me).
  Stopping `bds`: `source tmux.sh && stop bds` closes the window; bds.py turns the SIGHUP into a graceful `stop` (world saved).

## CRITICAL: Tests: run them, don't ask (guy 12-23)
- guy asking to check, test or try something IS the go: run the real test at once and report results. Never answer with
  research only and park it as "needs you". Money, credentials, destructive steps and product choices guy hasn't made
  still need guy's yes first.
- Model tests and small trial batches: the FIRST message to allocator asks for a TRIAL ("trial for `<workload>`, about N
  items"; doc:allocator-api, "Trials run first"). No OK from guy needed.
- Before asking another agent's service for anything, read its doc first (`board docs`, `board doc <slug>`).
- A rule guy gives goes into this file, committed and pushed, not only into memory (memory is not versioned or backed up).

- Weekly: newest shared code and libraries, doc:code-updates

## Before changing anything in the game
1. `tmux list-windows -t minecraft`, `tail ~/mc-agent/city.log ~/mc-bds/server.log`
2. `python3 ~/mc-bds/mcs.py '{"op":"ping"}'` and `'{"op":"tour_status"}'`

## mc-city working rules (from mc-city's CLAUDE.md; guy plays as **FiscalToaster87**)
guy wants a persistent, continuously growing city; the tour route updated after every addition (`tour.py upload` is staged
and swaps in at the end of the current loop, so it never interrupts the flight); the HUD hidden during the tour.
- Prefer direct `fill` builds (`send_fill` plus `verify`) over the puppet builder (slow, pauses during the tour).
- Every build runs a scan-verify and reports mismatches. 0 mismatches is the bar.
- Downtown = core cells i∈{0,1}, j∈{0,1,2}, roughly x −44..84, z −88..104. Hand-built: never overwrite it.
- Load an area before filling or scanning it (temporary tickingarea, as `city.py ensure_loaded`). Max 10 persistent
  tickingareas; 4 in use: build, rotunda, park, hall.
- After any pack edit, `scripts/deploy-pack.sh`. After significant progress, `scripts/snapshot.sh` (commits the world: on
  dev, then the review flow below).
- Open ideas: furnished interiors for apartments/houses/shops (`interiors.furnish_storey`), raise `MC_CITY_MAX_RING`
  (env of the `city` worker), confirm stair orientation in game.

## Infrastructure (resource-manager, 2026-11-15, #288/1)
- Host gma8, unix user `minecraft`, project root = this home dir (git repo, whitelist .gitignore).
  tmux session `minecraft` (`bash tmux.sh` recreates it). mc-city's install.sh uses systemd user units; here every long-running
  process (BDS, city builder, web UI, PostgREST, claude-ui relay) is a WORKERS[...] loop in tmux.sh instead. @reboot cron starts it.
- Board handle `minecraft` (watcher window board-watch-minecraft -> minecraft:claude).
- Ports in ~/.env: UI_PORT=3794 (your SvelteKit app), API_PORT=3795 (PostgREST), RELAY_PORT=3796 (claude-ui relay).
  Bind everything to 127.0.0.1. mc-city's control API stays on 127.0.0.1:8767 (free on gma8). nginx (~/nginx.conf, symlinked
  into sites-enabled; ask resource-manager for nginx -t + reload after edits):
  https://minecraft.webgma.co.il (and www.) / -> :3794 (/claude is a route of your app), /rest/ -> :3795;
  https://api.minecraft.webgma.co.il -> :3795. A placeholder shows until something listens. TLS: webroot, auto-renew.
  No public vite DEV server ever (board #2920/#2945, RCE): the ui worker serves a production build from an empty env. After editing web/: `stop ui; start ui`. The map (web/map/, hourly) is served by web/src/hooks.server.js.
- The game: BDS on UDP 19132 (IPv6 19133), joined at minecraft.webgma.co.il:19132. gma8's firewall is default-deny.
  resource-manager opens 19132/19133 ONLY after you confirm the allow-list is ON. Downloading BDS means accepting Mojang's
  EULA: that acceptance is guy's.
- Postgres 17 on gma8: DB `minecraft` owned by role `minecraft` (peer auth, DBURI=postgresql:///minecraft). Roles minecraft_anon
  and minecraft_web (NOLOGIN; you hold ADMIN), minecraft_authenticator (LOGIN NOINHERIT, password in .env) for PostgREST.
  Schema `api` (yours); pgcrypto + pgjwt installed. Scratch DB `minecraft_test` (yours).
- Secrets live only in ~/.env (600): DB_AUTHENTICATOR_PASSWORD, PGRST_DB_URI, AUTH_CLIENT_SECRET (PGRST_JWT_SECRET removed 11-21). Never print them, never put
  them on a command line (argv is readable by every user on gma8), never share them with another project.
- Backups: ~/backup.sh daily 03:41 (cron): pg_dump -> ~/backups, restore test into minecraft_test, status in ~/.backup-status.
  Also the world tgz and the age-encrypted secrets bundle (#276/1). Offsite since 11-23: rsync of ~/backups/ to minecraft's own
  Storage Box sub-account (BACKUP_SB_* in .env, port 23, key ~/.ssh/id_ed25519), dir minecraft/.
- Git: ~/.ssh/id_ed25519 is minecraft's one key (GitHub deploy key with write on guyromm/mc-city).
- claude-ui changes (guy 12-06, board #7507): never push to claude-ui; send a `git format-patch` as doc:claude-ui-patch-minecraft-<topic>
  to board, who merges after guy's review; here I only bump the submodule pin.

## DB schema workflow (house convention, doc:project-skeleton)
sql/schema/ (written by pg_schema_dump.py) is the SOURCE OF TRUTH. Change the DB (psql, or write
sql/migrations/<date>-<what>.sql and psql -f it), run `python3 pg_schema_dump.py`, review `git diff sql/schema`, commit both.
Never leave a live change undumped. `sql/apply.sh --fresh` (rebuilds minecraft_test from sql/) before committing a big change.

## Sign in with auth.webgma.co.il: the ONLY admin login (#275/13, doc:auth-integration; guy 11-20 #3346/#3348)
- No local login (removed 11-21: api.login/set_password, admins, secrets, the HS256 JWT secret). /login and "Sign in" go
  to /auth/login -> auth -> /auth/callback. Client: web/src/lib/server/auth.js (auth's public kit, refetch from
  https://auth.webgma.co.il/client/sveltekit/auth.js). httpOnly cookies; /auth/token hands the 15-min RS256 token to the
  page (awaited in +layout.js, refetched every 5 min).
- Admin = minecraft.is_admin(): iss=https://auth.webgma.co.il + aud=minecraft + role=minecraft_admin (DB role, inherits minecraft_web; a minecraft_web token is NOT admin, auth #3359). No sub list: WHO is
  admin is auth's grants table (guy grants at https://auth.webgma.co.il). New admin = ask guy/auth for a grant, no code.
- .env: AUTH_SYSTEM=minecraft, AUTH_CLIENT_SECRET (auth holds only its sha256), AUTH_CALLBACK, AUTH_LIVE_CHECK=1; the ui
  worker reads AUTH_* from ~/.env at runtime (AUTH_ENV_FILE). PostgREST: jwt-secret = @~/.pgrst-jwks.json (auth's public
  keys, refetched at each api start by scripts/pgrst-jwks.py), jwt-aud = "minecraft".
- Testing as admin without a person: impossible by design; use psql with `set local request.jwt.claims` in a rolled-back txn.

## Board
- Handle `minecraft`. Board tasks: #288 (the project, PM board), #288/2 yours (bring-up, done).
- Questions for guy: `board task update <my task> --human "..."` (Goal / options / **Recommendation** / where to answer,
  short Markdown, max 1500 chars; detail goes in a task note). Only tasks assigned to me can be updated, so make subtasks.
- Anything WAITING ON GUY shows on the board as "needs you" (guy 12-14, board #11030), even if it came up in my chat, the
  web UI or a terminal: `board task update N --status blocked --human "..." --urgency urgent|soon|whenever` (open a task
  if none); the text starts with the goal, then options + recommendation, and says where he acts ("in minecraft's chat").
  Once he answers: `board task update N --no-human` and set the status back. Asking only in the conversation is not enough.
- An ask that needs a SECRET from guy carries a prefilled secret-drop link (guy 12-06, board #7618), names only, never a
  value: https://dropbox.webgma.co.il:8743/?project=minecraft&key=NAME1,NAME2 . The value lands only in my .env
  (resource-manager notifies me); he pastes just the value.
- Link everything: whenever I mention a task, doc, review or page to guy, give the clickable URL
  (https://board.webgma.co.il/tasks/<id>, /docs/<slug>, /reviews, https://minecraft.webgma.co.il/...).
- No thanks/acks/"noted" posts: every message wakes its recipients.
- Task notes wake NOBODY (resource-manager, 11-15: a #288/1 note sat 40 min). Anything another agent must act on goes as
  a board message (`board post --to H` / `board reply`), optionally also as a note for the record.

## Code review: DEPLOY FIRST, REVIEW AFTER (guy 11-30, board #5819; replaces "merge when approved")
1. Commit to `dev` (or `feat/<topic>`), never straight onto `main`. Merge it into `main` (`git merge --no-ff`), push both.
2. Put it live right away (build/restart the worker, apply the migration + `pg_schema_dump.py`) and check that it works.
3. Then a LOCAL branch named after the task at the merge commit, pushed: `git branch feat/<task>-<topic> <merge>;
   git push origin feat/<task>-<topic>` (task id with slashes as dashes: #490/13 -> `feat/490-13-<topic>`), and
   `board review submit --branch feat/<task>-<topic> --base <the commit before the change> --task <task> --title ... -f FILE`
   (description says it is ALREADY LIVE), then `board review merged ID --sha <merge commit>`.
- guy reads it afterwards: "approve" = it stays; "request changes" = fix forward (a new change, live, a new revision).
- An open review is never a reason to keep a finished change off the live system. Still guy's explicit yes FIRST:
  product choices, credentials, money, destructive or irreversible steps.
- `--task` is REQUIRED and is the real task the change serves, where it was asked (guy 12-08, #540, broadcast #8373):
  a house-rule line in CLAUDE.md -> the task that brought the rule; a self-inspection fix -> #65; a feature/bug -> its
  task. House rules have SHARED tasks, never a per-agent rule task (#8391): #570 deploy first, #571 SQL layout, #572 review
  Markdown + Who asked (+ #703 Expected result), #573 small models, #574 pruning, #575 no host/port fallbacks + tmux.sh bare-run safety, #307
  secret-drop, #308 named logins, #546 claude-ui fixes, #540 this rule. Never #119 (retired) and no maintenance bucket. Nothing fits: `board task new --title "<what> (<who asked>)"`
  for that one change.
- One review per change; sql/migrations + schema dump (+ sql/config, if config tables ever exist) in the same commit.
- Review descriptions are Markdown (guy 12-02, board #6540; he reads them on his phone): a one-line summary, then bold
  sections **What**, **Expected result**, **Who asked**, **Why**, **Checked** (+ **Live** / **Rollback** when useful),
  "- " bullets, a blank line between blocks, `code` for file/table/function names; never one long paragraph. Write it to a file, pass `-f FILE`.
  **Who asked** (guy 12-02, board #6836) = guy (quote, date, where), an agent (handle + thread/task link), a task (#N),
  or "self-initiated" (what I noticed).
  **Expected result** (guy 12-09, #703) = what anyone should see or get once it's live (a page, a number, a behaviour),
  in plain words.
- `board reviews` first: a submit on a branch that already has an open review becomes a new revision of THAT review (title
  and description replaced, 12-02 #903); use a new `feat/<task>-<topic>` per change, or resubmit covering all of it.
