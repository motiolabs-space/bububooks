# BubuBook

BubuBook ("AI Personal Finance") adalah aplikasi keuangan pribadi sumber terbuka
yang dipasang di laptop atau VPS milikmu sendiri. Semua data tetap di komputermu.
Bubu, si kucing abu-abu, menemanimu mencatat setiap hari.

Metode 3 Warna Uang oleh Coach Ferra Trisiana.

> Status: masih dalam pengembangan. Panduan pemasangan lengkap menyusul.

## Menjalankan (pengembangan)

Butuh Python 3.12 atau lebih baru dan Node.js 20 atau lebih baru.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install uv     # Linux/macOS: .venv/bin/python
.venv/Scripts/uv sync
cd frontend && npm install && npm run build && cd ..
.venv/Scripts/bububook start
```

Lalu buka <http://localhost:8787>.

Untuk kontributor: lihat `CLAUDE.md` (konvensi dan perintah) serta `docs/`.
