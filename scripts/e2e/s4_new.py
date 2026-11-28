"""Scenarios N to Z: what was added after round one, at the API level.

Unlike s2/s3 this script starts its own scratch instances on port 8799 (the port must be
free), each with its own folders under one temp directory, and stops them at the end:

    .venv/Scripts/python scripts/e2e/s4_new.py [--keep]

Instance 1: empty book, a temp mascots folder (a copy of the shipped `bubu` pack plus two
test packs), the shipped `content/`. Stopped for the restore and started again on the
restored database (README, "Memulihkan di laptop").
Instance 2: a new data folder that holds only the backup file, a temp content folder, and
`BUBU_ALLOWED_HOSTS=buku.test`.
"""
import datetime as dt
import http.client
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

from lib import BASE, call, check, show, summary

PORT = 8799
REPO = Path(__file__).resolve().parents[2]
KEEP = "--keep" in sys.argv
INT_MAX = 2_147_483_647


# ---------------------------------------------------------------- helpers
def port_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


class Server:
    """One `bububook start --port 8799` process with its own environment and log file."""

    def __init__(self, data_dir, log_path, **env):
        self.data_dir, self.log_path, self.extra = Path(data_dir), Path(log_path), env
        self.proc = self.log = None

    def start(self):
        if port_open():
            sys.exit(f"Port {PORT} is in use: stop whatever listens there first.")
        env = dict(os.environ, BUBU_DATA_DIR=str(self.data_dir), BUBU_AI_PROVIDER="none",
                   PYTHONIOENCODING="utf-8", **{k: str(v) for k, v in self.extra.items()})
        self.log = open(self.log_path, "ab")
        # The module, not the .exe launcher: terminating the launcher can leave its child.
        self.proc = subprocess.Popen(
            [sys.executable, "-c", "from bububook.cli import app; app()", "start", "--port", str(PORT)],
            cwd=str(REPO), env=env, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(120):
            if self.proc.poll() is not None:
                sys.exit(f"The server stopped at once; see {self.log_path}")
            try:
                if call("GET", "/health")[0] == 200:
                    return self
            except OSError:
                pass
            time.sleep(0.5)
        self.stop()
        sys.exit("The server did not answer /api/health within a minute.")

    def stop(self):
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=20)
            self.proc = None
        if self.log is not None:
            self.log.close()
            self.log = None
        for _ in range(40):
            if not port_open():
                return True
            time.sleep(0.25)
        return False

    def log_text(self):
        return self.log_path.read_text(encoding="utf-8", errors="replace")


def req(method, path, headers=None, body=None, host=f"127.0.0.1:{PORT}"):
    """A request with full control of the headers (Host included). Returns status, headers, body."""
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    data = json.dumps(body).encode() if body is not None else None
    conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    conn.putheader("Host", host)
    if data is not None:
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(len(data)))
    for name, value in (headers or {}).items():
        conn.putheader(name, value)
    conn.endheaders(data)
    r = conn.getresponse()
    payload = r.read()
    out = (r.status, {k.lower(): v for k, v in r.getheaders()}, payload)
    conn.close()
    return out


