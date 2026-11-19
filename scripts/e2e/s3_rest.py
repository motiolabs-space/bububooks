"""Scenarios F to M: plans, reminders, import, rules, mood over time, exports, settings, watcher."""
import datetime as dt
import io
import json
import os
import sqlite3
import sys
import time
import urllib.request
import uuid

from lib import BASE, call, check, show, summary

DATA = sys.argv[1]
_, dash = call("GET", "/dashboard")
today = dt.date.fromisoformat(dash["today"])
month = today.strftime("%Y-%m")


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
    s, b = call("GET", "/transactions?limit=1")
    return b.get("total") if isinstance(b, dict) else None


def funds(m):
    s, b = call("GET", f"/funds/summary?month={m}")
    return {f["key"]: f for f in b["funds"]}


print("\n# D'. Real overspend (non-emergency, beyond the allocation)")
s, m0 = call("GET", "/mood")
f0 = funds(month)["hijau"]
s, big = call("POST", "/transactions", {"date": today.isoformat(), "type": "pengeluaran",
                                        "amount": f0["remaining"] + 2_000_000, "description": "Premi asuransi besar",
                                        "category_id": 40})
s, m1 = call("GET", "/mood")
f1 = funds(month)["hijau"]
check("D7 Uang Hijau overspent by Rp2.000.000 shows negative", f1["is_negative"] and f1["remaining"] == -2_000_000, str(f1["remaining"]))
check("D8 non-emergency overspend lowers Disiplin", m1["disiplin"] < m0["disiplin"], f"{m0['disiplin']} -> {m1['disiplin']} mood={m1['mood']}")
print("   reasons:", [r["text"] for r in m1["reasons"]])
s, _ = call("PATCH", f"/transactions/{big['id']}", {"is_emergency": True})
s, m2 = call("GET", "/mood")
check("D9 flagging it Darurat restores Disiplin", m2["disiplin"] == m0["disiplin"], f"{m1['disiplin']} -> {m2['disiplin']}")
call("DELETE", f"/transactions/{big['id']}")

print("\n# F. Life plans")
target_date = (today.replace(day=1) + dt.timedelta(days=370)).replace(day=1)
s, plan = call("POST", "/life-plans", {"name": "Liburan", "target_amount": 12_000_000,
                                       "target_date": target_date.isoformat(), "fund_key": "biru", "priority": 1})
check("F1 create plan", s in (200, 201), f"{s}")
show("plan", s, plan, 700)
s, c = call("POST", f"/life-plans/{plan['id']}/contributions", {"amount": 3_000_000})
check("F2 contribute Rp3.000.000 (Setor ke rencana ini)", s in (200, 201), f"{s}")
show("contribution", s, c, 500)
s, p2 = call("GET", f"/life-plans/{plan['id']}")
show("plan detail", s, p2, 900)
check("F3 saved amount is exactly Rp3.000.000", p2.get("saved_amount") == 3_000_000, str(p2.get("saved_amount")))
s, mood = call("GET", "/mood")
cel = mood.get("celebrations")
check("F4 25% milestone celebration offered", any(x.get("percent") == 25 for x in cel), str(cel)[:200])
if cel:
    call("POST", "/mood/celebrations/seen", {"plan_id": plan["id"], "percent": 25})
    s, mood = call("GET", "/mood")
    check("F5 celebration shown once only", not any(x.get("percent") == 25 for x in mood.get("celebrations")), str(mood.get("celebrations"))[:120])
fb = funds(month)["biru"]
print("   biru after setoran:", {k: fb[k] for k in ("allocated", "used", "remaining")})
s, big_plan = call("POST", "/life-plans", {"name": "Menikah", "target_amount": 900_000_000,
                                           "target_date": target_date.isoformat(), "fund_key": "biru"})
s, lp = call("GET", "/life-plans")
check("F6 warning when plans need more than the fund receives", len(lp.get("fund_warnings", [])) > 0, str(lp.get("fund_warnings"))[:260])
s, bad = call("POST", "/life-plans", {"name": "Salah", "target_amount": -5, "target_date": target_date.isoformat(), "fund_key": "biru"})
check("F7 negative target rejected", 400 <= s < 500, f"{s}")
s, past = call("POST", "/life-plans", {"name": "Lewat", "target_amount": 1_000_000,
                                       "target_date": (today - dt.timedelta(days=40)).isoformat(), "fund_key": "biru"})
