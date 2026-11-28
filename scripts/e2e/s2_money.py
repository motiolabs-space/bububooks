"""Scenarios A to E: onboarding, salary day, daily expense, emergency, strategy change."""
import datetime as dt

from lib import call, check, show, summary

_, dash = call("GET", "/dashboard")
today = dt.date.fromisoformat(dash["today"])
month = today.strftime("%Y-%m")
first = today.replace(day=1)
prev_month_day = (first - dt.timedelta(days=20))
prev_month = prev_month_day.strftime("%Y-%m")
next_first = (first + dt.timedelta(days=32)).replace(day=1)


def funds(m):
    s, b = call("GET", f"/funds/summary?month={m}")
    return {f["key"]: f for f in b["funds"]}


def shares(tx_id):
    s, b = call("GET", f"/transactions/{tx_id}/allocation")
    return s, b


print("\n# A. Fresh start and onboarding")
s, st = call("GET", "/strategies/active")
keys = [(f["key"], f["percent"]) for f in st["funds"]]
check("A1 default strategy is 3 Warna Uang, Emas first, 10/60/20/10",
      keys == [("emas", 1000), ("merah", 6000), ("biru", 2000), ("hijau", 1000)], str(keys))
s, acc = call("POST", "/accounts", {"name": "Rekening Utama", "type": "bank",
                                    "institution": "Bank Contoh", "masked_number": "1234567890"})
check("A2 create first account", s in (200, 201), f"{s}")
show("account", s, acc)
check("A3 account number is masked to last 4", "7890" in str(acc.get("masked_number")) and "123456" not in str(acc.get("masked_number")), str(acc.get("masked_number")))
acc_id = acc.get("id")

print("\n# B. Salary day")
# an older income first, to test that history stays put later
s, old_inc = call("POST", "/transactions", {"date": prev_month_day.isoformat(), "type": "pemasukan",
                                            "amount": 5_000_000, "description": "Gaji bulan lalu",
                                            "category_id": 46, "account_id": acc_id})
check("B0 back-dated income accepted", s in (200, 201), f"{s} {str(old_inc)[:200]}")
s, inc = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan",
                                        "amount": 10_000_000, "description": "Gaji bulanan",
                                        "category_id": 46, "account_id": acc_id})
check("B1 record income Rp10.000.000", s in (200, 201), f"{s}")
show("income", s, inc, 600)
s, al = shares(inc["id"])
show("allocation", s, al, 600)
rows = al.get("allocations", al) if isinstance(al, dict) else al
got = {r["fund_key"]: r["amount"] for r in rows}
check("B2 split is 1jt / 6jt / 2jt / 1jt",
      got == {"emas": 1_000_000, "merah": 6_000_000, "biru": 2_000_000, "hijau": 1_000_000}, str(got))
check("B3 Emas is listed first in the split", rows[0]["fund_key"] == "emas", rows[0]["fund_key"])

s, odd = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan",
                                        "amount": 9_999_999, "description": "Bonus ganjil", "category_id": 47})
s, al2 = shares(odd["id"])
rows2 = al2.get("allocations", al2) if isinstance(al2, dict) else al2
got2 = {r["fund_key"]: r["amount"] for r in rows2}
check("B4 odd amount: shares total the income exactly", sum(got2.values()) == 9_999_999, str(got2))
check("B5 odd amount: remainder goes to Emas (first fund)",
      got2.get("emas") == 999_999 + (9_999_999 - (999_999 + 5_999_999 + 1_999_999 + 999_999)), str(got2))

s, ov = call("PUT", f"/transactions/{odd['id']}/allocation",
             {"allocations": [{"fund_key": "biru", "amount": 9_999_999}]})
check("B6 override: bonus 100% to Uang Biru accepted", s == 200, f"{s} {str(ov)[:200]}")
s, al3 = shares(odd["id"])
rows3 = al3.get("allocations", al3) if isinstance(al3, dict) else al3
got3 = {r["fund_key"]: r["amount"] for r in rows3 if r["amount"]}
check("B7 override stored", got3 == {"biru": 9_999_999}, str(got3))
s, bad = call("PUT", f"/transactions/{odd['id']}/allocation",
              {"allocations": [{"fund_key": "biru", "amount": 5}]})
