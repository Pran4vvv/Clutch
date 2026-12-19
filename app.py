"""Clutch - Esports Tournament Manager (Flask + SQLite)."""
import datetime, hmac, math, os, random, re, sqlite3
from functools import wraps
from flask import (Flask, g, render_template, request, redirect,
                   url_for, session, flash, abort, jsonify)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "change-this-secret-before-submitting"
DB = "esports.db"

# Organizer sign-ups need this code (set CLUTCH_ORGANIZER_CODE to change it).
# Internally an organizer has role "admin"; players have role "player".
ORGANIZER_CODE = os.environ.get("CLUTCH_ORGANIZER_CODE", "clutch-organizer")
ROLE_FOR = {"player": "player", "organizer": "admin"}

# Featured games on the home page. For each game you can add (all optional):
#   static/games/<slug>.jpg|png|webp   the card picture
#   static/videos/<slug>.mp4           a clip that plays on hover
#   a YouTube link in static/games/youtube.txt (gives both the picture and the hover preview)
GAMES = [
    {"name": "Valorant", "key": "valorant", "genre": "Tactical shooter", "tag": "5v5 agents, one round at a time", "c1": "#FF4655", "c2": "#3A0F5C", "slug": "valorant"},
    {"name": "League of Legends", "key": "league", "genre": "MOBA", "tag": "Lanes, objectives, late-game fights", "c1": "#C8A24A", "c2": "#0A2E57", "slug": "league-of-legends"},
    {"name": "Counter-Strike 2", "key": "counter-strike", "genre": "Tactical shooter", "tag": "Economy, utility, clean aim", "c1": "#F59E0B", "c2": "#1F2A44", "slug": "counter-strike-2"},
    {"name": "Dota 2", "key": "dota", "genre": "MOBA", "tag": "Deep drafts and huge comebacks", "c1": "#E11D48", "c2": "#2B0A1A", "slug": "dota-2"},
    {"name": "Rocket League", "key": "rocket league", "genre": "Sports", "tag": "Cars, a ball, pure chaos", "c1": "#3B82F6", "c2": "#F97316", "slug": "rocket-league"},
    {"name": "Fortnite", "key": "fortnite", "genre": "Battle royale", "tag": "Build, drop, survive the circle", "c1": "#A855F7", "c2": "#06B6D4", "slug": "fortnite"},
    {"name": "Apex Legends", "key": "apex", "genre": "Battle royale", "tag": "Squads, movement, fast fights", "c1": "#EF4444", "c2": "#7C2D12", "slug": "apex-legends"},
    {"name": "Rainbow Six Siege", "key": "rainbow six", "genre": "Tactical shooter", "tag": "Breach, hold, outthink them", "c1": "#EAB308", "c2": "#334155", "slug": "rainbow-six-siege"},
]

IMG_EXT = ("jpg", "jpeg", "png", "webp")

def yt_id(v):
    v = (v or "").strip()
    m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([\w-]{11})", v)
    if m: return m.group(1)
    return v if re.fullmatch(r"[\w-]{11}", v) else ""

def media_links():
    """static/games/youtube.txt lines look like:  valorant = https://www.youtube.com/watch?v=mfBoy9PyqR8"""
    out = {}
    try:
        with open(os.path.join(app.static_folder, "games", "youtube.txt"), encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    if yt_id(v): out[k.strip().lower()] = yt_id(v)
    except OSError:
        pass
    return out

def game_cards():
    links, sf, out = media_links(), app.static_folder, []
    for g in GAMES:
        s = g["slug"]
        has_clip = os.path.isfile(os.path.join(sf, "videos", s + ".mp4"))
        local_img = next((f"games/{s}.{e}" for e in IMG_EXT
                          if os.path.isfile(os.path.join(sf, "games", f"{s}.{e}"))), None)
        art = f"games/{s}.svg" if os.path.isfile(os.path.join(sf, "games", s + ".svg")) else None
        yt = links.get(s, "")
        card = {**g, "video": url_for("static", filename=f"videos/{s}.mp4") if has_clip else None,
                "yt": "" if has_clip else yt, "img": None, "img_fb": None}
        # picture priority: your own image > YouTube thumbnail > built-in artwork (.svg)
        if local_img:
            card["img"] = url_for("static", filename=local_img)
        elif yt:
            card["img"] = f"https://i.ytimg.com/vi/{yt}/maxresdefault.jpg"
            card["img_fb"] = url_for("static", filename=art) if art else f"https://i.ytimg.com/vi/{yt}/hqdefault.jpg"
        elif art:
            card["img"] = url_for("static", filename=art)
        out.append(card)
    return out

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
  pw_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'player');