show("past-date plan", s, past, 500)

print("\n# G. Income reminders")
s, r = call("POST", "/income-reminders", {"name": "Gaji", "kind": "main", "cadence": "monthly",
                                          "expected_amount": 10_000_000, "next_due": (today - dt.timedelta(days=2)).isoformat()})
check("G1 create reminder due 2 days ago", s in (200, 201), f"{s}")
show("reminder", s, r, 400)
s, d = call("GET", "/dashboard")
rem = d.get("reminders")
show("dashboard.reminders", s, rem, 500)
check("G2 overdue reminder appears on the dashboard", "Gaji" in json.dumps(rem, ensure_ascii=False), "")
s, rec = call("POST", f"/income-reminders/{r['id']}/received")
show("received", s, rec, 400)
nd = (rec or {}).get("next_due") or ((rec or {}).get("reminder") or {}).get("next_due")
check("G3 marking received moves next_due into the future", nd is not None and nd > today.isoformat(), str(nd))

print("\n# H. Import")
csv_text = (
    "Tanggal,Keterangan,Debit,Kredit\n"
    f"01/{today.month:02d}/{today.year},GOJEK PERJALANAN,\"38.500,00\",\n"
    f"02/{today.month:02d}/{today.year},TOKEN LISTRIK PLN,\"450.000,00\",\n"
    f"03/{today.month:02d}/{today.year},TRANSFER MASUK PROYEK,,\"3.500.000,00\"\n"
    f"03/{today.month:02d}/{today.year},INDOMARET BELANJA,\"215.000,00\",\n"
)
n0 = tx_count()
s, imp = upload("mutasi-contoh.csv", csv_text.encode(), 1)
show("import", s, imp, 700)
n1 = tx_count()
check("H1 CSV with Indonesian amounts and debit/credit imports 4 rows", s in (200, 201) and n1 - n0 == 4, f"{s} rows {n0}->{n1}")
s, again = upload("mutasi-contoh.csv", csv_text.encode(), 1)
n2 = tx_count()
show("import again", s, again, 400)
check("H2 same file again adds zero rows", n2 == n1, f"{n1}->{n2}")
overlap = csv_text + f"04/{today.month:02d}/{today.year},PARKIR MALL,\"5.000,00\",\n"
s, ov = upload("mutasi-lanjutan.csv", overlap.encode(), 1)
n3 = tx_count()
check("H3 overlapping period adds only the 1 new row", n3 - n2 == 1, f"{n2}->{n3}")
s, txs = call("GET", f"/transactions?month={month}&search=GOJEK")
items = txs.get("items", [])
show("gojek tx", s, items[:1], 500)
check("H4 imported expense is negative and auto-categorized", bool(items) and items[0]["amount"] == -38_500 and items[0]["category_id"] not in (None, 30),
      str([(i["amount"], i["category_id"], i["categorized_by"]) for i in items]))
s, txs = call("GET", f"/transactions?month={month}&search=PROYEK")
it = [i for i in txs.get("items", []) if i["description"].startswith("TRANSFER MASUK")]
check("H5 imported credit is an income of Rp3.500.000", bool(it) and it[0]["amount"] == 3_500_000 and it[0]["type"] == "pemasukan", str([(i["amount"], i["type"]) for i in it]))
if it:
    s, al = call("GET", f"/transactions/{it[0]['id']}/allocation")
    tot = sum(a["amount"] for a in al.get("allocations", []))
    check("H6 imported income is split into Pos Dana", tot == 3_500_000, str(al.get("allocations"))[:200])

try:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Date", "Description", "Amount"])
    ws.append([dt.datetime(today.year, today.month, 5), "LANGGANAN STREAMING", -54990])
    ws.append([dt.datetime(today.year, today.month, 6), "BENSIN SPBU", -150000])
    buf = io.BytesIO()
    wb.save(buf)
    s, x = upload("mutasi.xlsx", buf.getvalue(), 1)
    n4 = tx_count()
    show("xlsx import", s, x, 400)
    check("H7 XLSX with a single signed amount column imports 2 rows", n4 - n3 == 2, f"{n3}->{n4}")
except ImportError:
    print("   openpyxl not available, XLSX skipped")

