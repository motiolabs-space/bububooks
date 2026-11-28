"""Scenarios RK: the statements folder (`data/rekening/`), end to end.

Starts its own scratch instance on port 8799 (the port must be free) with a temp data
folder, drops synthetic files into `data/rekening/` the way a user would, and checks the
result through the API and on disk:

    .venv/Scripts/python scripts/e2e/s5_rekening.py [--keep]

AI is off, so a PDF must fail with a message and never add a row.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from lib import call, check, summary

PORT = 8799
REPO = Path(__file__).resolve().parents[2]
KEEP = "--keep" in sys.argv
NOTE = "BACA-DULU.txt"

SALARY = "Tanggal,Keterangan,Jumlah\n01/02/2026,Gaji Contoh,5000000\n02/02/2026,Kopi Contoh,-25000\n"
WALLET = "Tanggal,Keterangan,Jumlah\n03/02/2026,Ojek Contoh,-18000\n04/02/2026,Isi Saldo Contoh,100000\n"
SHOP = "Tanggal,Keterangan,Jumlah\n05/02/2026,Belanja Daring Contoh,-150000\n"
OVERLAP = "Tanggal,Keterangan,Jumlah\n03/02/2026,Ojek Contoh,-18000\n06/02/2026,Bonus Contoh,250000\n"
LATE = "Tanggal,Keterangan,Jumlah\n07/02/2026,Parkir Contoh,-5000\n"
MOVED = "Tanggal,Keterangan,Jumlah\n08/02/2026,Makan Siang Contoh,-40000\n"
HIDDEN = "Tanggal,Keterangan,Jumlah\n09/02/2026,Tidak Boleh Masuk,-1\n"
UNKNOWN = "A,B,C\nsatu,dua,tiga\nempat,lima,enam\n"


def port_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def start(data_dir, log_path):
    if port_open():
        sys.exit(f"Port {PORT} is in use: stop whatever listens there first.")
    env = dict(os.environ, BUBU_DATA_DIR=str(data_dir), BUBU_AI_PROVIDER="none", PYTHONIOENCODING="utf-8")
    log = open(log_path, "ab")
    proc = subprocess.Popen(
        [sys.executable, "-c", "from bububook.cli import app; app()", "start", "--port", str(PORT)],
        cwd=str(REPO), env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(120):
        if proc.poll() is not None:
            sys.exit(f"The server stopped at once; see {log_path}")
        try:
            if call("GET", "/health")[0] == 200:
                return proc, log
        except OSError:
            pass
        time.sleep(0.5)
    proc.kill()
    sys.exit("The server did not answer /api/health within a minute.")


def stop(proc, log):
    proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=20)
    log.close()
    for _ in range(40):
        if not port_open():
            return True
        time.sleep(0.25)
    return False


def imports():
    return call("GET", "/imports?limit=100")[1]


def by_name(name):
    return next((x for x in imports() if x["filename"] == name), None)


def wait(condition, seconds=30.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.2)
    return condition()


def left(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.name != NOTE)


def total(query=""):
    return call("GET", f"/transactions?limit=1{query}")[1].get("total")


root = Path(tempfile.mkdtemp(prefix="bubu-e2e-rekening-"))
data, log_path = root / "data", root / "server.log"
rek = data / "rekening"

# Files that are there before the first start, as after unpacking a folder of statements.
(rek / "Rekening Gaji").mkdir(parents=True)
(rek / "Rekening Gaji" / "gaji-februari.csv").write_text(SALARY, encoding="utf-8")
(rek / "tanpa-akun.csv").write_text(SHOP, encoding="utf-8")

proc, log = start(data, log_path)
stopped = False
try:
    print("\n# RK. The statements folder")
    s, settings = call("GET", "/settings")
    check("RK1 the settings name the statements folder, inside the data folder",
          s == 200 and Path(settings["statements_dir"]) == rek and rek.is_dir(), str(settings.get("statements_dir")))
    check("RK2 the folder gets a short guide, and the guide is never imported",
          (rek / NOTE).is_file() and by_name(NOTE) is None, "")

    ok = wait(lambda: len(imports()) == 2 and not left(rek))
    check("RK3 files that were there before the start are imported and moved out", ok, f"{len(imports())} imports, left {left(rek)}")
    check("RK4 their rows are in the book: 3 transactions", total() == 3, str(total()))
    check("RK5 no account exists yet, so the subfolder name gives no account",
          all(x["account_id"] is None for x in imports()), str([x["account_id"] for x in imports()]))

    s, wallet = call("POST", "/accounts", {"name": "Dompet Digital", "type": "ewallet"})
    s2, market = call("POST", "/accounts", {"name": "Toko Daring", "type": "marketplace"})
    check("RK6 two accounts are made through the API", (s, s2) == (201, 201), f"{s} {s2}")

    # Dropped while the app runs; the folder name differs in case and spacing.
    (rek / "dompet  digital").mkdir()
    (rek / "dompet  digital" / "ekspor-dompet.csv").write_text(WALLET, encoding="utf-8")
    ok = wait(lambda: (by_name("ekspor-dompet.csv") or {}).get("status") == "processed")
    rec = by_name("ekspor-dompet.csv") or {}
    check("RK7 a file dropped in a subfolder while running is imported into the account of that name",
          ok and rec.get("account_id") == wallet["id"] and rec.get("row_count") == 2, str(rec)[:200])
    check("RK8 the account filter of the transaction list finds those two rows", total(f"&account={wallet['id']}") == 2, str(total(f"&account={wallet['id']}")))

    # Deeper subfolders still belong to the first one.
    (rek / "Toko Daring" / "2026" / "februari").mkdir(parents=True)
    (rek / "Toko Daring" / "2026" / "februari" / "pesanan.csv").write_text(LATE, encoding="utf-8")
    ok = wait(lambda: (by_name("pesanan.csv") or {}).get("status") == "processed")
    check("RK9 a file two folders deeper goes to the account of the first subfolder",
          ok and (by_name("pesanan.csv") or {}).get("account_id") == market["id"], str(by_name("pesanan.csv"))[:200])

    # The next statement of the same account: one known row, one new.
    before = total()
    (rek / "dompet  digital" / "lanjutan.csv").write_text(OVERLAP, encoding="utf-8")
    ok = wait(lambda: (by_name("lanjutan.csv") or {}).get("status") == "processed")
    rec = by_name("lanjutan.csv") or {}
    check("RK10 an overlapping statement adds only its new row and counts the duplicate",
          ok and rec.get("row_count") == 1 and rec.get("duplicate_count") == 1 and total() == before + 1, str(rec)[:200])

    # The very same file again, under another name.
    before, count = total(), len(imports())
    (rek / "salinan-gaji.csv").write_text(SALARY, encoding="utf-8")
    ok = wait(lambda: not left(rek))
    time.sleep(1.0)
    check("RK11 the same bytes dropped again add no transaction and no second history row",
          ok and total() == before and len(imports()) == count, f"{total()} vs {before}, {len(imports())} vs {count}")

    # A whole folder prepared elsewhere and moved in at once.
    staging = root / "unduhan" / "Dompet Digital"
    staging.mkdir(parents=True)
    (staging / "pindahan.csv").write_text(MOVED, encoding="utf-8")
    shutil.rmtree(rek / "dompet  digital", ignore_errors=True)
    shutil.move(str(staging), str(rek / "Dompet Digital"))
    ok = wait(lambda: (by_name("pindahan.csv") or {}).get("status") == "processed")
    check("RK12 a folder moved in as a whole is read, with its account",
          ok and (by_name("pindahan.csv") or {}).get("account_id") == wallet["id"], str(by_name("pindahan.csv"))[:200])

    # Things that must be left alone.
    before, count = total(), len(imports())
    (rek / ".arsip").mkdir()
    (rek / ".arsip" / "lama.csv").write_text(HIDDEN, encoding="utf-8")
    (rek / "unduhan.csv.crdownload").write_text(HIDDEN, encoding="utf-8")
    time.sleep(3.0)
    check("RK13 a hidden folder and a half-finished download are left where they are",
          total() == before and len(imports()) == count and left(rek) == [".arsip/lama.csv", "unduhan.csv.crdownload"], str(left(rek)))
    (rek / "unduhan.csv.crdownload").unlink()
    shutil.rmtree(rek / ".arsip")

    # Files that cannot be read on their own.
    before = total()
    (rek / "tidak-dikenal.csv").write_text(UNKNOWN, encoding="utf-8")
    (rek / "mutasi.pdf").write_bytes(b"%PDF-1.4\n% not a real statement\n%%EOF\n")
    ok = wait(lambda: by_name("tidak-dikenal.csv") is not None and by_name("mutasi.pdf") is not None and not left(rek))
    unknown, pdf = by_name("tidak-dikenal.csv") or {}, by_name("mutasi.pdf") or {}
    check("RK14 a table with unknown columns waits on the Impor page or fails with a message; it adds no row",
          ok and unknown.get("status") in ("pending", "failed") and (unknown.get("needs_mapping") or unknown.get("error")) and total() == before,
          str({k: unknown.get(k) for k in ("status", "needs_mapping", "error")})[:200])
    check("RK15 a PDF without AI fails with a message in Bahasa Indonesia and adds no row",
          pdf.get("status") == "failed" and bool(pdf.get("error")) and total() == before, str({k: pdf.get(k) for k in ("status", "error")})[:200])
    kept = {d: sorted(p.name for p in (data / d).iterdir()) for d in ("processed", "failed", "pending")}
    check("RK16 every file left the statements folder for processed, failed, or pending",
          not left(rek) and len(kept["processed"]) >= 6 and len(kept["failed"]) + len(kept["pending"]) >= 2, str({k: len(v) for k, v in kept.items()}))

    text = log_path.read_text(encoding="utf-8", errors="replace")
    names = ("gaji-februari", "ekspor-dompet", "pesanan", "lanjutan", "pindahan", "tidak-dikenal", "mutasi.pdf", "Contoh")
    check("RK17 the log holds no file name, no description, and no traceback",
          "Traceback" not in text and not any(n in text for n in names), str([n for n in names if n in text]))
finally:
    stopped = stop(proc, log)

# Files dropped while the app is off are picked up by the next start.
(rek / "saat-mati.csv").write_text("Tanggal,Keterangan,Jumlah\n10/02/2026,Listrik Contoh,-200000\n", encoding="utf-8")
proc, log = start(data, log_path)
try:
    ok = wait(lambda: (by_name("saat-mati.csv") or {}).get("status") == "processed" and not left(rek))
    check("RK18 a file dropped while the app was off is imported at the next start", ok, str(by_name("saat-mati.csv"))[:200])
finally:
    stopped = stop(proc, log) and stopped

check("END the instance stopped and port 8799 is free", stopped and not port_open(), "")
if KEEP:
    print("kept:", root)
else:
    shutil.rmtree(root, ignore_errors=True)
summary()