check("B8 override that does not total the income is rejected", 400 <= s < 500, f"{s} {str(bad)[:160]}")
s, bad = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan", "amount": 1000.5})
check("B9 non-integer amount rejected", 400 <= s < 500, f"{s}")
s, bad = call("POST", "/transactions", {"date": today.isoformat(), "type": "pengeluaran", "amount": 0})
check("B10 zero amount rejected", 400 <= s < 500, f"{s}")

print("\n# C. Daily expense")
before = funds(month)
s, exp = call("POST", "/transactions", {"date": today.isoformat(), "type": "pengeluaran",
                                        "amount": 48_000, "description": "Kopi pagi", "category_id": 4,
                                        "scope": "pribadi"})
check("C1 record expense", s in (200, 201), f"{s}")
show("expense", s, exp, 500)
check("C2 expense stored as negative integer rupiah", exp.get("amount") == -48_000, str(exp.get("amount")))
after = funds(month)
check("C3 Uang Merah used goes up by Rp48.000", after["merah"]["used"] - before["merah"]["used"] == 48_000,
      f"{before['merah']['used']} -> {after['merah']['used']}")
check("C4 Uang Merah remaining = allocated + carry_in - used",
      after["merah"]["remaining"] == after["merah"]["allocated"] + after["merah"]["carry_in"] - after["merah"]["used"],
      str({k: after["merah"][k] for k in ("allocated", "carry_in", "used", "remaining")}))
s, mood = call("GET", "/mood")
check("C5 mood: recorded today, kenyang 100, streak >= 1",
      mood["recorded_today"] and mood["kenyang"] == 100 and mood["streak"] >= 1,
      str({k: mood[k] for k in ("recorded_today", "kenyang", "streak", "mood")}))
s, d = call("GET", f"/dashboard?month={month}")
check("C6 dashboard totals", d["totals"]["pemasukan"] == 19_999_999 and d["totals"]["pengeluaran"] == 48_000,
      str(d["totals"]))

print("\n# D. Emergency and overspend")
s, m0 = call("GET", "/mood")
merah_left = funds(month)["merah"]["remaining"]  # what Uang Merah still holds before the emergency
s, em = call("POST", "/transactions", {"date": today.isoformat(), "type": "pengeluaran",
                                       "amount": 9_000_000, "description": "Rumah sakit", "category_id": 23,
                                       "is_emergency": True})
check("D1 record Darurat expense", s in (200, 201), f"{s}")
f = funds(month)
s, m1 = call("GET", "/mood")
check("D2 Uang Merah is now negative", f["merah"]["is_negative"] and f["merah"]["remaining"] < 0,
      str(f["merah"]["remaining"]))
check("D3 Darurat overspend does not lower Disiplin", m1["disiplin"] == m0["disiplin"],
      f"{m0['disiplin']} -> {m1['disiplin']}")
check("D4 Bubu shows a supportive message", bool(m1.get("support")), str(m1.get("support"))[:160])
# A Darurat expense is left out of the overspend check, so the non-emergency spending
# alone must pass what Uang Merah held: everything it had left, plus Rp2.000.000.
s, ov2 = call("POST", "/transactions", {"date": today.isoformat(), "type": "pengeluaran",
                                        "amount": merah_left + 2_000_000, "description": "Belanja gadget",
                                        "category_id": 21})
check("D5a non-emergency expense above the Uang Merah balance accepted", s in (200, 201) and merah_left > 0,
      f"{s} amount={merah_left + 2_000_000}")
s, m2 = call("GET", "/mood")
check("D5 non-emergency overspend lowers Disiplin", m2["disiplin"] < m1["disiplin"],
      f"{m1['disiplin']} -> {m2['disiplin']} mood={m2['mood']}")
print("   reasons:", [r["text"] for r in m2["reasons"]])
s, t = call("PATCH", f"/transactions/{ov2['id']}", {"is_emergency": True})
s, m3 = call("GET", "/mood")
check("D6 flagging it Darurat afterwards restores Disiplin", m3["disiplin"] == m1["disiplin"],
      f"{m2['disiplin']} -> {m3['disiplin']}")

print("\n# E. Strategy rules and history")
def fund(key, name, pct):
    return {"key": key, "name": name, "percent": pct}