weird = "kolom_a;kolom_b;kolom_c\nfoo;bar;baz\n1;2;3\n"
s, w = upload("aneh.csv", weird.encode())
show("unclear file", s, w, 500)
check("H8 unclear file does not crash and is reported clearly", s < 500, f"{s}")
s, pdf = upload("kosong.pdf", b"%PDF-1.4\n%%EOF\n")
show("pdf without AI", s, pdf, 400)
check("H9 PDF with AI off fails with a clear message, no crash", s < 500, f"{s}")
s, hist = call("GET", "/imports")
hl = hist if isinstance(hist, list) else hist.get("items", [])
print("   import history:", [(h.get("filename"), h.get("status"), h.get("row_count")) for h in hl])

print("\n# I. Transactions, filters, rules")
s, a = call("GET", f"/transactions?month={month}&scope=pribadi&limit=200")
s, b = call("GET", f"/transactions?month={month}&limit=200")
check("I1 list and filter by month and scope", a.get("total") is not None and a["total"] <= b["total"], f"{a.get('total')} of {b.get('total')}")
s, q = call("GET", "/transactions?search=indomaret")
check("I2 search is case-insensitive", q.get("total", 0) >= 1, str(q.get("total")))
indo = q["items"][0]
s, patched = call("PATCH", f"/transactions/{indo['id']}", {"category_id": 2})
show("patch category", s, patched, 700)
check("I3 manual category correction", s == 200, f"{s}")
check("I4 correction offers a rule", "rule" in json.dumps(patched).lower() or "suggest" in json.dumps(patched).lower(), "")
s, rule = call("POST", "/rules", {"pattern": "PARKIR", "category_id": 9, "apply_to_existing": True})
check("I5 create rule and apply to existing", s in (200, 201), f"{s} {str(rule)[:160]}")
s, q = call("GET", "/transactions?search=PARKIR")
check("I6 rule re-categorized the parking row", q["items"] and q["items"][0]["category_id"] == 9, str([(i["category_id"], i["categorized_by"]) for i in q["items"]]))
s, bad = call("POST", "/rules", {"pattern": "(a+)+$", "is_regex": True, "category_id": 9})
check("I7 dangerous regex refused", 400 <= s < 500, f"{s} {str(bad)[:120]}")
s, tmp = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan", "amount": 777_000, "description": "Untuk dihapus"})
s1, _ = call("DELETE", f"/transactions/{tmp['id']}")
s2, gone = call("GET", f"/transactions/{tmp['id']}/allocation")
check("I8 delete income removes it and its allocation", s1 in (200, 204) and s2 == 404, f"{s1} {s2}")
s, tr = call("POST", "/transactions", {"date": today.isoformat(), "type": "transfer", "amount": 500_000, "description": "Pindah ke e-wallet", "category_id": 52, "direction": "out"})
show("transfer", s, tr, 300)
check("I9 transfer accepted", s in (200, 201), f"{s}")

print("\n# J. Mood over time (check-ins moved back in the scratch database)")
db = sqlite3.connect(os.path.join(DATA, "bububook.db"))
print("   checkins:", db.execute("select date, kind from daily_checkins").fetchall())
def shift(days):
    db.execute("delete from daily_checkins")
    db.execute("insert into daily_checkins (date, kind, created_at, updated_at) values (?, 'recorded', datetime('now'), datetime('now'))",
               ((today - dt.timedelta(days=days)).isoformat(),))
    db.commit()
for days, want in [(2, "senang"), (3, "sedih"), (6, "sedih"), (7, "marah"), (30, "marah")]:
    shift(days)
    s, m = call("GET", "/mood")
    check(f"J{days} last record {days} days ago -> {want}", m["mood"] == want, f"mood={m['mood']} kenyang={m['kenyang']} disiplin={m['disiplin']} streak={m['streak']}")
shift(9)
s, m = call("GET", "/mood")
print("   marah message:", m["message"], "| asset:", m["mascot"]["asset_url"])
check("J-a streak is 0 after a gap", m["streak"] == 0, str(m["streak"]))
s, t = call("POST", "/transactions", {"date": today.isoformat(), "type": "pengeluaran", "amount": 12_000, "description": "Parkir", "category_id": 9})
s, m = call("GET", "/mood")
check("J-b one new record lifts Bubu out of marah at once", m["mood"] in ("senang", "sedih") and m["kenyang"] == 100, f"mood={m['mood']} kenyang={m['kenyang']} streak={m['streak']}")
shift(1)
s, ck = call("POST", "/checkins", {"kind": "no_transaction_today"})
show("checkin", s, ck, 300)
s, m = call("GET", "/mood")
check("J-c 'tidak ada transaksi hari ini' keeps the streak going", s == 200 and m["streak"] >= 2, f"streak={m['streak']} checkin={m.get('checkin')}")
db.close()