CREATE TABLE IF NOT EXISTS teams(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, tag TEXT NOT NULL,
  owner_id INTEGER NOT NULL REFERENCES users(id));
CREATE TABLE IF NOT EXISTS players(
  id INTEGER PRIMARY KEY, team_id INTEGER NOT NULL REFERENCES teams(id),
  ign TEXT NOT NULL, role TEXT);
CREATE TABLE IF NOT EXISTS tournaments(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, game TEXT NOT NULL,
  start_date TEXT, max_teams INTEGER NOT NULL DEFAULT 8,
  status TEXT NOT NULL DEFAULT 'open', champion_id INTEGER REFERENCES teams(id));
CREATE TABLE IF NOT EXISTS entries(
  tournament_id INTEGER NOT NULL, team_id INTEGER NOT NULL,
  PRIMARY KEY(tournament_id, team_id));
CREATE TABLE IF NOT EXISTS matches(
  id INTEGER PRIMARY KEY, tournament_id INTEGER NOT NULL, round INTEGER NOT NULL,
  slot INTEGER NOT NULL, team1_id INTEGER, team2_id INTEGER,
  score1 INTEGER, score2 INTEGER, winner_id INTEGER);
CREATE TABLE IF NOT EXISTS chat(
  id INTEGER PRIMARY KEY, tournament_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
  username TEXT NOT NULL, body TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS chat_by_tournament ON chat(tournament_id, id);
CREATE TABLE IF NOT EXISTS team_members(
  team_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(team_id, user_id));
CREATE TABLE IF NOT EXISTS team_chat(
  id INTEGER PRIMARY KEY, team_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
  username TEXT NOT NULL, body TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS team_chat_by_team ON team_chat(team_id, id);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, topic TEXT NOT NULL,
  body TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
"""


# Questions shown on the home page (first 5) and on /faq. cat is used by the filter chips.
FAQS = [
    {"cat": "general", "q": "What is Clutch?",
     "a": "Clutch is a tournament manager for esports. Organizers create tournaments, teams register, and Clutch builds the bracket, tracks results and keeps a leaderboard."},
    {"cat": "players", "q": "How do I join a tournament?",
     "a": "Create a player account, make a team, add at least one player to it, then open a tournament that is still taking registrations and choose your team. Only the team owner can register it."},
    {"cat": "organizers", "q": "Who can create tournaments?",
     "a": "Only organizers. Organizer sign-up needs an access code, so players cannot make themselves organizers by accident. If you should have access, send us a message from the contact page."},
    {"cat": "general", "q": "How do the brackets work?",
     "a": "Clutch runs single elimination. When an organizer starts a tournament, the teams are seeded at random. If the number of teams is not a power of two, some teams get a bye and move straight to the next round. Lose a match and you are out."},
    {"cat": "players", "q": "Can I chat with my team?",
     "a": "Yes. Every team has a private chat for its owner and the people the owner adds by username. Every tournament also has an open chat that all logged-in users can post in."},
    {"cat": "general", "q": "Does Clutch cost anything?",
     "a": "There are no payments, prizes or fees built into Clutch. It only handles the organizing."},
    {"cat": "organizers", "q": "Who reports the match scores?",
     "a": "Organizers. Once both teams are known, the organizer enters the final scores on the bracket, the winner moves on automatically, and the last match crowns the champion."},
    {"cat": "players", "q": "Which games can I play?",
     "a": "Any. The home page features eight popular titles, but organizers can type in whatever game their tournament is for."},
    {"cat": "general", "q": "I forgot my password. What now?",
     "a": "Password resets are not available yet. Send a message from the contact page and we will help you out."},
]

# ---------- database helpers ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB)
    conn.executescript(SCHEMA)
    if not conn.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        conn.execute("INSERT INTO users(username,pw_hash,role) VALUES(?,?,'admin')",
                     ("admin", generate_password_hash("admin123")))
    conn.commit(); conn.close()

# ---------- auth ----------
@app.context_processor
def inject_user():
    return {"me": session.get("user"), "year": datetime.date.today().year}

def login_required(f):
    @wraps(f)
    def wrap(*a, **k):
        if "user" not in session:
            flash("Log in to continue.", "error")
            return redirect(url_for("login"))
        return f(*a, **k)
    return wrap

def admin_required(f):
    @wraps(f)
    @login_required
    def wrap(*a, **k):
        if session["user"]["role"] != "admin":
            flash("Only organizers can do that.", "error")
            return redirect(url_for("index"))
        return f(*a, **k)
    return wrap

@app.route("/register")
def register():
    return render_template("choose.html", mode="register")

@app.route("/register/<who>", methods=["GET", "POST"])
def register_as(who):
    if who not in ROLE_FOR: abort(404)
    if request.method == "POST":
        u, p = request.form["username"].strip(), request.form["password"]
        code = request.form.get("code", "")
        if len(u) < 3 or len(p) < 6:
            flash("Username needs 3+ characters and password 6+.", "error")
        elif who == "organizer" and not hmac.compare_digest(code.encode(), ORGANIZER_CODE.encode()):
            flash("That organizer access code is not right.", "error")
        else:
            try:
                db().execute("INSERT INTO users(username,pw_hash,role) VALUES(?,?,?)",
                             (u, generate_password_hash(p), ROLE_FOR[who]))
                db().commit()
                flash("Account created. Log in below.", "ok")
                return redirect(url_for("login_as", who=who))
            except sqlite3.IntegrityError:
                flash("That username is taken.", "error")
    return render_template("auth.html", mode="register", who=who)

@app.route("/login")
def login():
    return render_template("choose.html", mode="login")

@app.route("/login/<who>", methods=["GET", "POST"])
def login_as(who):
    if who not in ROLE_FOR: abort(404)
    if request.method == "POST":
        row = db().execute("SELECT * FROM users WHERE username=?",
                           (request.form["username"].strip(),)).fetchone()
        if not (row and check_password_hash(row["pw_hash"], request.form["password"])):
            flash("Wrong username or password.", "error")
        elif row["role"] != ROLE_FOR[who]:
            other = "player" if who == "organizer" else "organizer"
            flash(f"That is a {other} account. Use the {other} login instead.", "error")
        else:
            session["user"] = {"id": row["id"], "name": row["username"], "role": row["role"]}
            return redirect(url_for("index"))
    return render_template("auth.html", mode="login", who=who)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

# ---------- tournaments ----------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    sql = """SELECT t.*, (SELECT COUNT(*) FROM entries e WHERE e.tournament_id=t.id) AS n,
        (SELECT name FROM teams WHERE id=t.champion_id) AS champ FROM tournaments t"""
    args = ()
    if q:
        sql += " WHERE LOWER(t.game) LIKE ?"
        args = ("%" + q.lower() + "%",)
    rows = db().execute(sql + " ORDER BY t.id DESC", args).fetchall()
    return render_template("index.html", tournaments=rows, games=game_cards(), q=q, faqs=FAQS[:5])

@app.route("/tournament/new", methods=["GET", "POST"])
@admin_required
def new_tournament():
    if request.method == "POST":
        f = request.form
        db().execute("INSERT INTO tournaments(name,game,start_date,max_teams) VALUES(?,?,?,?)",
                     (f["name"], f["game"], f["start_date"], int(f["max_teams"])))
        db().commit()
        return redirect(url_for("index"))
    return render_template("new_tournament.html", games=GAMES)

@app.route("/tournament/<int:tid>")
def tournament(tid):
    t = db().execute("SELECT * FROM tournaments WHERE id=?", (tid,)).fetchone() or abort(404)
    entries = db().execute("""SELECT tm.* FROM entries e JOIN teams tm ON tm.id=e.team_id
                              WHERE e.tournament_id=?""", (tid,)).fetchall()
    ms = db().execute("""SELECT m.*, a.name AS n1, b.name AS n2 FROM matches m
        LEFT JOIN teams a ON a.id=m.team1_id LEFT JOIN teams b ON b.id=m.team2_id
        WHERE m.tournament_id=? ORDER BY round, slot""", (tid,)).fetchall()
    rounds = {}
    for m in ms:
        rounds.setdefault(m["round"], []).append(m)
    my_teams = []
    if "user" in session:
        taken = {e["id"] for e in entries}
        my_teams = [x for x in db().execute("SELECT * FROM teams WHERE owner_id=?",
                    (session["user"]["id"],)).fetchall() if x["id"] not in taken]
    champ = db().execute("SELECT name FROM teams WHERE id=?", (t["champion_id"],)).fetchone()
    return render_template("tournament.html", t=t, entries=entries, rounds=rounds,
                           total=len(rounds), my_teams=my_teams, champ=champ)

@app.route("/tournament/<int:tid>/join", methods=["POST"])
@login_required
def join(tid):
    t = db().execute("SELECT * FROM tournaments WHERE id=?", (tid,)).fetchone() or abort(404)
    team = db().execute("SELECT * FROM teams WHERE id=? AND owner_id=?",
                        (request.form["team_id"], session["user"]["id"])).fetchone() or abort(403)
    n = db().execute("SELECT COUNT(*) FROM entries WHERE tournament_id=?", (tid,)).fetchone()[0]
    if t["status"] != "open":
        flash("Registration is closed.", "error")
    elif n >= t["max_teams"]:
        flash("This tournament is full.", "error")
    elif db().execute("SELECT COUNT(*) FROM players WHERE team_id=?", (team["id"],)).fetchone()[0] < 1:
        flash("Add at least one player to your team first.", "error")
    else:
        db().execute("INSERT OR IGNORE INTO entries VALUES(?,?)", (tid, team["id"]))
        db().commit()
        flash(f"{team['name']} is registered.", "ok")
    return redirect(url_for("tournament", tid=tid))

@app.route("/tournament/<int:tid>/start", methods=["POST"])
@admin_required
def start(tid):
    ids = [r["team_id"] for r in db().execute(
        "SELECT team_id FROM entries WHERE tournament_id=?", (tid,))]
    if len(ids) < 2:
        flash("Need at least 2 teams to start.", "error")
        return redirect(url_for("tournament", tid=tid))
    random.shuffle(ids)                                   # random seeding
    size = 2 ** math.ceil(math.log2(len(ids)))            # pad to power of 2
    ids += [None] * (size - len(ids))                     # None = bye
    rounds = int(math.log2(size))
    c = db()
    for r in range(1, rounds + 1):
        for s in range(size // 2 ** r):
            t1, t2 = (ids[s], ids[size - 1 - s]) if r == 1 else (None, None)
            c.execute("INSERT INTO matches(tournament_id,round,slot,team1_id,team2_id) VALUES(?,?,?,?,?)",
                      (tid, r, s, t1, t2))
    for m in c.execute("SELECT * FROM matches WHERE tournament_id=? AND round=1 AND team2_id IS NULL",
                       (tid,)).fetchall():                # byes advance automatically
        c.execute("UPDATE matches SET winner_id=? WHERE id=?", (m["team1_id"], m["id"]))
        advance(c, m, m["team1_id"])
    c.execute("UPDATE tournaments SET status='running' WHERE id=?", (tid,))
    c.commit()
    return redirect(url_for("tournament", tid=tid))

def advance(c, m, winner):
    nxt = c.execute("SELECT id FROM matches WHERE tournament_id=? AND round=? AND slot=?",
                    (m["tournament_id"], m["round"] + 1, m["slot"] // 2)).fetchone()
    if nxt:
        col = "team1_id" if m["slot"] % 2 == 0 else "team2_id"
        c.execute(f"UPDATE matches SET {col}=? WHERE id=?", (winner, nxt["id"]))
    else:
        c.execute("UPDATE tournaments SET status='finished', champion_id=? WHERE id=?",
                  (winner, m["tournament_id"]))

@app.route("/match/<int:mid>/report", methods=["POST"])
@admin_required
def report(mid):
    c = db()
    m = c.execute("SELECT * FROM matches WHERE id=?", (mid,)).fetchone() or abort(404)
    s1, s2 = int(request.form["score1"]), int(request.form["score2"])
    if m["winner_id"] or not (m["team1_id"] and m["team2_id"]):
        flash("This match can't be scored.", "error")
    elif s1 == s2 or min(s1, s2) < 0:
        flash("Scores can't be tied or negative.", "error")
    else:
        w = m["team1_id"] if s1 > s2 else m["team2_id"]
        c.execute("UPDATE matches SET score1=?, score2=?, winner_id=? WHERE id=?", (s1, s2, w, mid))
        advance(c, m, w)
        c.commit()
    return redirect(url_for("tournament", tid=m["tournament_id"]))

@app.route("/tournament/<int:tid>/delete", methods=["POST"])
@admin_required
def delete_tournament(tid):
    for tbl in ("matches", "entries", "chat"):
        db().execute(f"DELETE FROM {tbl} WHERE tournament_id=?", (tid,))
    db().execute("DELETE FROM tournaments WHERE id=?", (tid,))
    db().commit()
    return redirect(url_for("index"))

# ---------- chat (polling JSON API shared by tournaments and teams) ----------
def chat_json(r):
    return {"id": r["id"], "uid": r["user_id"], "user": r["username"], "body": r["body"],
            "at": r["created_at"].replace(" ", "T") + "Z"}

def ajax_only():
    # a custom header can't be sent by a cross-site form post, so this blocks simple CSRF
    if request.headers.get("X-Requested-With") != "fetch":
        abort(400)

def chat_api(table, col, rid, allowed=True):
    """table/col are fixed internal names, never user input."""
    if not allowed:
        return jsonify(error="This chat is for team members."), 403
    c = db()
    if request.method == "POST":
        ajax_only()
        u = session.get("user")
        if not u:
            return jsonify(error="Log in to chat."), 401
        body = str((request.get_json(silent=True) or {}).get("body", "")).strip()
        if not 1 <= len(body) <= 300:
            return jsonify(error="Messages must be 1 to 300 characters."), 400
        if c.execute(f"SELECT 1 FROM {table} WHERE user_id=? AND created_at > datetime('now','-1 seconds')",
                     (u["id"],)).fetchone():
            return jsonify(error="Slow down a little."), 429
        cur = c.execute(f"INSERT INTO {table}({col},user_id,username,body) VALUES(?,?,?,?)",
                        (rid, u["id"], u["name"], body))
        c.commit()
        row = c.execute(f"SELECT * FROM {table} WHERE id=?", (cur.lastrowid,)).fetchone()
        return jsonify(chat_json(row)), 201
    after = request.args.get("after", 0, type=int)
    if after:
        rows = c.execute(f"SELECT * FROM {table} WHERE {col}=? AND id>? ORDER BY id LIMIT 100",
                         (rid, after)).fetchall()
    else:
        rows = c.execute(f"SELECT * FROM {table} WHERE {col}=? ORDER BY id DESC LIMIT 50",
                         (rid,)).fetchall()[::-1]
    live = [r["id"] for r in c.execute(
        f"SELECT id FROM {table} WHERE {col}=? ORDER BY id DESC LIMIT 50", (rid,))]
    return jsonify(messages=[chat_json(r) for r in rows], live=live)

def chat_remove(table, mid, mod=lambda row: False):
    ajax_only()
    u = session.get("user")
    if not u:
        return jsonify(error="Log in first."), 401
    row = db().execute(f"SELECT * FROM {table} WHERE id=?", (mid,)).fetchone() or abort(404)
    if not (u["role"] == "admin" or u["id"] == row["user_id"] or mod(row)):
        abort(403)
    db().execute(f"DELETE FROM {table} WHERE id=?", (mid,))
    db().commit()
    return jsonify(ok=True)

def is_member(team):
    """Team chat access: admins, the owner, and users the owner added."""
    u = session.get("user")
    if not u:
        return False
    if u["role"] == "admin" or u["id"] == team["owner_id"]:
        return True
    return bool(db().execute("SELECT 1 FROM team_members WHERE team_id=? AND user_id=?",
                             (team["id"], u["id"])).fetchone())

@app.route("/tournament/<int:tid>/chat", methods=["GET", "POST"])
def chat(tid):
    if not db().execute("SELECT 1 FROM tournaments WHERE id=?", (tid,)).fetchone():
        abort(404)
    return chat_api("chat", "tournament_id", tid)

@app.route("/chat/<int:mid>/delete", methods=["POST"])
def chat_delete(mid):
    return chat_remove("chat", mid)

@app.route("/team/<int:tid>/chat", methods=["GET", "POST"])
def team_chat(tid):
    t = db().execute("SELECT * FROM teams WHERE id=?", (tid,)).fetchone() or abort(404)
    return chat_api("team_chat", "team_id", tid, is_member(t))

@app.route("/team-chat/<int:mid>/delete", methods=["POST"])
def team_chat_delete(mid):
    u = session.get("user")
    def owner_can_moderate(row):
        t = db().execute("SELECT owner_id FROM teams WHERE id=?", (row["team_id"],)).fetchone()
        return bool(u and t and t["owner_id"] == u["id"])
    return chat_remove("team_chat", mid, owner_can_moderate)

# ---------- teams & players ----------
@app.route("/teams", methods=["GET", "POST"])
def teams():
    if request.method == "POST":
        if "user" not in session:
            return redirect(url_for("login"))
        try:
            db().execute("INSERT INTO teams(name,tag,owner_id) VALUES(?,?,?)",
                         (request.form["name"].strip(), request.form["tag"].strip().upper()[:5],
                          session["user"]["id"]))
            db().commit()
        except sqlite3.IntegrityError:
            flash("A team with that name already exists.", "error")
    rows = db().execute("""SELECT t.*, u.username AS owner,
        (SELECT COUNT(*) FROM players p WHERE p.team_id=t.id) AS n
        FROM teams t JOIN users u ON u.id=t.owner_id ORDER BY t.name""").fetchall()
    return render_template("teams.html", teams=rows)

def can_edit(team):
    u = session.get("user")
    return bool(u and (u["role"] == "admin" or u["id"] == team["owner_id"]))

@app.route("/team/<int:tid>", methods=["GET", "POST"])
def team(tid):
    t = db().execute("SELECT * FROM teams WHERE id=?", (tid,)).fetchone() or abort(404)
    if request.method == "POST":
        if not can_edit(t): abort(403)
        db().execute("INSERT INTO players(team_id,ign,role) VALUES(?,?,?)",
                     (tid, request.form["ign"].strip(), request.form["role"].strip()))
        db().commit()
    players = db().execute("SELECT * FROM players WHERE team_id=?", (tid,)).fetchall()
    members = db().execute("""SELECT u.id, u.username FROM team_members m
        JOIN users u ON u.id=m.user_id WHERE m.team_id=? ORDER BY u.username""", (tid,)).fetchall()
    owner = db().execute("SELECT username FROM users WHERE id=?", (t["owner_id"],)).fetchone()
    return render_template("team.html", t=t, players=players, editable=can_edit(t),
                           members=members, owner=owner, can_chat=is_member(t))

@app.route("/player/<int:pid>/remove", methods=["POST"])
@login_required
def remove_player(pid):
    p = db().execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone() or abort(404)
    t = db().execute("SELECT * FROM teams WHERE id=?", (p["team_id"],)).fetchone()
    if not can_edit(t): abort(403)
    db().execute("DELETE FROM players WHERE id=?", (pid,))
    db().commit()
    return redirect(url_for("team", tid=t["id"]))

@app.route("/team/<int:tid>/members/add", methods=["POST"])
@login_required
def add_member(tid):
    t = db().execute("SELECT * FROM teams WHERE id=?", (tid,)).fetchone() or abort(404)
    if not can_edit(t): abort(403)
    name = request.form.get("username", "").strip()
    u = db().execute("SELECT id FROM users WHERE username=?", (name,)).fetchone()
    if not u:
        flash("No account with that username.", "error")
    elif u["id"] == t["owner_id"]:
        flash("The owner already has access to the team chat.", "error")
    else:
        db().execute("INSERT OR IGNORE INTO team_members VALUES(?,?)", (tid, u["id"]))
        db().commit()
        flash(f"{name} can now use the team chat.", "ok")
    return redirect(url_for("team", tid=tid))

@app.route("/team/<int:tid>/members/<int:uid>/remove", methods=["POST"])
@login_required
def remove_member(tid, uid):
    t = db().execute("SELECT * FROM teams WHERE id=?", (tid,)).fetchone() or abort(404)
    if not can_edit(t): abort(403)
    db().execute("DELETE FROM team_members WHERE team_id=? AND user_id=?", (tid, uid))
    db().commit()
    return redirect(url_for("team", tid=tid))

# ---------- leaderboard ----------
@app.route("/leaderboard")
def leaderboard():
    rows = db().execute("""SELECT t.name, t.tag, COUNT(m.id) AS played,
        COALESCE(SUM(m.winner_id=t.id),0) AS wins,
        (SELECT COUNT(*) FROM tournaments x WHERE x.champion_id=t.id) AS titles
        FROM teams t LEFT JOIN matches m ON (m.team1_id=t.id OR m.team2_id=t.id)
          AND m.winner_id IS NOT NULL AND m.team1_id IS NOT NULL AND m.team2_id IS NOT NULL
        GROUP BY t.id ORDER BY titles DESC, wins DESC, played ASC""").fetchall()
    return render_template("leaderboard.html", rows=rows)

# ---------- about, faq, contact and legal pages ----------
TOPICS = ["General question", "Bug report", "Organizer access", "Feedback"]

@app.route("/about")
def about():
    return render_template("about.html", games=GAMES)

@app.route("/faq")
def faq():
    return render_template("faq.html", faqs=FAQS)

@app.route("/terms")
def terms():
    return render_template("terms.html")

@app.route("/privacy")
def privacy():
    return render_template("privacy.html")

@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        f = request.form
        if f.get("website"):                      # hidden honeypot field: bots fill it in
            return redirect(url_for("contact"))
        name, email = f.get("name", "").strip(), f.get("email", "").strip()
        topic, body = f.get("topic", ""), f.get("message", "").strip()
        if not (1 <= len(name) <= 60) or "@" not in email or len(email) > 120 or not (10 <= len(body) <= 1000):
            flash("Please add your name, a valid email and a message of at least 10 characters.", "error")
        else:
            db().execute("INSERT INTO messages(name,email,topic,body) VALUES(?,?,?,?)",
                         (name, email, topic if topic in TOPICS else TOPICS[0], body))
            db().commit()
            flash("Thanks! Your message has been sent.", "ok")
            return redirect(url_for("contact"))
    return render_template("contact.html", topics=TOPICS)

@app.route("/inbox")
@admin_required
def inbox():
    rows = db().execute("SELECT * FROM messages ORDER BY id DESC").fetchall()
    return render_template("inbox.html", rows=rows)

@app.route("/inbox/<int:mid>/delete", methods=["POST"])
@admin_required
def delete_message(mid):
    db().execute("DELETE FROM messages WHERE id=?", (mid,))
    db().commit()
    return redirect(url_for("inbox"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