base = [fund("emas", "Uang Emas", 1000), fund("merah", "Uang Merah", 6000),
        fund("biru", "Uang Biru", 2000), fund("hijau", "Uang Hijau", 1000)]
s, r = call("POST", "/strategies", {"funds": [dict(base[0]), dict(base[1]), dict(base[2]), fund("hijau", "Uang Hijau", 999)]})
check("E1 total 99,99% rejected", 400 <= s < 500, f"{s} {str(r)[:140]}")
s, r = call("POST", "/strategies", {"funds": [dict(base[0]), dict(base[1]), dict(base[2]), fund("hijau", "Uang Hijau", 1001)]})
check("E2 total 100,01% rejected", 400 <= s < 500, f"{s}")
s, r = call("POST", "/strategies", {"funds": [fund("a", "Satu", 10000)]})
check("E3 one fund rejected (min 2)", 400 <= s < 500, f"{s}")
nine = [fund(f"f{i}", f"Dana {i}", 1111) for i in range(8)] + [fund("f8", "Dana 8", 1112)]
s, r = call("POST", "/strategies", {"funds": nine})
check("E4 nine funds rejected (max 8)", 400 <= s < 500, f"{s}")

old_before = funds(prev_month)
cur_before = funds(month)
s, new = call("POST", "/strategies", {"effective_from": first.isoformat(), "funds": [
    fund("emas", "Uang Emas", 1000), fund("merah", "Uang Merah", 5000),
    fund("biru", "Uang Biru", 3000), fund("hijau", "Uang Hijau", 1000)]})
check("E5 save 10/50/30/10 from this month", s in (200, 201), f"{s} {str(new)[:200]}")
s, act = call("GET", "/strategies/active")
check("E6 strategy is labeled modified", act.get("is_modified") is True, str(act.get("is_modified")))
old_after = funds(prev_month)
same = all(old_before[k][x] == old_after[k][x] for k in old_before for x in ("allocated", "used", "remaining"))
check("E7 last month's fund summary is unchanged by the change", same and set(old_before) == set(old_after),
      str({k: (old_before[k]["allocated"], old_after.get(k, {}).get("allocated")) for k in old_before}))
cur_after = funds(month)
print("   this month allocated before:", {k: v["allocated"] for k, v in cur_before.items()})
print("   this month allocated after: ", {k: v["allocated"] for k, v in cur_after.items()})
s, al = shares(inc["id"])
rows = al.get("allocations", al) if isinstance(al, dict) else al
print("   salary split after change:  ", {r["fund_key"]: r["amount"] for r in rows})
s, inc2 = call("POST", "/transactions", {"date": today.isoformat(), "type": "pemasukan",
                                         "amount": 1_000_000, "description": "Proyek sampingan", "category_id": 49})
s, al = shares(inc2["id"])
rows = al.get("allocations", al) if isinstance(al, dict) else al
g = {r["fund_key"]: r["amount"] for r in rows}
check("E8 new income uses the new split 10/50/30/10",
      g == {"emas": 100_000, "merah": 500_000, "biru": 300_000, "hijau": 100_000}, str(g))
s, lst = call("GET", "/strategies")
print("   versions:", [(v["id"], v["effective_from"], v.get("is_modified")) for v in (lst if isinstance(lst, list) else lst.get("items", []))])
s, rs = call("POST", "/strategies/reset", None)
check("E9 reset to 3 Warna Uang", s in (200, 201), f"{s} {str(rs)[:160]}")
s, act = call("GET", "/strategies/active")
check("E10 after reset: not modified, 10/60/20/10",
      act.get("is_modified") is False and [f["percent"] for f in act["funds"]] == [1000, 6000, 2000, 1000],
      str((act.get("is_modified"), [f["percent"] for f in act["funds"]])))
old_final = funds(prev_month)
check("E11 last month still unchanged after reset",
      all(old_before[k]["allocated"] == old_final[k]["allocated"] and old_before[k]["remaining"] == old_final[k]["remaining"] for k in old_before), "")
s, tpl = call("POST", "/strategies", {"template_key": "sederhana", "effective_from": next_first.isoformat()})
check("E12 scheduling a template for next month", s in (200, 201), f"{s} {str(tpl)[:200]}")

summary()