print("\n# K. Ledger, export, backup, settings, tips")
s, led = call("GET", f"/allocations?month={month}")
check("K1 ledger lists incomes with their split", len(led.get("incomes", [])) >= 3, str(len(led.get("incomes", []))))
s, raw = call("GET", f"/allocations/export?month={month}", raw=True)
text = raw.decode("utf-8-sig", "replace")
print("   csv head:", text.splitlines()[:3])
check("K2 ledger CSV export", s == 200 and "," in text and len(text.splitlines()) > 3, f"{s} {len(text)} bytes")
s, raw = call("GET", "/backup", raw=True)
check("K3 backup download is a SQLite database", s == 200 and raw[:15] == b"SQLite format 3", f"{s} {len(raw)} bytes")
if s == 200:
    p = os.path.join(DATA, "..", "backup-check.db")
    open(p, "wb").write(raw)
    n = sqlite3.connect(p).execute("select count(*) from transactions").fetchone()[0]
    check("K4 backup holds the same transactions", n == tx_count(), f"{n} vs {tx_count()}")
s, st = call("PUT", "/settings", {"mood": {"sedih_days": 2, "marah_days": 5}})
check("K5 change mood thresholds", s == 200 and st["mood"]["sedih_days"] == 2 and st["mood"]["marah_days"] == 5, f"{s} {str(st)[:160]}")
s, st = call("PUT", "/settings", {"mood": {"sedih_days": 9, "marah_days": 5}})
check("K6 sedih threshold above marah threshold rejected", 400 <= s < 500, f"{s} {str(st)[:140]}")
call("PUT", "/settings", {"mood": {"sedih_days": 3, "marah_days": 7}})
s, st = call("PUT", "/settings", {"mascot_pack": "tidak-ada"})
check("K7 unknown mascot pack rejected", 400 <= s < 500, f"{s}")
s, raw = call("GET", "/mascots/bubu/assets/bubu-marah.webp", raw=True)
check("K8 mascot artwork served", s == 200 and raw[:4] == b"RIFF", f"{s} {len(raw)} bytes")
s, raw = call("GET", "/mascots/bubu/assets/..%2F..%2Fpyproject.toml", raw=True)
check("K9 mascot asset path traversal blocked", s in (400, 403, 404), f"{s}")
s, links = call("GET", "/tips/links")
check("K10 tips links hidden while URLs are empty", links == [], str(links))

print("\n# L. Inbox watcher")
n0 = tx_count()
inbox = os.path.join(DATA, "inbox")
os.makedirs(inbox, exist_ok=True)
with open(os.path.join(inbox, "dari-inbox.csv"), "w", encoding="utf-8", newline="") as fh:
    fh.write(f"Tanggal,Keterangan,Jumlah\n10/{today.month:02d}/{today.year},MAKAN SIANG WARUNG,-25000\n")
ok = False
for _ in range(20):
    time.sleep(1.5)
    if tx_count() == n0 + 1:
        ok = True
        break
check("L1 file dropped in data/inbox is imported automatically", ok, f"{n0}->{tx_count()}")
print("   inbox:", os.listdir(inbox), "| processed:", os.listdir(os.path.join(DATA, "processed")) if os.path.isdir(os.path.join(DATA, "processed")) else None,
      "| failed:", os.listdir(os.path.join(DATA, "failed")) if os.path.isdir(os.path.join(DATA, "failed")) else None)

print("\n# M. Dashboard at the end")
s, d = call("GET", f"/dashboard?month={month}")
print("   keys:", list(d.keys()))
print("   totals:", d["totals"])
print("   plans:", json.dumps(d.get("plans"), ensure_ascii=False)[:300])
check("M1 dashboard has mood, funds, plans, reminders, totals", all(k in d for k in ("mood", "funds", "totals")) and d["mood"], "")

summary()