def upload(name, content, account_id=None):
    boundary = uuid.uuid4().hex
    parts = []
    if account_id is not None:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="account_id"\r\n\r\n{account_id}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                 f'Content-Type: application/octet-stream\r\n\r\n'.encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(BASE + "/imports", data=b"".join(parts), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, body.decode("utf-8", "replace")


def tx_count():
    return call("GET", "/transactions?limit=1")[1].get("total")


def funds(m):
    return {f["key"]: f for f in call("GET", f"/funds/summary?month={m}")[1]["funds"]}


def detail(body):
    return str(body.get("detail") if isinstance(body, dict) else body)[:150]


# A 1x1 transparent PNG: the smallest honest picture for a test pack.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
CLIP = b"\x1a\x45\xdf\xa3" + bytes(range(256)) * 8  # 2052 bytes; not a real video, only served


def make_pack(folder, manifest, files):
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name, content in files.items():
        (folder / name).write_bytes(content)


# ---------------------------------------------------------------- set-up
root = Path(tempfile.mkdtemp(prefix="bubu-e2e-"))
data1, data2 = root / "data1", root / "data2"
mascots_dir, content_dir = root / "mascots", root / "content"
shutil.copytree(REPO / "mascots" / "bubu", mascots_dir / "bubu")
make_pack(mascots_dir / "uji",
          {"name": "Uji", "author": "e2e", "assets": {"senang": "senang.png", "sedih": "sedih.png", "marah": "marah.png"},
           "animations": {"makan": "makan.webm", "avatar": "makan.webm"}},
          {"senang.png": PNG, "sedih.png": PNG, "marah.png": PNG, "makan.webm": CLIP, "rahasia.png": PNG})
make_pack(mascots_dir / "rusak", {"name": "Rusak", "assets": {"senang": "senang.png"}}, {"senang.png": PNG})
content_dir.mkdir()
print("scratch folder:", root)

server = Server(data1, root / "server1.log", BUBU_MASCOTS_DIR=mascots_dir).start()
try:
    _, dash = call("GET", "/dashboard")
    today = dt.date.fromisoformat(dash["today"])
    month = today.strftime("%Y-%m")
    next_first = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)

    def expense(amount, description, category_id=None, **extra):
        body = {"date": today.isoformat(), "type": "pengeluaran", "amount": amount, "description": description, **extra}
        if category_id is not None:
            body["category_id"] = category_id
        return call("POST", "/transactions", body)

    print("\n# P. Accounts: masking of short numbers, rename, delete")
    s, acc = call("POST", "/accounts", {"name": "Rekening Utama", "type": "bank", "masked_number": "1234-5678-9012"})
    check("P1 long number keeps only its last four digits", s == 201 and acc["masked_number"] == "****-****-9012", f"{s} {acc.get('masked_number')}")
    got = {}
    for raw in ("1234", "12", "7"):
        s, a = call("POST", "/accounts", {"name": f"Pendek {raw}", "type": "cash", "masked_number": raw})
        got[raw] = (a.get("masked_number"), a.get("id"))
    check("P2 a number of four digits or fewer never comes back whole",
          [got[k][0] for k in ("1234", "12", "7")] == ["*234", "*2", "*"], str({k: v[0] for k, v in got.items()}))
    s, a = call("PATCH", f"/accounts/{got['1234'][1]}", {"masked_number": "*234"})
    check("P3 sending the stored value back hides no further digit", s == 200 and a["masked_number"] == "*234", f"{s} {a.get('masked_number')}")
    s, a = call("PATCH", f"/accounts/{acc['id']}", {"name": "Tabungan Harian"})
    s2, lst = call("GET", "/accounts")
    check("P4 rename an account", s == 200 and a["name"] == "Tabungan Harian" and "Tabungan Harian" in [x["name"] for x in lst], f"{s}")
    s, a = call("PATCH", f"/accounts/{acc['id']}", {"name": "   "})
    check("P5 an empty name is refused", s == 422, f"{s}")
    s, inc = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan", "amount": 10_000_000,
                                            "description": "Gaji", "category_id": 46, "account_id": acc["id"]})
    s, r = call("DELETE", f"/accounts/{acc['id']}")
    check("P6 an account with transactions cannot be deleted (409, Bahasa Indonesia)",
          s == 409 and "transaksi" in detail(r), f"{s} {detail(r)}")
    s, _ = call("DELETE", f"/accounts/{got['7'][1]}")
    s2, _ = call("GET", f"/accounts/{got['7'][1]}")
    check("P7 an account without transactions is deleted", s == 204 and s2 == 404, f"{s} {s2}")

    print("\n# N. Categories")
    s, hobi = call("POST", "/categories", {"name": "Hobi", "kind": "expense", "fund_key": "biru"})
    check("N1 create an expense category on Uang Biru", s == 201 and hobi["fund_key"] == "biru", f"{s} {detail(hobi)}")
    s, sub = call("POST", "/categories", {"name": "Mancing", "kind": "expense", "parent_id": hobi["id"]})
    check("N2 a subcategory takes the Pos Dana of its parent", s == 201 and sub["fund_key"] == "biru", f"{s} {sub.get('fund_key')}")
    s, r = call("POST", "/categories", {"name": "  hobi ", "kind": "expense", "fund_key": "merah"})
    check("N3 the same name in another case is refused", s == 409, f"{s} {detail(r)}")
    s, r = call("POST", "/categories", {"name": "Umpan", "kind": "expense", "parent_id": sub["id"]})
    check("N4 a third level is refused", s == 422, f"{s} {detail(r)}")
    s, r = call("POST", "/categories", {"name": "Tanpa Pos", "kind": "expense"})
    s2, r2 = call("POST", "/categories", {"name": "Gaji Kedua", "kind": "income", "fund_key": "merah"})
    check("N5 expense needs a Pos Dana; income may not have one", s == 422 and s2 == 422, f"{s} {detail(r)} | {s2} {detail(r2)}")
    s, r = call("PATCH", f"/categories/{hobi['id']}", {"name": "Hobi & Koleksi", "icon": "🎣", "color": "#79afc4"})
    check("N6 edit name, icon, and color", s == 200 and r["name"] == "Hobi & Koleksi" and r["color"] == "#79afc4", f"{s} {detail(r)}")
    s, r = call("PATCH", f"/categories/{hobi['id']}", {"color": "biru"})
    check("N7 a color that is not #rrggbb is refused", s == 422, f"{s}")
    before = funds(month)
    s, tx = expense(150_000, "Joran baru", sub["id"])
    mid = funds(month)
    check("N8 an expense in the new category draws from Uang Biru",
          tx["amount"] == -150_000 and mid["biru"]["used"] - before["biru"]["used"] == 150_000, f"{before['biru']['used']} -> {mid['biru']['used']}")
    s, r = call("PATCH", f"/categories/{hobi['id']}", {"fund_key": "hijau"})
    s2, sub2 = call("GET", f"/categories/{sub['id']}")
    after = funds(month)
    check("N9 moving the category to Uang Hijau moves its subcategory",
          s == 200 and r["fund_key"] == "hijau" and sub2["fund_key"] == "hijau", f"{s} {r.get('fund_key')} {sub2.get('fund_key')}")
    check("N10 ... and this month's expense: Biru used goes back, Hijau used rises by Rp150.000",
          after["biru"]["used"] == before["biru"]["used"] and after["hijau"]["used"] - before["hijau"]["used"] == 150_000,
          f"biru {mid['biru']['used']} -> {after['biru']['used']}, hijau {before['hijau']['used']} -> {after['hijau']['used']}")
    s, r = call("PATCH", f"/categories/{hobi['id']}", {"fund_key": "ungu"})
    check("N11 a Pos Dana that is not in the strategy is refused", s == 422, f"{s} {detail(r)}")
    s, r = call("DELETE", f"/categories/{hobi['id']}")
    s2, r2 = call("DELETE", f"/categories/{sub['id']}")
    check("N12 delete refused: has subcategories / used by a transaction",
          s == 409 and "subkategori" in detail(r) and s2 == 409 and "transaksi" in detail(r2), f"{s} {detail(r)} | {s2} {detail(r2)}")
    cats = {c["name"]: c for c in call("GET", "/categories")[1]}
    s, r = call("DELETE", f"/categories/{cats['Lainnya']['id']}")
    s2, r2 = call("DELETE", f"/categories/{cats['Pemasukan Lainnya']['id']}")
    left = {c["name"] for c in call("GET", "/categories")[1]}
    check("N13 the two fallback categories cannot be deleted",
          s == 409 and s2 == 409 and {"Lainnya", "Pemasukan Lainnya"} <= left, f"{s} {detail(r)} | {s2} {detail(r2)}")
    # C1 (round 2): the fallback is recognised by a recorded id, so a rename changes nothing.
    lain = cats["Lainnya"]
    s, r = call("PATCH", f"/categories/{lain['id']}", {"name": "Serba-serbi"})
    s2, r2 = call("DELETE", f"/categories/{lain['id']}")
    check("N15 a renamed fallback category still cannot be deleted (409 with its new name)",
          s == 200 and s2 == 409 and "Serba-serbi tidak bisa dihapus" in detail(r2), f"rename {s}, delete {s2} {detail(r2)}")
    _, o = expense(1_000, "zzqx tanpa padanan")
    check("N16 a row that matches nothing lands in the renamed fallback, and draws from its Pos Dana",
          o.get("category_id") == lain["id"] and o.get("categorized_by") is None and o.get("fund_id") is not None,
          str((o.get("category_id"), o.get("categorized_by"), o.get("fund_id"))))
    s, other = call("POST", "/categories", {"name": "Lainnya", "kind": "expense", "fund_key": lain["fund_key"]})
    s2, _ = call("DELETE", f"/categories/{other['id']}") if s == 201 else (None, None)
    check("N17 a new category that takes the old name is an ordinary one (created, then deleted)", (s, s2) == (201, 204), f"{s} {s2}")
    s, r = call("PATCH", f"/categories/{lain['id']}", {"parent_id": hobi["id"]})
    check("N18 the fallback cannot be made a subcategory", s == 409 and "subkategori" in detail(r), f"{s} {detail(r)}")
    inc_lain = cats["Pemasukan Lainnya"]
    s, r = call("PATCH", f"/categories/{inc_lain['id']}", {"name": "Rezeki Lain"})
    s2, r2 = call("DELETE", f"/categories/{inc_lain['id']}")
    _, oi = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan", "amount": 1_000, "description": "zzqx masuk"})
    check("N19 the same for money in: renamed, not deletable, still takes an income that matches nothing",
          s == 200 and s2 == 409 and oi.get("category_id") == inc_lain["id"], f"{s} {s2} cat={oi.get('category_id')}")
    call("DELETE", f"/transactions/{o['id']}")
    call("DELETE", f"/transactions/{oi['id']}")
    s, _ = call("PATCH", f"/categories/{lain['id']}", {"name": "Lainnya"})
    s2, _ = call("PATCH", f"/categories/{inc_lain['id']}", {"name": "Pemasukan Lainnya"})
    check("N20 both get their names back", (s, s2) == (200, 200), f"{s} {s2}")
    call("DELETE", f"/transactions/{tx['id']}")
    s, _ = call("DELETE", f"/categories/{sub['id']}")
    s2, _ = call("DELETE", f"/categories/{hobi['id']}")
    s3, _ = call("GET", f"/categories/{hobi['id']}")
    check("N14 delete the subcategory, then the category", (s, s2, s3) == (204, 204, 404), f"{s} {s2} {s3}")

    print("\n# O. Rules")
    s, t1 = expense(22_000, "Makan WARUNG  TEGAL bahari")
    s, t2 = expense(31_000, "warung tegal jaya", 19)  # the user's own choice: Pakaian
    s, rule = call("POST", "/rules", {"pattern": "warung tegal", "category_id": 3, "scope": "keluarga", "priority": 5})
    check("O1 create a rule; it is applied to existing rows", s == 201 and rule.get("applied_count", 0) >= 1, f"{s} applied={rule.get('applied_count')} {detail(rule) if s != 201 else ''}")
    s, a = call("GET", f"/transactions/{t1['id']}")
    s, b = call("GET", f"/transactions/{t2['id']}")
    check("O2 the matching row gets the category (case and spacing ignored); a scope set by hand stays",
          a["category_id"] == 3 and a["categorized_by"] == "rule" and a["scope"] == "pribadi", str((a["category_id"], a["categorized_by"], a["scope"])))
    check("O3 a row the user categorized is left alone", b["category_id"] == 19 and b["categorized_by"] == "user", str((b["category_id"], b["categorized_by"])))
    s, r = call("POST", "/rules", {"pattern": "WARUNG   Tegal", "category_id": 2})
    check("O4 the same pattern again is refused", s == 409, f"{s} {detail(r)}")
    refused = {
        "nested repeat": {"pattern": "(a+)+$", "is_regex": True, "category_id": 3},
        "matches everything": {"pattern": ".*", "is_regex": True, "category_id": 3},
        "broken regex": {"pattern": "(abc", "is_regex": True, "category_id": 3},
        "one character": {"pattern": "a", "category_id": 3},
        "unknown category": {"pattern": "tidak ada", "category_id": 999_999},
        "priority out of range": {"pattern": "prioritas", "category_id": 3, "priority": 5000},
    }
    res = {k: call("POST", "/rules", v) for k, v in refused.items()}
    check("O5 refused rules: runaway regex, match-all, broken regex, 1 character, unknown category, priority 5000",
          all(v[0] == 422 for v in res.values()), str({k: v[0] for k, v in res.items()}))
    print("   messages:", {k: detail(v[1])[:70] for k, v in res.items() if k in ("nested repeat", "matches everything", "broken regex")})
    s, low = call("POST", "/rules", {"pattern": "tegal", "category_id": 2, "priority": -5, "apply_to_existing": False})
    s, lst = call("GET", "/rules")
    check("O6 rules are listed highest priority first", [r["pattern"] for r in lst] == ["warung tegal", "tegal"], str([(r["pattern"], r["priority"]) for r in lst]))
    warteg = f"Tanggal,Keterangan,Jumlah\n{today.day:02d}/{today.month:02d}/{today.year},WARUNG TEGAL PUSAT,-27000\n"
    s, imp = upload("warteg.csv", warteg.encode(), acc["id"])
    s, q = call("GET", "/transactions?search=TEGAL%20PUSAT")
    row = (q.get("items") or [{}])[0]
    check("O7 an imported row follows the higher rule: category and the rule's scope",
          (row.get("category_id"), row.get("categorized_by"), row.get("scope")) == (3, "rule", "keluarga"), str((imp.get("status"), row.get("category_id"), row.get("categorized_by"), row.get("scope"))))
    # C2 (round 2): "Otomatis" on Catat Transaksi. No category in the request, and no
    # categorization run afterwards: the answer itself must carry the category.
    s, t3 = expense(18_000, "Warung Tegal siang")
    check("O7b a record typed in without a category follows the rule at once; the scope of the form stays",
          (t3.get("category_id"), t3.get("categorized_by"), t3.get("scope")) == (3, "rule", "pribadi"),
          str((t3.get("category_id"), t3.get("categorized_by"), t3.get("scope"))))
    names = {c["id"]: c["name"] for c in call("GET", "/categories")[1]}
    before = funds(month)
    s, t4 = expense(5_000, "Bayar parkir mal")
    s, t5 = expense(7_000, "qqzz wxyv")
    after = funds(month)
    check("O7c without a rule: a built-in keyword decides, and what matches nothing is parked in Lainnya",
          (names.get(t4.get("category_id")), t4.get("categorized_by")) == ("Parkir & Tol", "rule")
          and (names.get(t5.get("category_id")), t5.get("categorized_by")) == ("Lainnya", None),
          str((names.get(t4.get("category_id")), t4.get("categorized_by"), names.get(t5.get("category_id")), t5.get("categorized_by"))))
    check("O7d the ledger followed at once: both draw from Uang Merah",
          t4.get("fund_id") is not None and t4.get("fund_id") == t5.get("fund_id") and after["merah"]["used"] - before["merah"]["used"] == 12_000,
          f"fund {t4.get('fund_id')} {t5.get('fund_id')}, merah used {before['merah']['used']} -> {after['merah']['used']}")
    s, t6 = call("POST", "/transactions", {"date": today.isoformat(), "type": "setoran", "amount": 1_000, "description": "Bayar parkir", "fund_key": "biru"})
    check("O7e a deposit is not categorized (only income and expense are)", s == 201 and t6.get("category_id") is None, f"{s} {t6.get('category_id')}")
    for t in (t4, t5, t6):
        call("DELETE", f"/transactions/{t['id']}")
    s, r = call("PATCH", f"/rules/{rule['id']}", {"priority": 9})
    s2, r2 = call("PUT", f"/rules/{rule['id']}", {"pattern": "warteg", "category_id": 3})
    print(f"   note: a rule cannot be edited through the API (PATCH {s}, PUT {s2}); it is deleted and made again")
    s, tmpcat = call("POST", "/categories", {"name": "Uji Aturan", "kind": "expense", "fund_key": "merah"})
    s, r3 = call("POST", "/rules", {"pattern": "uji aturan", "category_id": tmpcat["id"], "apply_to_existing": False})
    s, r = call("DELETE", f"/categories/{tmpcat['id']}")
    check("O8 a category used by a rule cannot be deleted", s == 409 and "aturan" in detail(r), f"{s} {detail(r)}")
    s, _ = call("DELETE", f"/rules/{r3['id']}")
    s2, _ = call("DELETE", f"/categories/{tmpcat['id']}")
    s3, _ = call("DELETE", f"/rules/{rule['id']}")
    s4, _ = call("DELETE", f"/rules/{rule['id']}")
    s5, a = call("GET", f"/transactions/{t1['id']}")
    check("O9 delete rules (204, then 404); the category goes once its rule is gone; rows keep their category",
          (s, s2, s3, s4) == (204, 204, 204, 404) and a["category_id"] == 3, f"{s} {s2} {s3} {s4} cat={a['category_id']}")
    call("DELETE", f"/rules/{low['id']}")

    print("\n# Q. Id bounds")
    over = INT_MAX + 1
    paths = [("GET", f"/transactions/{over}"), ("GET", "/accounts/0"), ("DELETE", "/rules/99999999999999999999"),
             ("GET", f"/categories/{over}"), ("GET", f"/life-plans/{over}"), ("GET", f"/imports/{over}"),
             ("GET", "/transactions/-1"), ("DELETE", f"/income-reminders/{over}")]
    res = [(m, p, call(m, p)[0]) for m, p in paths]
    check("Q1 an id outside 1..2.147.483.647 in a URL is a 422", all(r[2] == 422 for r in res), str([(r[1], r[2]) for r in res if r[2] != 422]))
    res = [(p, call("GET", p)[0]) for p in (f"/transactions/{INT_MAX}", f"/accounts/{INT_MAX}", f"/life-plans/{INT_MAX}")]
    check("Q2 the largest valid id is a plain 404", all(r[1] == 404 for r in res), str(res))
    bodies = [("/transactions", {"date": today.isoformat(), "type": "pengeluaran", "amount": 1000, "category_id": over}),
              ("/transactions", {"date": today.isoformat(), "type": "pengeluaran", "amount": 1000, "account_id": 10**20}),
              ("/rules", {"pattern": "batas", "category_id": over}),
              ("/mood/celebrations/seen", {"plan_id": over, "percent": 25})]
    res = [(p, call("POST", p, b)[0]) for p, b in bodies]
    check("Q3 such an id in a request body is a 422, never a 500", all(r[1] == 422 for r in res), str(res))
    res = [(p, call("GET", p)[0]) for p in (f"/transactions?account_id={over}", f"/transactions?category_id={over}",
                                             "/transactions?limit=999999999999", "/funds/summary?month=2026-13", "/dashboard?month=99999-01")]
    check("Q4 out-of-range query values are never a 500", all(r[1] < 500 for r in res), str(res))

    print("\n# R. Host and Origin checks")
    s, h, b = req("GET", "/api/health", host="evil.example")
    s2, _, _ = req("GET", "/", host="evil.example:8799")
    check("R1 a foreign Host gets 400 with a message (API and shell)", s == 400 and s2 == 400 and "BUBU_ALLOWED_HOSTS" in b.decode(), f"{s} {s2} {b[:90]!r}")
    ok = [req("GET", "/api/health", host=x)[0] for x in ("localhost:8799", "127.0.0.1:8799", "[::1]:8799", "LOCALHOST")]
    check("R2 localhost, 127.0.0.1 and [::1] are served", ok == [200] * 4, str(ok))
    s, _, _ = req("GET", "/api/backup", host="127.0.0.1.evil.example")
    check("R3 a look-alike name cannot fetch the backup", s == 400, f"{s}")
    n0 = tx_count()
    body = {"date": today.isoformat(), "type": "pengeluaran", "amount": 5000, "description": "Dari situs lain"}
    s, _, b = req("POST", "/api/transactions", {"Origin": "http://evil.example"}, body)
    s2, _, _ = req("DELETE", f"/api/transactions/{t3['id']}", {"Origin": "null"})
    check("R4 a write with a foreign Origin gets 403 and changes nothing", s == 403 and s2 == 403 and tx_count() == n0, f"{s} {s2} {b[:70]!r} rows {n0}->{tx_count()}")
    s, _, _ = req("GET", "/api/health", {"Origin": "http://evil.example"})
    s2, _, _ = req("POST", "/api/checkins", {"Origin": f"http://localhost:{PORT}"}, {"kind": "no_transaction_today"})
    check("R5 a read with a foreign Origin and a write from the app's own Origin pass", s == 200 and s2 == 200, f"{s} {s2}")

    print("\n# S. Shell and static files")
    s, h, b = req("GET", "/")
    s2, h2, b2 = req("GET", "/kategori")
    check("S1 the shell and a client route are sent with Cache-Control: no-cache",
          s == 200 and s2 == 200 and h.get("cache-control") == "no-cache" and h2.get("cache-control") == "no-cache" and b == b2 and b"<div id=\"root\"" in b,
          f"{s} {h.get('cache-control')} | {s2} {h2.get('cache-control')}")
    bundle = b.decode().split('src="', 1)[1].split('"', 1)[0]
    s, h, bb = req("GET", bundle)
    check("S2 the script the shell names is served as JavaScript", s == 200 and "javascript" in h.get("content-type", ""), f"{bundle} {s} {h.get('content-type')} {len(bb)} bytes")
    res = {p: req("GET", p) for p in ("/assets/index-lama123.js", "/logo-lama.png", "/assets/")}
    check("S3 a missing asset is a 404, never the shell", all(v[0] == 404 and b"<html" not in v[2] for v in res.values()), str({k: v[0] for k, v in res.items()}))
    s, h, b = req("GET", "/api/tidak-ada")
    s2, _, _ = req("HEAD", "/")
    s3, _, _ = req("GET", "/api/docs")
    check("S4 unknown API path is a JSON 404; HEAD / works; no Swagger page", s == 404 and "json" in h.get("content-type", "") and s2 == 200 and s3 == 404, f"{s} {s2} {s3}")
    s, h, b = req("GET", "/..%2f..%2fpyproject.toml")
    check("S5 path traversal out of the build folder is refused", s == 404 or b"<div id=\"root\"" in b, f"{s}")

    print("\n# U. Allocation CSV export")
    s, raw = call("GET", f"/allocations/export?month={month}", raw=True)
    text = raw.decode("utf-8-sig")
    parts = text.strip("\n").split("\n\n")
    head1 = parts[0].splitlines()[0] if parts else ""
    head2 = parts[1].splitlines()[0] if len(parts) > 1 else ""
    check("U1 two sections with an empty line between them",
          s == 200 and len(parts) == 2 and head1 == "tanggal,deskripsi,pemasukan,kode_pos_dana,pos_dana,alokasi,diubah_manual"
          and head2 == "bulan,kode_pos_dana,pos_dana,saldo_awal,alokasi,terpakai,saldo_akhir", f"{s} {head1!r} | {head2!r}")
    rows1 = [r.split(",") for r in parts[0].splitlines()[1:]]
    rows2 = [r.split(",") for r in parts[1].splitlines()[1:]] if len(parts) > 1 else []
    f = funds(month)
    check("U2 section 1: one line per income per Pos Dana, shares total the income",
          len(rows1) == 4 and sum(int(r[5]) for r in rows1) == 10_000_000 and rows1[0][3] == "emas", str(rows1)[:200])
    check("U3 section 2: one line per Pos Dana, closing balance = opening + allocated - used, same as the app",
          len(rows2) == 4 and all(int(r[6]) == int(r[3]) + int(r[4]) - int(r[5]) == f[r[1]]["remaining"] for r in rows2), str(rows2)[:240])
    s, raw = call("GET", "/allocations/export", raw=True)
    check("U4 export without a month covers every month and is whole rupiah (no decimals)", s == 200 and b"." not in raw.split(b"\n", 1)[1].replace(b"Gaji", b""), f"{s} {len(raw)} bytes")

    print("\n# V. Imports: mixed date order, column cap")
    y = today.year
    mixed = ("Tanggal,Keterangan,Jumlah\n"
             f"13/01/{y},KOPI SUSU,-18000\n"       # can only be day first
             f"01/14/{y},BUKU TULIS,-25000\n"      # can only be month first
             f"05/02/{y},PULSA,-50000\n")
    n0 = tx_count()
    s, imp = upload("tanggal-campur.csv", mixed.encode(), acc["id"])
    check("V1 a file with both date orders waits for the user (nothing imported)",
          s == 201 and imp["status"] == "pending" and imp["needs_mapping"] and tx_count() == n0, f"{s} {imp.get('status')} rows {n0}->{tx_count()}")
    s, pv = call("GET", f"/imports/{imp['id']}/preview")
    check("V2 the preview gives columns, sample rows, and a guess", s == 200 and pv["columns"] == ["Tanggal", "Keterangan", "Jumlah"] and len(pv["rows"]) == 3 and pv["mapping"],
          f"{s} conf={pv.get('confidence')} {str(pv.get('mapping'))[:160]}")
    check("V2b the preview says why the file waits: its dates are written in two orders (C3)", pv.get("mixed_date_order") is True, str(pv.get("mixed_date_order")))
    s, done = call("POST", f"/imports/{imp['id']}/mapping", {"mapping": pv["mapping"], "account_id": acc["id"], "remember": False})
    check("V3 confirming day-first imports the rows that read that way and counts the other as skipped",
          s == 200 and done["status"] == "processed" and done["row_count"] == 2 and done["skipped_count"] == 1 and tx_count() == n0 + 2,
          f"{s} {done.get('status')} rows={done.get('row_count')} skipped={done.get('skipped_count')} {detail(done) if s != 200 else ''}")
    # C3 (round 2): the row left out is reported on this path as on the direct one.
    listed = next((i for i in call("GET", "/imports")[1] if i["id"] == imp["id"]), {})
    check("V3b the answer and the history say why: 1 row with an unreadable date, 0 without an amount",
          (done.get("skipped_date_count"), done.get("skipped_amount_count")) == (1, 0)
          and (listed.get("skipped_count"), listed.get("skipped_date_count")) == (1, 1),
          f"answer {done.get('skipped_date_count')}/{done.get('skipped_amount_count')}, history {listed.get('skipped_count')}/{listed.get('skipped_date_count')}")
    mixed_import_id = imp["id"]
    total = ("Tanggal,Keterangan,Jumlah\n"
             f"03/03/{y},AIR MINUM,-9000\n"
             f"04/03/{y},CATATAN SAJA,\n"
             "Total,,-9000\n")
    s, direct = upload("dengan-total.csv", total.encode(), acc["id"])
    check("V3c the direct path reports the same way: 1 date and 1 amount not read",
          s == 201 and direct.get("status") == "processed"
          and (direct.get("row_count"), direct.get("skipped_count"), direct.get("skipped_date_count"), direct.get("skipped_amount_count")) == (1, 2, 1, 1),
          f"{s} {direct.get('status')} {direct.get('row_count')} {direct.get('skipped_count')} {direct.get('skipped_date_count')} {direct.get('skipped_amount_count')} {direct.get('error')}")
    s, q = call("GET", "/transactions?search=PULSA")
    check("V4 05/02 was read as 5 February", q["items"] and q["items"][0]["date"] == f"{y}-02-05" and q["items"][0]["amount"] == -50_000, str([(i["date"], i["amount"]) for i in q["items"]]))

    def wide(columns):
        head = ["Tanggal", "Keterangan", "Jumlah"] + [f"k{i}" for i in range(columns - 3)]
        row = [f"07/03/{y}", f"LEBAR {columns}", "-12000"] + [""] * (columns - 3)
        return (",".join(head) + "\n" + ",".join(row) + "\n").encode()
    n0 = tx_count()
    s, w = upload("lebar-201.csv", wide(201), acc["id"])
    check("V5 201 columns: refused with a message, nothing imported",
          s in (200, 201) and w["status"] == "failed" and "200 kolom" in str(w.get("error")) and tx_count() == n0, f"{s} {w.get('status')} {w.get('error')}")
    s, w = upload("lebar-200.csv", wide(200), acc["id"])
    check("V6 200 columns: still read", s == 201 and w["status"] in ("processed", "pending") and (w["status"] == "pending" or tx_count() == n0 + 1), f"{s} {w.get('status')} {w.get('error')} rows {n0}->{tx_count()}")
    names = sorted(p.name.split("_", 1)[-1] for p in (data1 / "failed").iterdir())
    check("V7 the refused file is kept under failed/", "lebar-201.csv" in names, str(names))

    print("\n# W. Scheduled strategy change")
    s, act0 = call("GET", "/strategies/active")
    s, sch = call("POST", "/strategies", {"template_key": "sederhana", "effective_from": next_first.isoformat()})
    s2, act = call("GET", "/strategies/active")
    waiting = (act.get("scheduled") or {})
    check("W1 a change for next month waits; the strategy in force stays",
          s == 201 and waiting.get("effective_from") == next_first.isoformat() and [x["percent"] for x in act["funds"]] == [1000, 6000, 2000, 1000] and act["id"] == act0["id"],
          f"{s} scheduled={str(waiting)[:140]}")
    s, inc2 = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan", "amount": 1_000_000, "description": "Proyek", "category_id": 49})
    s, al = call("GET", f"/transactions/{inc2['id']}/allocation")
    check("W2 an income today still splits 10/60/20/10", {a["fund_key"]: a["amount"] for a in al["allocations"]} == {"emas": 100_000, "merah": 600_000, "biru": 200_000, "hijau": 100_000}, str(al.get("allocations"))[:160])
    s, _ = call("POST", "/strategies", {"template_key": "kejar_tabungan", "effective_from": next_first.isoformat()})
    s2, act = call("GET", "/strategies/active")
    s3, versions = call("GET", "/strategies")
    check("W3 a second schedule replaces the first; no version is added", s == 201 and str(act["scheduled"]).count("effective_from") == 1 and len(versions) == 1, f"{s} versions={len(versions)} {str(act['scheduled'])[:120]}")
    s, r = call("DELETE", "/strategies/scheduled")
    s2, act = call("GET", "/strategies/active")
    s3, r3 = call("DELETE", "/strategies/scheduled")
    check("W4 cancel the schedule", s in (200, 204) and act.get("scheduled") is None, f"{s} then again {s3}")
    s, r = call("POST", "/strategies", {"template_key": "sederhana", "effective_from": (today.replace(day=1) + dt.timedelta(days=14)).isoformat()})
    check("W5 effective_from that is not the first of a month is refused", s == 422, f"{s} {detail(r)}")

    print("\n# X. Character packs")
    s, m = call("GET", "/mascots")
    packs = {p["id"]: p for p in m["packs"]}
    want = ["senang", "sedih", "marah", "peduli", "waspada", "santai", "hero", "avatar", "makan", "catat", "rencana", "impor", "tips", "kosong", "galat", "tidur"]
    check("X1 two packs listed, the broken one (one mood picture only) is not; bubu is active",
          s == 200 and set(packs) == {"bubu", "uji"} and m["active"] == "bubu", f"{s} {sorted(packs)} active={m.get('active')}")
    check("X2 every pack reports the 16 slots in catalog order", all([x["key"] for x in p["slots"]] == want for p in packs.values()), str({k: len(p["slots"]) for k, p in packs.items()}))
    bs = {x["key"]: x for x in packs["bubu"]["slots"]}
    us = {x["key"]: x for x in packs["uji"]["slots"]}
    check("X3 fallbacks chain (impor -> waspada -> sedih; tips, kosong, galat, tidur -> santai); moods have none; avatar is not animated",
          bs["impor"]["fallback"] == "waspada" and bs["waspada"]["fallback"] == "sedih" and all(bs[k]["fallback"] == "santai" for k in ("tips", "kosong", "galat", "tidur"))
          and all(bs[k]["fallback"] is None for k in ("senang", "sedih", "marah")) and bs["avatar"]["animated"] is False and all(v["animated"] for k, v in bs.items() if k != "avatar"),
          str({k: v["fallback"] for k, v in bs.items()}))
    check("X4 bubu: 8 own pictures; the other slots show their fallback's picture",
          sum(v["has_image"] for v in bs.values()) == 8 and bs["impor"]["source"] == "waspada" and bs["tidur"]["source"] == "santai" and bs["makan"]["source"] == "senang"
          and packs["bubu"]["assets"]["impor"] == packs["bubu"]["assets"]["waspada"] and packs["bubu"]["animations"] == {},
          str({k: v["source"] for k, v in bs.items()}))
    check("X5 test pack: every optional slot falls back to a mood; impor ends at sedih",
          us["impor"]["source"] == "sedih" and us["hero"]["source"] == "senang" and len(packs["uji"]["assets"]) == 16, str({k: v["source"] for k, v in us.items()}))
    anim = packs["uji"]["animations"]
    check("X6 the declared animation plays in its own slot only (poster: the senang picture); the one declared for avatar is ignored",
          us["makan"]["has_animation"] and us["makan"]["source"] == "senang" and not us["makan"]["has_image"] and list(anim) == ["makan"]
          and packs["uji"]["assets"]["makan"].endswith("/senang.png"), f"animations={anim} makan={us['makan']}")
    clip_url = anim.get("makan", "/api/mascots/uji/assets/makan.webm")
    s, h, b = req("GET", clip_url)
    check("X7 the clip is served as video/webm with nosniff", s == 200 and h.get("content-type") == "video/webm" and h.get("x-content-type-options") == "nosniff" and b == CLIP, f"{s} {h.get('content-type')} {len(b)} bytes")
    s, h, b = req("GET", clip_url, {"Range": "bytes=0-99"})
    s2, h2, b2 = req("GET", clip_url, {"Range": "bytes=2000-"})
    check("X8 a Range request gets 206 and exactly the part asked for",
          s == 206 and h.get("content-range") == f"bytes 0-99/{len(CLIP)}" and b == CLIP[:100] and s2 == 206 and b2 == CLIP[2000:], f"{s} {h.get('content-range')} {len(b)} | {s2} {h2.get('content-range')} {len(b2)}")
    res = {p: req("GET", "/api/mascots/" + p)[0] for p in ("uji/assets/rahasia.png", "uji/assets/manifest.json", "bubu/assets/manifest.json",
                                                             "tidak-ada/assets/senang.png", "rusak/assets/senang.png", "uji/assets/..%2Fbubu%2Fbubu-senang.webp")}
    check("X9 a file no manifest declares is a 404 (also the manifest, an unknown pack, a broken pack, a path out of the pack)", all(v == 404 for v in res.values()), str(res))
    s, st = call("PUT", "/settings", {"mascot_pack": "uji"})
    s2, m2 = call("GET", "/mascots")
    s3, mood = call("GET", "/mood")
    check("X10 switching the pack through settings", s == 200 and st["mascot_pack"] == "uji" and m2["active"] == "uji" and "/mascots/uji/" in str(mood["mascot"]),
          f"{s} active={m2.get('active')} mascot={str(mood.get('mascot'))[:150]}")
    s, r = call("PUT", "/settings", {"mascot_pack": "rusak"})
    s2, st = call("PUT", "/settings", {"mascot_pack": "bubu"})
    check("X11 a broken pack cannot be chosen; back to bubu", s == 422 and s2 == 200 and call("GET", "/mascots")[1]["active"] == "bubu", f"{s} {detail(r)} | {s2}")

    print("\n# Z1. Add-on catalog, shipped file")
    s, addons = call("GET", "/addons")
    by = {a["key"]: a for a in addons}
    check("Z1 seven entries in catalog order", s == 200 and [a["key"] for a in addons] == ["karakter", "toko_karakter", "cloud", "tabungan", "deposito", "asuransi", "konsultasi"], str([a["key"] for a in addons]))
    check("Z2 only 'karakter' is available (route /karakter); the other six are 'soon' with no URL and no partner",
          by["karakter"]["status"] == "available" and by["karakter"]["route"] == "/karakter"
          and all(a["status"] == "soon" and a["url"] == "" and a["partner"] == "" and a["route"] is None for k, a in by.items() if k != "karakter"),
          str({k: a["status"] for k, a in by.items()}))
    check("Z3 groups: karakter x2, data, produk x3, konsultasi", [a["group"] for a in addons] == ["karakter", "karakter", "data", "produk", "produk", "produk", "konsultasi"], str([a["group"] for a in addons]))
    s, links = call("GET", "/tips/links")
    check("Z4 Tips Keuangan links stay hidden while the shipped URLs are empty", s == 200 and links == [], str(links))

    print("\n# T. Access log")
    secret = "RAHASIA-" + uuid.uuid4().hex[:8]
    call("GET", f"/transactions?search={secret}&month={month}")
    req("GET", f"/kategori?catatan={secret}")
    time.sleep(1.0)
    log = server.log_text()
    lines = [x for x in log.splitlines() if "HTTP/1.1" in x]
    check("T1 the access log has the request lines but never a query string",
          len(lines) > 100 and secret not in log and not any("?" in x for x in lines) and any('"GET /api/transactions HTTP/1.1" 200' in x for x in lines),
          f"{len(lines)} request lines, {sum('?' in x for x in lines)} with '?'")
    leaked = [w for w in ("warung tegal", "WARUNG", "Joran", "KOPI SUSU", "tanggal-campur", "dengan-total", "AIR MINUM", "lebar-201", "Tabungan Harian") if w.lower() in log.lower()]
    check("T2 the log holds no description, file name, or account name", not leaked, str(leaked))
    check("T3 no traceback or ERROR line so far", "Traceback" not in log and " ERROR " not in log, str([x for x in log.splitlines() if "ERROR" in x][:3]))

    wanted = f"import {mixed_import_id}: processed, 2 new, 0 duplicate, 1 skipped, 0 far ahead"
    check("T5 the log line of the confirmed import carries the counts, the skipped row among them (C3)", wanted in log,
          str([x.split("imports: ", 1)[-1] for x in log.splitlines() if f"import {mixed_import_id}:" in x]))

    print("\n# AA. What round 2 fixed besides N15, O7b, and V3 (C4, C5, C8, C10)")
    s, st = call("GET", "/settings")
    check("AA1 Pengaturan reports the port this instance was started with (--port 8799, C4)", s == 200 and st.get("port") == PORT, f"{s} port={st.get('port')}")
    doctor = subprocess.run([sys.executable, "-c", "from bububook.cli import app; app()", "doctor"], cwd=str(REPO),
                            env=dict(os.environ, BUBU_DATA_DIR=str(data1), BUBU_AI_PROVIDER="none", PYTHONIOENCODING="utf-8"),
                            capture_output=True, text=True, encoding="utf-8", timeout=120)
    port_line = next((x for x in doctor.stdout.splitlines() if "Port" in x), "")
    check("AA2 doctor cannot see a running app and says so: it names the port a plain start would use (C4)",
          "Port bawaan untuk `bububook start`" in port_line and "--port" in port_line, port_line)
    s, d = call("GET", f"/dashboard?month={month}")
    s2, page = call("GET", f"/transactions?month={month}&limit=500")
    spent = [i for i in page["items"] if i["type"] == "pengeluaran"]
    check("AA3 the dashboard counts the expenses of the month apart from all its rows (C5)",
          d["totals"]["expense_count"] == len(spent) and d["totals"]["transaction_count"] == page["total"] and len(spent) < page["total"],
          f"expense_count {d['totals']['expense_count']} / {len(spent)}, transaction_count {d['totals']['transaction_count']} / {page['total']}")
    s, versions = call("GET", "/strategies")
    first = versions[-1]
    check("AA4 the version that was there from the start is marked, and its stored date is untouched (C10)",
          first.get("since_start") is True and first["effective_from"] == "2000-01-01" and sum(1 for v in versions if v.get("since_start")) == 1,
          str([(v["effective_from"], v.get("since_start")) for v in versions]))
    f = funds(month)
    rounded = [(k, v["used"], v["carry_in"] + v["allocated"], v["percent_used"]) for k, v in f.items()
               if v["percent_used"] is not None and v["carry_in"] + v["allocated"] > 0]
    check("AA5 percent_used is rounded half up to a basis point, not cut (C8)",
          bool(rounded) and all(pu == (2 * used * 10_000 + avail) // (2 * avail) for _, used, avail, pu in rounded), str(rounded))

    print("\n# Y. Backup and restore (README: Memulihkan di laptop)")
    n_backup = tx_count()
    f_backup = funds(month)
    s, h, raw = req("GET", "/api/backup")
    backup = root / "bububook-cadangan.db"
    backup.write_bytes(raw)
    con = sqlite3.connect(backup)
    n_in_file = con.execute("select count(*) from transactions").fetchone()[0]
    integrity = con.execute("pragma integrity_check").fetchone()[0]
    con.close()
    check("Y1 the backup is one whole SQLite file, offered as bububook-cadangan-<date>.db",
          s == 200 and raw[:15] == b"SQLite format 3" and integrity == "ok" and n_in_file == n_backup and f"bububook-cadangan-{today.isoformat()}" in h.get("content-disposition", ""),
          f"{s} {len(raw)} bytes integrity={integrity} rows={n_in_file} {h.get('content-disposition')}")
    left = [p.name for p in (data1 / "pending").iterdir() if p.suffix == ".db" or "cadangan" in p.name or "backup" in p.name]
    check("Y2 the staging copy is gone from data/pending after sending", not left, str(left))
    s, _, _ = req("POST", "/api/backup")
    check("Y3 backup answers GET only", s == 405, f"{s}")
    s, late = expense(99_000, "Dicatat setelah cadangan", 4)
    call("PUT", "/settings", {"mood": {"sedih_days": 2, "marah_days": 5}})
    n_late = tx_count()
    free = server.stop()                                   # step 1: stop
    check("Y4 the instance stops and the port is free", free and not port_open(), "")
    shutil.copyfile(backup, data1 / "bububook.db")         # step 2: copy over the old database
    removed = []
    for tail in ("-journal", "-wal", "-shm"):              # step 3: remove leftovers
        p = data1 / ("bububook.db" + tail)
        if p.exists():
            removed.append(p.name)
            p.unlink()
    print("   leftover files removed:", removed or "none")
    server.start()                                         # step 4: start again
    s, st = call("GET", "/settings")
    s2, gone = call("GET", f"/transactions/{late['id']}")
    check("Y5 after the restore the book is as it was at the backup",
          tx_count() == n_backup == n_late - 1 and s2 == 404 and st["mood"]["sedih_days"] == 3, f"rows {n_late} -> {tx_count()} (backup {n_backup}), late row {s2}, sedih_days={st['mood']['sedih_days']}")
    f2 = funds(month)
    check("Y6 Pos Dana figures are the same as at the backup",
          all(f2[k][x] == f_backup[k][x] for k in f_backup for x in ("allocated", "used", "remaining")), str({k: (f_backup[k]["remaining"], f2[k]["remaining"]) for k in f_backup}))
    s, t = expense(7_000, "Parkir setelah pulih", 9)
    check("Y7 the restored book takes new records", s == 201 and tx_count() == n_backup + 1, f"{s}")
    s, t = expense(3_000, "qqzz setelah pulih")
    back = {c["id"]: c["name"] for c in call("GET", "/categories")[1]}
    check("Y8 after a restart the fallback is still known: an unmatched record goes to Lainnya (C1, C2)",
          s == 201 and back.get(t.get("category_id")) == "Lainnya", f"{s} {back.get(t.get('category_id'))}")
finally:
    stopped1 = server.stop()

# ---------------------------------------------------------------- instance 2
data2.mkdir()
shutil.copyfile(root / "bububook-cadangan.db", data2 / "bububook.db") if (root / "bububook-cadangan.db").exists() else None
server = Server(data2, root / "server2.log", BUBU_CONTENT_DIR=content_dir, BUBU_ALLOWED_HOSTS="buku.test").start()
try:
    print("\n# Y'. Restore into a new, empty data folder")
    s, lst = call("GET", "/accounts")
    check("Y8 a new folder that holds only the backup opens with the same book", s == 200 and "Tabungan Harian" in [a["name"] for a in lst] and tx_count() == n_backup, f"{s} rows={tx_count()}")
    check("Y9 the missing folders (inbox, pending, processed, failed) are made again", all((data2 / d).is_dir() for d in ("inbox", "pending", "processed", "failed")), str(sorted(p.name for p in data2.iterdir())))

    print("\n# Z2. Add-on catalog from a temp BUBU_CONTENT_DIR")
    path = content_dir / "addons.json"
    s, a = call("GET", "/addons")
    s2, t = call("GET", "/tips/links")
    check("Z5 missing file: an empty list, not an error (Tips too)", s == 200 and a == [] and s2 == 200 and t == [], f"{s} {a} | {s2} {t}")
    path.write_text('[{"key": "karakter"}, {"key": "konsultasi", "url": ', encoding="utf-8")
    s, a = call("GET", "/addons")
    check("Z6 broken JSON: an empty list, not an error", s == 200 and a == [], f"{s} {str(a)[:80]}")
    path.write_text(json.dumps({"key": "karakter"}), encoding="utf-8")
    s, a = call("GET", "/addons")
    check("Z7 JSON that is not a list: an empty list", s == 200 and a == [], f"{s} {str(a)[:80]}")
    path.write_text(json.dumps([
        {"key": "karakter", "url": "https://example.com/abaikan", "partner": "Abaikan"},
        {"key": "konsultasi", "url": " https://example.com/janji-temu ", "partner": "  Contoh   Mitra ", "note": "Catatan uji"},
        {"key": "tabungan", "url": "javascript:alert(1)", "partner": "Jahat", "note": "tetap tampil"},
        {"key": "deposito", "url": "data:text/html,<script>alert(1)</script>", "partner": "Jahat"},
        {"key": "asuransi", "url": "https://", "partner": "Tanpa host"},
        {"key": "cloud", "url": "ftp://example.com/x"},
        {"key": "toko_karakter", "url": "http://example.com/toko"},
        {"key": "toko_karakter", "url": "https://example.com/kedua"},
        {"key": "tidak_dikenal", "url": "https://example.com/x"},
        "bukan objek",
    ]), encoding="utf-8")
    s, a = call("GET", "/addons")
    by = {x["key"]: x for x in a}
    check("Z8 a valid https URL makes the card a link, with its partner and note (spaces tidied)",
          by["konsultasi"] == {"key": "konsultasi", "group": "konsultasi", "status": "link", "route": None, "url": "https://example.com/janji-temu", "partner": "Contoh Mitra", "note": "Catatan uji"},
          str(by.get("konsultasi")))
    check("Z9 javascript:, data:, ftp: and a URL without a host stay 'soon' with no URL and no partner",
          all(by[k]["status"] == "soon" and by[k]["url"] == "" and by[k]["partner"] == "" for k in ("tabungan", "deposito", "asuransi", "cloud")) and by["tabungan"]["note"] == "tetap tampil",
          str({k: (by[k]["status"], by[k]["url"], by[k]["partner"]) for k in ("tabungan", "deposito", "asuransi", "cloud")}))
    check("Z10 'karakter' ignores its URL; an unknown key and a second entry for a key are ignored; order is the catalog's",
          by["karakter"]["status"] == "available" and by["karakter"]["url"] == "" and by["karakter"]["partner"] == "" and by["toko_karakter"]["url"] == "http://example.com/toko"
          and [x["key"] for x in a] == ["karakter", "toko_karakter", "cloud", "tabungan", "deposito", "asuransi", "konsultasi"], str([(x["key"], x["status"]) for x in a]))
    path.write_text(json.dumps([{"key": "cloud", "url": "https://example.com/" + "a" * 600}, {"key": "konsultasi", "url": "https://example.com/ok", "note": "n" * 500}]), encoding="utf-8")
    s, a = call("GET", "/addons")
    by = {x["key"]: x for x in a}
    check("Z11 an overlong URL is not used; an overlong note is cut to 200; a left-out entry hides its card",
          by["cloud"]["status"] == "soon" and len(by["konsultasi"]["note"]) == 200 and set(by) == {"cloud", "konsultasi"}, str({k: (v["status"], len(v["note"])) for k, v in by.items()}))

    print("\n# R'. BUBU_ALLOWED_HOSTS")
    s, _, _ = req("GET", "/api/health", host="buku.test")
    s2, _, _ = req("GET", "/api/health", host="lain.test")
    s3, _, _ = req("POST", "/api/checkins", {"Origin": "https://buku.test"}, {"kind": "no_transaction_today"}, host="buku.test")
    check("R6 a name in BUBU_ALLOWED_HOSTS is served (and may write); another name is not", (s, s2, s3) == (200, 400, 200), f"{s} {s2} {s3}")
    log = server.log_text()
    check("T4 second instance: no traceback, no query string in the log", "Traceback" not in log and not any("?" in x for x in log.splitlines() if "HTTP/1.1" in x), "")
finally:
    stopped2 = server.stop()

check("END both instances stopped and port 8799 is free", stopped1 and stopped2 and not port_open(), "")
if KEEP:
    print("kept:", root)
else:
    shutil.rmtree(root, ignore_errors=True)
summary()
