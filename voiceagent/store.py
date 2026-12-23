"""Calls, turns, caller memory and bookings, separated by tenant. SQLite by default: no server, no cost."""
import sqlite3, json, time, threading

SCHEMA = """
create table if not exists calls(id text primary key, tenant text not null, agent text, caller text, started real, ended real, outcome text, summary text);
create table if not exists turns(call text, tenant text not null, n integer, who text, lang text, text text, meta text, at real);
create table if not exists callers(tenant text not null, caller text not null, name text, lang text, last_call text, primary key(tenant, caller));
create table if not exists bookings(id integer primary key, tenant text not null, caller text, name text, resource text, date text, time text, status text, made real);
create table if not exists requests(id integer primary key, tenant text not null, call text, caller text, kind text, data text, made real);
create index if not exists t1 on turns(tenant, call); create index if not exists c1 on calls(tenant, caller);
create unique index if not exists b1 on bookings(tenant, resource, date, time) where status = 'booked';"""


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None); self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock(); self.db.executescript("pragma journal_mode=wal;" + SCHEMA)

    def q(self, sql, *a):
        with self.lock: return [dict(r) for r in self.db.execute(sql, a).fetchall()]

    def start(self, call, tenant, agent, caller):
        self.q("insert or replace into calls(id,tenant,agent,caller,started) values(?,?,?,?,?)", call, tenant, agent, caller, time.time())

    def turn(self, call, tenant, n, who, lang, text, **meta):
        self.q("insert into turns values(?,?,?,?,?,?,?,?)", call, tenant, n, who, lang, text, json.dumps(meta, ensure_ascii=False), time.time())

    def end(self, call, tenant, outcome, summary):
        self.q("update calls set ended=?, outcome=?, summary=? where id=? and tenant=?", time.time(), outcome, summary, call, tenant)

    def remember(self, tenant, caller, call=None, **kw):
        if not caller: return
        self.q("insert or ignore into callers(tenant,caller) values(?,?)", tenant, caller)
        for k, v in {**kw, "last_call": call}.items():
            if v and k in ("name", "lang", "last_call"): self.q(f"update callers set {k}=? where tenant=? and caller=?", v, tenant, caller)

    def caller(self, tenant, caller):
        r = self.q("select * from callers where tenant=? and caller=?", tenant, caller) if caller else []
        if not r: return None
        r[0]["calls"] = self.q("select started,outcome,summary from calls where tenant=? and caller=? and summary is not null order by started desc limit 3", tenant, caller)
        r[0]["bookings"] = self.bookings(tenant, caller); return r[0]

    def bookings(self, tenant, caller):
        if not caller: return []  # never show bookings to a hidden number
        return self.q("select * from bookings where tenant=? and caller=? and status='booked' and date>=date('now') order by date,time", tenant, caller)

    def book(self, tenant, caller, name, resource, date, tm):
        try: self.q("insert into bookings(tenant,caller,name,resource,date,time,status,made) values(?,?,?,?,?,?,'booked',?)", tenant, caller, name, resource, date, tm, time.time()); return True
        except sqlite3.IntegrityError: return False

    def save(self, tenant, call, caller, kind, data):
        with self.lock: return self.db.execute("insert into requests(tenant,call,caller,kind,data,made) values(?,?,?,?,?,?)", (tenant, call, caller, kind, json.dumps(data, ensure_ascii=False), time.time())).lastrowid

    def requests(self, tenant): return [{**r, "data": json.loads(r["data"])} for r in self.q("select * from requests where tenant=? order by id desc limit 200", tenant)]

    def taken(self, tenant, resource, date): return {r["time"] for r in self.q("select time from bookings where tenant=? and resource=? and date=? and status='booked'", tenant, resource, date)}
    def cancel(self, tenant, id): self.q("update bookings set status='cancelled' where tenant=? and id=?", tenant, id)
