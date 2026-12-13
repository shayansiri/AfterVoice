import json
import sqlite3
import time


class Queue:
    def __init__(self, path, clock=time.time):
        self.now = clock
        self.db = sqlite3.connect(path, isolation_level=None)
        self.sql = self.db.execute
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS config (k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS jobs (
          peer INTEGER, mid INTEGER, due REAL, delay INTEGER, stage INTEGER DEFAULT 0,
          payload TEXT, PRIMARY KEY(peer,mid));
        CREATE INDEX IF NOT EXISTS ready ON jobs(stage,due);
        """)
        self.sql("UPDATE jobs SET stage=5 WHERE stage=4")
        self.sql("DELETE FROM jobs WHERE due<? AND stage>=3", (clock() - 86400,))

    def get(self, k, default=None):
        row = self.sql("SELECT v FROM config WHERE k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, k, v):
        self.sql("INSERT OR REPLACE INTO config VALUES(?,?)", (k, json.dumps(v)))

    def allowed(self, p):
        return self.get("on", False) and p not in self.get("skip", [])

    def stop(self, p=None):
        if p is None:
            self.put("on", False)
        else:
            self.put("skip", sorted(set(self.get("skip", [])) | {p}))
        self.sql(
            "UPDATE jobs SET stage=6,payload=NULL WHERE stage<3 AND (? IS NULL OR peer=?)", (p, p)
        )

    def enqueue(self, p, mid, sent):
        if not self.allowed(p) or sent < self.get("since", 0):
            return False
        pair = [self.get("a"), self.get("b")]
        if not all(pair):
            return False
        return bool(
            self.sql(
                """INSERT OR IGNORE INTO jobs(peer,mid,due,delay,payload)
            VALUES(?,?,?,?,?)""",
                (p, mid, sent + self.get("read", 120), self.get("wait", 30), json.dumps(pair)),
            ).rowcount
        )

    def update(self, j, stage, due):
        self.sql(
            """UPDATE jobs SET stage=?,due=?,payload=CASE WHEN ? IN (3,5,6) THEN NULL ELSE payload END
                    WHERE peer=? AND mid=? AND stage!=6""",
            (stage, due, stage, j["peer"], j["mid"]),
        )

    async def tick(self, seen, send, before=None):
        now = self.now()
        if now < self.get("pause", 0):
            return False
        j = self.sql(
            "SELECT * FROM jobs WHERE stage<3 AND due<=? ORDER BY due,rowid LIMIT 1", (now,)
        ).fetchone()
        if j is None:
            return False
        s, p = j["stage"], j["peer"]
        if not self.allowed(p) or now - j["due"] > 900:
            self.update(j, 6, now)
            return True
        try:
            if s == 0:
                await seen(p)
                self.update(j, 1, self.now() + j["delay"])
            else:
                # An interrupted send is ambiguous so we never retry it automatically
                if s == 1 and before:
                    await before(p)
                    row = self.sql(
                        "SELECT stage FROM jobs WHERE peer=? AND mid=?", (p, j["mid"])
                    ).fetchone()
                    if not self.allowed(p) or not row or row[0] != 1:
                        return True
                self.update(j, 4, now)
                await send(p, json.loads(j["payload"])[s - 1])
                self.update(j, s + 1 if self.allowed(p) else 6, self.now())
        except Exception as e:
            if type(e).__name__ in ("FloodWaitError", "SlowModeWaitError"):
                until = self.now() + e.seconds + 2
                self.put("pause", until)
                self.update(j, s, until)
            else:
                self.update(j, 5, self.now())
                self.put("error", type(e).__name__)
                raise
        return True
