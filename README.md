<p align="center">
  <img src="mascots/bubu/bubu-hero.webp" alt="Bubu, kucing abu-abu penjaga buku keuangan" width="220">
</p>

# BubuBook

BubuBook ("AI Personal Finance") adalah aplikasi keuangan pribadi sumber terbuka
yang kamu pasang sendiri, di laptop atau di VPS milikmu. Semua data tersimpan di
komputermu sendiri: tidak ada akun, tidak ada server pusat.

- **Catat uang masuk dan keluar**, dengan tangan atau dengan mengimpor mutasi
  (CSV, XLSX, PDF).
- **Setiap pemasukan langsung dibagi ke Pos Dana** sesuai strategi alokasimu.
  Strategi bawaannya 3 Warna Uang (Merah 60%, Biru 20%, Hijau 10%, Emas 10%), dan
  bisa kamu ubah.
- **Rencana Keuangan** (kuliah, menikah, jalan-jalan, dana darurat) dengan target
  tabungan per bulan.
- **Bubu**, si kucing abu-abu, ikut senang kalau kamu rajin mencatat dan disiplin
  dengan rencanamu. Bubu tidak pernah mati dan tidak pernah memarahi.
- **AI bersifat opsional.** Tanpa kunci AI pun semua fitur tetap jalan.

Metode 3 Warna Uang oleh Coach Ferra Trisiana.

> Status: MVP (versi 0.1.0). Belum ada login, jadi BubuBook dipakai satu orang atau
> satu keluarga di mesin sendiri. Baca bagian [Pasang di VPS](#pasang-di-vps-docker)
> sebelum membukanya ke jaringan.

Baru mau memakai, bukan mengembangkan? Buka
[Petunjuk-BubuBook.pdf](Petunjuk-BubuBook.pdf): petunjuk memasang dan memakai
untuk pengguna awam.

## Tentang proyek

### Kenapa BubuBook

Banyak orang berhenti mencatat keuangan bukan karena tidak bisa, tetapi karena
bosan dan merasa dihakimi oleh angkanya sendiri. BubuBook mencoba dua hal:

- **Membuat mencatat jadi kebiasaan yang ringan.** Bubu menanggapi kebiasaan
  mencatat, bukan besar kecilnya uangmu. Kalau lama tidak ada catatan, Bubu
  sedih atau ngambek, dan satu catatan saja sudah membuatnya ceria lagi. Tidak
  ada yang hilang dan tidak ada hukuman.
- **Memberi setiap rupiah tugas.** Begitu pemasukan dicatat, BubuBook langsung
  membaginya ke Pos Dana, sehingga terlihat berapa jatah untuk hidup
  sehari-hari, masa depan, keamanan, dan berbagi, serta berapa yang sudah
  terpakai.

Karena isinya data keuangan, BubuBook dibuat *local-first*: aplikasi berjalan di
mesinmu, datanya satu berkas SQLite di folder `data`, dan tanpa AI ia tidak
pernah menghubungi layanan apa pun.

### Cara kerjanya

1. **Catat atau impor.** Transaksi masuk lewat formulir Catat Transaksi atau
   dari berkas mutasi. Transaksi yang sama tidak pernah tercatat dua kali.
2. **Dikategorikan.** Urutannya: aturan buatanmu, kata kunci bawaan, AI kalau
   diaktifkan, lalu kategori `Lainnya`. Kategori yang kamu betulkan sendiri
   tidak pernah diubah lagi.
3. **Dibagi ke Pos Dana.** Setiap pemasukan dibagi menurut strategi yang berlaku
   pada tanggalnya; setiap pengeluaran diambil dari Pos Dana kategorinya.
   Mengubah strategi tidak mengubah pembagian bulan-bulan yang sudah lewat.
4. **Diringkas.** Beranda menampilkan pemasukan, pengeluaran, sisa, keadaan tiap
   Pos Dana, kemajuan rencana, dan kabar Bubu.

### Halaman di aplikasi

| Menu | Isinya |
|---|---|
| Beranda | Ringkasan bulan ini, Pos Dana, rencana, dan kabar Bubu (Kenyang dan Disiplin). |
| Catat Transaksi | Pengeluaran, pemasukan, setoran ke rencana, dan transfer. |
| Riwayat Transaksi | Mencari, menyaring, dan membetulkan transaksi. |
| Impor | Mengunggah mutasi CSV, XLSX, atau PDF, dan riwayat impor. Berkas di folder `data/rekening` dibaca otomatis. |
| Pendapatan | Pengingat pendapatan utama dan sampingan. |
| Strategi Alokasi | Pos Dana dan persentasenya, dari template atau diatur sendiri. |
| Pencatatan Alokasi | Pembagian tiap pemasukan dan saldo berjalan tiap Pos Dana. |
| Rencana Keuangan | Target tabungan, setoran per bulan, dan kemajuannya. |
| Tips Keuangan | Pintasan ke kanal Coach Ferra Trisiana (diisi pemilik instalasi). |
| Kategori & Aturan | Kategori, Pos Dana tiap kategori, dan aturan pengelompokan. |
| Add-on | Katalog tambahan opsional. |
| Paket Karakter | Mengganti karakter dan melihat di mana saja ia muncul. |
| Pengaturan | Tema, ambang mood Bubu, akun, ekspor, dan cadangan. |

### Teknologi

| Bagian | Yang dipakai |
|---|---|
| Backend | Python 3.12+, FastAPI, SQLAlchemy, Alembic (migrasi), Typer (perintah `bububook`) |
| Basis data | SQLite, satu berkas di `data/bububook.db` |
| Tampilan | React, TypeScript, Vite, Tailwind CSS; semua teks dalam Bahasa Indonesia |
| Menjalankan | Satu proses di port 8787 yang melayani API dan tampilan sekaligus; atau satu kontainer Docker |
| Tes | pytest untuk backend, Vitest untuk tampilan, `scripts/verify.sh` menjalankan semuanya |

Uang selalu disimpan sebagai rupiah bulat dan persentase sebagai basis poin,
tidak pernah sebagai bilangan pecahan.

### Susunan folder

```
backend/bububook/   API, layanan, model, parser mutasi, penyedia AI, perintah CLI
backend/alembic/    migrasi basis data
backend/tests/      tes backend
frontend/src/       halaman, komponen, dan teks tampilan (i18n/id.ts)
content/            tautan Tips Keuangan dan katalog Add-on
mascots/            paket karakter (bawaannya Bubu)
scripts/            verify, pembuat zip rilis, pemeriksaan Docker
docs/               dokumen produk dan teknis
data/               catatanmu sendiri; dibuat saat aplikasi dijalankan, tidak masuk Git
```

### Yang belum ada

- **Login dan banyak pengguna.** Satu instalasi untuk satu orang atau satu
  keluarga, di mesin sendiri.
- **Plugin parser untuk bank tertentu.** Belum ada satu pun; CSV dan XLSX dibaca
  pengimpor umum, PDF butuh AI.
- **Add-on selain ganti karakter.** Karakter tambahan, simpan data di cloud,
  penawaran produk keuangan, dan konsultasi baru berupa kartu "Segera hadir".
- **Animasi karakter.** Format paketnya sudah mendukung, asetnya belum dibuat.
- **Aplikasi ponsel dan sinkronisasi antarperangkat.**
- **Lisensi.** Belum ditentukan; lihat [Lisensi](#lisensi).

## Daftar isi

- [Tentang proyek](#tentang-proyek)
- [Pasang di laptop](#pasang-di-laptop)
- [Pasang di VPS (Docker)](#pasang-di-vps-docker)
- [Konfigurasi (.env)](#konfigurasi-env)
- [AI itu opsional](#ai-itu-opsional)
- [Mengimpor mutasi](#mengimpor-mutasi)
- [Cadangan dan pemulihan](#cadangan-dan-pemulihan)
- [Mengisi Tips Keuangan](#mengisi-tips-keuangan-contentlinksjson)
- [Mengisi Add-on](#mengisi-add-on-contentaddonsjson)
- [Menambah plugin parser](#menambah-plugin-parser)
- [Membuat paket maskot](#membuat-paket-maskot)
- [Untuk kontributor](#untuk-kontributor)
- [Lisensi](#lisensi)

## Pasang di laptop

### Cara mudah (tanpa terminal)

Untuk yang tidak terbiasa dengan terminal. Yang dibutuhkan hanya berkas
`BubuBook-<versi>.zip` dari pengelola BubuBook dan sambungan internet saat
memasang. Node.js dan Git tidak perlu.

**Windows 10 atau 11**

1. Klik kanan berkas zip, pilih **Extract All** (Ekstrak Semua), lalu taruh
   folder `BubuBook` hasilnya di tempat yang tetap, misalnya `Documents`.
2. Buka folder itu dan klik dua kali **`Pasang BubuBook.bat`**. Tunggu sampai
   muncul tulisan "Selesai" (beberapa menit). Kalau Python belum ada di
   komputer, pemasang di Windows mengunduhnya sendiri ke dalam folder itu.
3. Klik dua kali ikon **BubuBook** di Desktop. BubuBook terbuka di peramban.

Untuk menghentikan, tutup jendela hitam kecil berjudul "BubuBook sedang
berjalan", atau klik dua kali `Hentikan BubuBook.bat`. Windows mungkin
menampilkan peringatan keamanan saat berkas `.bat` dari internet dibuka
pertama kali; berkas itu hanya skrip teks dan isinya bisa dibaca dengan Notepad
sebelum dijalankan.

**macOS dan Linux** (butuh Python 3.12 atau lebih baru; belum diuji di macOS)

```bash
bash pasang.sh
bash jalankan.sh
```

Petunjuk memasang dan memakai ada di `Petunjuk-BubuBook.pdf`, dan cara
memperbarui dan menghapus juga ada di `README.txt`, keduanya di dalam folder itu.
Semua catatan tersimpan di folder `data` di dalam folder `BubuBook`; folder itu
tidak pernah disentuh pemasang.

### Cara manual (dari kode sumber)

Yang dibutuhkan:

- **Python 3.12 atau lebih baru.** Diuji dengan Python 3.14 (Windows 11); CI
  memakai Python 3.12.
- **Node.js 22.22.2 atau lebih baru di seri 22, 24.15 atau lebih baru di seri
  24, atau Node.js 26 ke atas** (hanya untuk membangun tampilan). Seri 23 dan 25
  tidak didukung. Diuji dengan Node.js 26; CI dan image Docker memakai seri 24.
- **Git**, untuk mengambil kode.

Tidak ada yang dipasang secara global: semuanya masuk ke folder proyek (`.venv`
dan `frontend/node_modules`).

### Windows (PowerShell)

```powershell
git clone https://github.com/motiolabs-space/bububooks.git
cd bububooks
python -m venv .venv
.venv\Scripts\python -m pip install uv
.venv\Scripts\uv sync --locked
cd frontend
npm ci
npm run build
cd ..
.venv\Scripts\bububook start
```

### macOS dan Linux

```bash
git clone https://github.com/motiolabs-space/bububooks.git
cd bububooks
python3 -m venv .venv
.venv/bin/python -m pip install uv
.venv/bin/uv sync --locked
cd frontend
npm ci
npm run build
cd ..
.venv/bin/bububook start
```

Lalu buka <http://localhost:8787>. Saat pertama dijalankan, BubuBook membuat basis
data di `data/bububook.db`, mengisi kategori dan strategi bawaan, lalu mengajakmu
berkenalan dengan Bubu.

Perintah lain (di Windows ganti `.venv/bin/` dengan `.venv\Scripts\`):

| Perintah | Guna |
|---|---|
| `.venv/bin/bububook start` | Menjalankan aplikasi. Opsi: `--port 9000`, `--host`. |
| `.venv/bin/bububook doctor` | Memeriksa Python, folder data, pengaturan AI, dan tampilan. |
| `.venv/bin/bububook import [PATH]` | Mengimpor satu berkas atau satu folder. Tanpa `PATH`: isi `data/inbox` dan `data/rekening`. |
| `.venv/bin/bububook categorize` | Mengkategorikan ulang transaksi yang belum punya kategori. Opsi: `--all`, `--no-ai`. |

Menghentikan aplikasi: tekan `Ctrl+C` di jendela terminalnya.

### Memperbarui

macOS dan Linux:

```bash
git pull
.venv/bin/uv sync --locked
cd frontend && npm ci && npm run build && cd ..
.venv/bin/bububook start
```

Windows (PowerShell), satu perintah per baris:

```powershell
git pull
.venv\Scripts\uv sync --locked
cd frontend
npm ci
npm run build
cd ..
.venv\Scripts\bububook start
```

Basis data diperbarui otomatis saat aplikasi dimulai. Buat
[cadangan](#cadangan-dan-pemulihan) dulu sebelum memperbarui.

## Pasang di VPS (Docker)

Yang dibutuhkan: Docker dengan plugin Compose (`docker compose version`).

```bash
git clone https://github.com/motiolabs-space/bububooks.git
cd bububooks
cp .env.example .env        # opsional; lihat bagian Konfigurasi
docker compose up -d --build
```

Periksa:

```bash
docker compose ps                              # status "healthy" setelah kira-kira setengah menit
curl http://localhost:8787/api/health
```

Tepat setelah `up`, statusnya masih `health: starting`; tunggu kira-kira setengah
menit. Kalau statusnya `restarting`, BubuBook berhenti saat dimulai dan Docker
terus mencobanya lagi: baca sebabnya dengan `docker compose logs`. Sebab yang
paling sering: `BUBU_AI_PROVIDER` diisi tetapi `BUBU_AI_MODEL` kosong.

Yang terjadi:

- Satu kontainer, satu proses, melayani API dan tampilan di port 8787.
- Proses berjalan sebagai pengguna biasa (`bubu`, bukan root).
- Data (basis data dan berkas impor) ada di volume Docker `bububook_bububook-data`,
  dipasang di `/data`. Data tetap ada saat kontainer dimulai ulang atau diperbarui.
- Port hanya dibuka untuk mesin itu sendiri (`127.0.0.1:8787`).

Perintah sehari-hari:

```bash
docker compose logs -f          # melihat log
docker compose restart          # memulai ulang
docker compose down             # berhenti; data di volume tetap ada
git pull && docker compose up -d --build     # memperbarui
```

Jangan menjalankan `docker compose down -v` kecuali kamu memang ingin menghapus
semua data: opsi `-v` ikut menghapus volumenya.

### Membuka BubuBook dari perangkat lain, dengan aman

**MVP ini belum punya login.** Siapa pun yang bisa menjangkau port 8787 bisa
membaca dan mengubah semua catatan keuanganmu. Karena itu `docker-compose.yml`
hanya membuka port di `127.0.0.1`, dan itu jangan diubah menjadi `0.0.0.0`.
Pilih salah satu cara berikut:

1. **Terowongan SSH** (paling sederhana, tanpa pengaturan tambahan). Dari
   laptopmu:

   ```bash
   ssh -L 8787:127.0.0.1:8787 pengguna@alamat-vps
   ```

   Selama sambungan itu terbuka, buka <http://localhost:8787> di laptop.

2. **Jaringan pribadi atau VPN** (misalnya WireGuard). Port bawaan hanya terbuka
   di `127.0.0.1`, jadi perangkat lain di VPN belum bisa menjangkaunya. Buka
   port itu juga di alamat VPN milik VPS (alamat pribadi seperti `10.8.0.1`,
   **bukan** alamat publik dan **bukan** `0.0.0.0`). Tulis alamatnya di `.env`:

   ```bash
   BUBU_VPN_ADDR=10.8.0.1
   ```

   lalu jalankan BubuBook dengan berkas tambahan `docker-compose.vpn.yml`:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.vpn.yml up -d --build
   ```

   Sekarang perangkat yang tergabung di VPN bisa membuka
   `http://10.8.0.1:8787` (ganti dengan alamat VPN-mu). Yang perlu diingat:

   - VPN harus sudah aktif sebelum kontainer dimulai; kalau alamatnya belum
     ada, Docker gagal membuka port itu.
   - Pakai dua berkas `-f` yang sama untuk setiap perintah `docker compose`
     berikutnya (`logs`, `restart`, `down`, memperbarui).
   - Belum ada login: setiap perangkat di VPN itu bisa membaca dan mengubah
     semua catatan. Pakai hanya di jaringan yang isinya perangkatmu sendiri.
   - Alamat VPN itu otomatis dikenali BubuBook. Kalau kamu membukanya lewat
     nama (misalnya `buku.vpn`), tambahkan nama itu ke `BUBU_ALLOWED_HOSTS`.

3. **Reverse proxy dengan autentikasi** (misalnya Nginx atau Caddy di VPS yang
   sama): proxy meneruskan ke `http://127.0.0.1:8787`, memakai HTTPS, dan
   **wajib** meminta kata sandi (misalnya HTTP Basic Auth) sebelum meneruskan
   permintaan apa pun, termasuk ke `/api`.

   BubuBook hanya menjawab permintaan yang memakai nama yang dikenalnya. Tulis
   nama host publikmu di `.env`, lalu jalankan `docker compose up -d` lagi:

   ```bash
   BUBU_ALLOWED_HOSTS=buku.example.com
   ```

   Tanpa itu, halaman yang dibuka lewat `https://buku.example.com` dijawab
   HTTP 400 ("Alamat ini tidak dikenali BubuBook"). Proxy harus meneruskan
   header `Host` apa adanya (Caddy melakukannya sendiri; di Nginx tambahkan
   `proxy_set_header Host $host;`).

Tutup juga port 8787 di firewall VPS untuk alamat publiknya.

Tanpa Docker (BubuBook dijalankan langsung di VPS dengan `bububook start`),
cara 1 dan 3 sama persis. Untuk cara 2, isi `BUBU_HOST` di `.env` dengan alamat
VPN itu; BubuBook lalu hanya mendengarkan di sana (dan tidak lagi di
`127.0.0.1`).

### Menyesuaikan kontainer

Di `docker-compose.yml` ada tiga baris `volumes` yang dikomentari:

- `./content/links.json:/app/content/links.json:ro` untuk memakai
  [tautan Tips Keuangan](#mengisi-tips-keuangan-contentlinksjson) milikmu tanpa
  membangun ulang image.
- `./content/addons.json:/app/content/addons.json:ro` untuk memakai
  [tautan Add-on](#mengisi-add-on-contentaddonsjson) milikmu.
- `./mascots/nama-paket:/app/mascots/nama-paket:ro` untuk menambah
  [paket maskot](#membuat-paket-maskot). Nama foldernya menjadi id paket.

Hapus tanda `#` di baris yang kamu perlukan, lalu jalankan `docker compose up -d`.

## Konfigurasi (.env)

Salin `.env.example` menjadi `.env` di folder proyek. Semua nilai bersifat
opsional; tanpa berkas `.env` pun BubuBook jalan dengan nilai bawaan.

| Kunci | Bawaan | Arti |
|---|---|---|
| `BUBU_DATA_DIR` | `./data` | Folder data (basis data dan berkas impor). Dengan Docker selalu `/data` di dalam volume. |
| `BUBU_PORT` | `8787` | Port aplikasi. Dengan Docker: port yang dibuka di mesin host. |
| `BUBU_HOST` | `127.0.0.1` | Alamat yang didengarkan. Biarkan `127.0.0.1` karena belum ada login. Di dalam kontainer sudah diatur. |
| `BUBU_ALLOWED_HOSTS` | kosong | Nama tambahan yang boleh dipakai untuk membuka BubuBook, dipisah koma (misalnya `buku.example.com`). `localhost`, `127.0.0.1`, dan `[::1]` selalu boleh; nama lain dijawab HTTP 400. `*` mengizinkan semua nama: hanya di belakang reverse proxy yang memeriksa nama host sendiri. |
| `BUBU_VPN_ADDR` | kosong | Hanya untuk Docker dengan `docker-compose.vpn.yml`: alamat VPN milik VPS tempat port ikut dibuka. Lihat [Pasang di VPS](#membuka-bububook-dari-perangkat-lain-dengan-aman). |
| `BUBU_AI_PROVIDER` | `none` | `none`, `anthropic`, atau `ollama`. |
| `BUBU_AI_MODEL` | kosong | Nama model. Wajib diisi kalau penyedia AI dipilih; BubuBook tidak menebak nama model. |
| `ANTHROPIC_API_KEY` | kosong | Kunci API, wajib untuk `anthropic`. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Alamat Ollama. Dengan Docker bawaannya `http://host.docker.internal:11434` (Ollama di mesin host; di VPS Linux lihat catatan di [AI itu opsional](#ai-itu-opsional)). |
| `BUBU_WATCH_INBOX` | `true` | Mengimpor otomatis berkas yang ditaruh di `data/rekening` dan `data/inbox`. |
| `BUBU_CONTENT_DIR` | `./content` | Folder berisi `links.json` dan `addons.json`. |
| `BUBU_MASCOTS_DIR` | `./mascots` | Folder berisi paket maskot. |
| `BUBU_TIPS_BASE_URL` | kosong | Dicadangkan untuk layanan artikel di kemudian hari. Biarkan kosong. |

Perubahan `.env` berlaku setelah BubuBook dimulai ulang. Jangan pernah mengunggah
berkas `.env` ke repositori: isinya bisa memuat kunci API.

Batas marah dan sedih Bubu diatur dari menu **Pengaturan** dan paket maskot dari
menu **Paket Karakter**, bukan dari `.env`.

## AI itu opsional

Dengan `BUBU_AI_PROVIDER=none` (bawaan), BubuBook tidak pernah menghubungi layanan
apa pun. Kategori ditentukan oleh aturan buatanmu dan kata kunci bawaan; sisanya
masuk ke `Lainnya` dan bisa kamu betulkan sendiri. Aturan, kategori, dan Pos Dana
tiap kategori diatur di menu **Kategori & Aturan**.

Kalau AI diaktifkan, AI hanya dipakai untuk dua hal:

1. **Menebak kategori** transaksi yang tidak cocok dengan aturan mana pun.
2. **Membaca baris transaksi dari PDF** yang tidak punya plugin parser. Hasilnya
   ditandai "perlu dicek".

Yang dikirim ke penyedia AI:

- tanggal, nominal, dan deskripsi transaksi;
- daftar nama kategorimu, supaya AI bisa memilih salah satunya;
- untuk PDF: hanya baris yang memuat tanggal dan nominal.

Yang tidak dikirim:

- nomor rekening, kartu, atau telepon secara utuh: setiap deret 6 angka atau lebih
  disamarkan sampai tinggal 4 angka terakhir sebelum dikirim;
- berkas mutasinya sendiri, nama pemilik, alamat, saldo, dan baris ringkasan;
- nama akun, Pos Dana, rencana, dan catatan lain di BubuBook.

Perlu kamu tahu: deskripsi transaksi dikirim apa adanya (selain penyamaran angka
tadi), jadi nama orang atau toko yang tertulis di deskripsi ikut terkirim.

Contoh pengaturan (nama model kamu isi sendiri, lihat dokumentasi penyedianya):

```
BUBU_AI_PROVIDER=anthropic
BUBU_AI_MODEL=<nama model>
ANTHROPIC_API_KEY=<kunci API>
```

```
BUBU_AI_PROVIDER=ollama
BUBU_AI_MODEL=<nama model yang sudah diunduh di Ollama>
```

Dengan Ollama, data tidak keluar dari mesinmu, asalkan `OLLAMA_BASE_URL`
menunjuk ke Ollama di mesin yang sama (itu bawaannya). Kalau alamat itu menunjuk
ke mesin lain, data yang disebut di atas dikirim ke mesin itu.

Dengan Docker di VPS Linux: Ollama bawaannya hanya mendengarkan di `127.0.0.1`
milik host, dan alamat itu tidak terjangkau dari dalam kontainer lewat
`host.docker.internal`. Atur Ollama supaya juga mendengarkan di alamat yang bisa
dijangkau kontainer (alamat jaringan Docker di host, bukan alamat publik), dan
jangan buka port Ollama ke internet.

Setelah AI aktif, jalankan `.venv/bin/bububook categorize` untuk mengkategorikan
transaksi lama.

## Mengimpor mutasi

Tiga cara, hasilnya sama:

- menu **Impor** di aplikasi (seret berkas ke sana);
- menaruh berkas di folder `data/rekening` (lihat [Folder rekening](#folder-rekening));
- `.venv/bin/bububook import berkas.csv`.

Berkas CSV dan XLSX dibaca oleh pengimpor umum: BubuBook menebak kolom tanggal,
nominal, dan deskripsi, dan menanyakan kepadamu kalau ragu. PDF butuh plugin
parser atau AI. Berkas yang sama, atau periode yang tumpang tindih, tidak pernah
menghasilkan transaksi ganda. Batas ukuran berkas 25 MB.

Isi folder data:

| Folder | Isi |
|---|---|
| `data/bububook.db` | Basis data (semua catatanmu). |
| `data/rekening/` | Taruh berkas mutasi di sini, boleh dalam subfolder per akun. Dibaca otomatis. |
| `data/inbox/` | Folder masuk yang lama; masih dibaca otomatis, tanpa subfolder. |
| `data/pending/` | Berkas yang menunggu konfirmasi kolom. |
| `data/processed/` | Berkas yang sudah diimpor. |
| `data/failed/` | Berkas yang gagal dibaca. |

Dengan Docker, cara termudah adalah mengunggah lewat menu **Impor**.

### Folder rekening

`data/rekening` adalah tempat menaruh semua berkas mutasi sekaligus: ekspor dari
bank, kartu kredit, dompet digital, atau marketplace. Lokasi lengkapnya terlihat
di menu **Pengaturan**, bagian "Folder rekening".

- Selagi BubuBook berjalan, berkas yang ditaruh di sana dibaca otomatis. Berkas
  yang ditaruh saat BubuBook mati dibaca begitu BubuBook dibuka lagi.
- Boleh membuat subfolder, sedalam apa pun. Kalau nama subfolder pertama sama
  dengan nama sebuah akun (huruf besar-kecil dan spasi ganda tidak dibedakan),
  transaksinya dicatat ke akun itu. BubuBook tidak membuat akun dari nama
  folder; buat akunnya dulu di **Pengaturan**.
- Berkas langsung di `data/rekening`, atau di subfolder yang namanya bukan nama
  akun, memakai akun yang terakhir dipakai untuk sumber berkolom sama, kalau
  ada; kalau tidak, tanpa akun.
- Berkas yang sudah dibaca dipindahkan ke `data/processed`, yang gagal ke
  `data/failed`, dan yang kolomnya belum dikenali menunggu di menu **Impor**
  sampai kamu memilih kolomnya. Jadi folder rekening kosong lagi; simpan
  salinan sendiri kalau berkas aslinya masih diperlukan di tempat lain.
- Yang dibiarkan: folder yang namanya diawali titik, unduhan yang belum selesai
  (`.part`, `.crdownload`, `.tmp`), dan berkas `BACA-DULU.txt` di dalamnya.

Contoh:

```
data/rekening/
  Rekening Gaji/mutasi-februari.csv
  Dompet Digital/2026/ekspor.xlsx
  lain-lain.csv
```

Batasnya sama dengan cara impor lain: belum ada parser khusus untuk bank atau
aplikasi tertentu, jadi CSV dan XLSX dibaca pengimpor umum, dan PDF hanya
terbaca kalau AI diaktifkan.

## Cadangan dan pemulihan

### Membuat cadangan

- Dari aplikasi: **Pengaturan → Ekspor & cadangan → Unduh cadangan**. Kamu
  mendapat satu berkas `bububook-cadangan-TANGGAL.db` yang utuh, walaupun aplikasi
  sedang dipakai.
- Dari terminal (aplikasi harus sedang berjalan):

  ```bash
  curl -o bububook-cadangan.db http://localhost:8787/api/backup
  ```

  Di Windows PowerShell tulis `curl.exe` (di sana `curl` saja adalah perintah
  lain):

  ```powershell
  curl.exe -o bububook-cadangan.db http://localhost:8787/api/backup
  ```

Berkas cadangan berisi seluruh basis data: transaksi, Pos Dana, rencana,
pengaturan, dan riwayat Bubu. Berkas mutasi asli di `processed/` dan `failed/`
tidak ikut; kalau ingin menyimpannya juga, tutup BubuBook lalu salin seluruh
folder data.

Simpan cadangan di tempat lain (diska eksternal, komputer lain). Isinya data
keuanganmu, jadi perlakukan seperti dokumen pribadi.

Di menu yang sama ada **Ekspor transaksi (CSV)** dan **Ekspor alokasi (CSV)**
untuk dibuka di aplikasi lembar kerja. CSV bukan cadangan: ia tidak bisa
dipulihkan ke BubuBook.

### Memulihkan di laptop

Kerjakan keempat langkah ini berurutan, dari folder proyek. Kalau `BUBU_DATA_DIR`
kamu ubah, ganti `data` dengan folder itu.

1. Hentikan BubuBook (`Ctrl+C`). Jangan memulihkan selagi aplikasi berjalan.
2. Salin berkas cadangan ke folder data dengan nama `bububook.db` (menimpa yang
   lama).
3. Hapus berkas sisa di sebelah `bububook.db`, kalau ada: `bububook.db-journal`,
   `bububook.db-wal`, dan `bububook.db-shm`. Berkas itu tertinggal kalau BubuBook
   pernah mati mendadak di tengah menyimpan, dan isinya milik basis data yang
   lama. Kalau dibiarkan, isinya diterapkan ke basis data yang baru dipulihkan
   saat aplikasi dimulai, dan itu bisa merusaknya.
4. Jalankan lagi BubuBook.

macOS dan Linux (langkah 2 sampai 4):

```bash
cp bububook-cadangan.db data/bububook.db
rm -f data/bububook.db-journal data/bububook.db-wal data/bububook.db-shm
.venv/bin/bububook start
```

Windows (PowerShell):

```powershell
Copy-Item bububook-cadangan.db data\bububook.db
Remove-Item data\bububook.db-journal, data\bububook.db-wal, data\bububook.db-shm -ErrorAction SilentlyContinue
.venv\Scripts\bububook start
```

Biasanya berkas sisa itu tidak ada; perintah hapusnya tetap aman dijalankan.

### Memulihkan di Docker

Urutannya sama: hentikan, ganti `bububook.db`, hapus berkas sisa, jalankan lagi.
Jalankan di VPS (shell `bash`), dari folder proyek:

```bash
docker compose stop
docker compose run --rm --no-deps -T bububook sh -c 'rm -f /data/bububook.db-journal /data/bububook.db-wal /data/bububook.db-shm; cat > /data/bububook.db' < bububook-cadangan.db
docker compose up -d
```

Perintah kedua bekerja di dalam volume (`/data`) sebagai pengguna `bubu`,
sehingga hak aksesnya benar: ia menghapus berkas sisa basis data yang lama, lalu
menulis cadangan sebagai `/data/bububook.db`. Kalau kamu memakai
`docker-compose.vpn.yml`, tambahkan dua opsi `-f` yang sama ke ketiga perintah.

## Mengisi Tips Keuangan (`content/links.json`)

Menu **Tips Keuangan** hanya berisi pintasan ke kanal Coach Ferra Trisiana.
BubuBook tidak menyimpan artikel dan tidak pernah menghubungi platform itu; tautan
dibuka di perambanmu sendiri.

`content/links.json` dikirim dengan `url` kosong, dan kartu dengan `url` kosong
disembunyikan. Pemilik instalasi yang mengisinya:

```json
[
  {
    "platform": "instagram",
    "label": "Coach Ferra Trisiana",
    "description": "Instagram",
    "url": ""
  }
]
```

| Kolom | Isi |
|---|---|
| `platform` | `instagram`, `tiktok`, atau `youtube` |
| `label` | Nama yang tampil di kartu |
| `description` | Satu baris di bawah nama |
| `url` | Alamat lengkap kanal, diawali `https://` |

Aturannya:

- Isi `url` hanya dengan alamat resmi yang kamu dapat langsung dari pemilik kanal.
  Jangan menebak alamat atau nama akun.
- Jangan menulis deskripsi atau isi apa pun atas nama Coach Ferra Trisiana.
- Perubahan langsung terbaca saat halaman Tips Keuangan dimuat ulang.

## Mengisi Add-on (`content/addons.json`)

Menu **Add-on** mengumpulkan tambahan opsional dalam satu halaman: ganti karakter,
karakter tambahan, simpan data di cloud, penawaran tabungan, deposito, dan asuransi,
serta konsultasi keuangan. Halaman ini hanya katalog. BubuBook tidak punya
pembayaran, akun, atau layanan cloud, dan tidak mengirim data apa pun ke pihak lain;
tautan dibuka di perambanmu sendiri.

Saat ini hanya **Ganti karakter** yang benar-benar ada (menu Paket Karakter). Kartu
lain tampil sebagai "Segera hadir" tanpa tombol sampai pemilik instalasi mengisi
tautannya di `content/addons.json`:

```json
[
  { "key": "karakter" },
  { "key": "konsultasi", "url": "", "partner": "", "note": "" }
]
```

| Kolom | Isi |
|---|---|
| `key` | Tetap: `karakter`, `toko_karakter`, `cloud`, `tabungan`, `deposito`, `asuransi`, atau `konsultasi`. Kunci lain diabaikan. |
| `url` | Alamat lengkap, diawali `https://` atau `http://`. Kosong berarti "Segera hadir". |
| `partner` | Opsional: nama pihak penyedia. Hanya tampil kalau `url` terisi. |
| `note` | Opsional: satu baris catatan darimu, tampil sebagai "Catatan pengelola". |

Aturannya:

- Judul dan penjelasan tiap kartu ditulis oleh aplikasi dan tidak bisa diganti dari
  berkas ini.
- Isi `url` dan `partner` hanya dengan data yang kamu dapat langsung dari pihaknya.
  Jangan menebak alamat, nama bank atau perusahaan asuransi, harga, atau bunga.
- Jangan menulis catatan atas nama Coach Ferra Trisiana atau pihak lain.
- Menghapus satu entri menyembunyikan kartunya. Kartu `karakter` selalu membuka menu
  Paket Karakter; `url`-nya diabaikan.
- Perubahan langsung terbaca saat halaman Add-on dimuat ulang. Dengan Docker, pasang
  berkasmu dengan baris `volumes` yang dikomentari di `docker-compose.yml`.

## Menambah plugin parser

Plugin parser membaca satu format mutasi tertentu (misalnya ekspor dari satu bank
atau satu dompet digital) dengan lebih tepat daripada pengimpor umum.

**Aturan utama: parser hanya boleh dibuat dari berkas contoh yang asli.** Taruh
berkas aslinya di `samples/` (folder ini tidak pernah masuk ke Git), lalu tulis
parser berdasarkan berkas itu. Jangan menulis parser dari ingatan, dari tebakan,
atau dari tangkapan layar: format yang dikarang akan salah membaca uang orang.
Saat ini belum ada plugin yang disertakan, karena belum ada berkas contoh asli.

Kontraknya ada di `backend/bububook/parsers/base.py`:

```python
@dataclass(frozen=True, slots=True)
class RawTransaction:
    date: date
    amount: int  # rupiah bulat; negatif = uang keluar, positif = uang masuk
    description: str
    merchant: str | None = None


class StatementParser(Protocol):
    source_type: str

    def can_parse(self, path: Path, head_text: str) -> bool: ...

    def parse(self, path: Path) -> list[RawTransaction]: ...
```

Langkahnya:

1. Buat modul di `backend/bububook/parsers/plugins/`, misalnya
   `nama_sumber.py`. Kerangkanya:

   ```python
   """Parser for <source>, written from a real sample file in samples/."""

   from pathlib import Path

   from bububook.parsers.base import ParseError, RawTransaction


   class NamaSumberParser:
       source_type = "nama_sumber"

       def can_parse(self, path: Path, head_text: str) -> bool:
           # True only when the start of the file clearly belongs to this source.
           raise NotImplementedError

       def parse(self, path: Path) -> list[RawTransaction]:
           # Read the file and return its rows. Raise ParseError (Bahasa Indonesia
           # message, no statement contents) when the file cannot be read.
           raise NotImplementedError


   PARSERS = [NamaSumberParser()]
   ```

2. `can_parse` menerima `head_text`: awal berkas sebagai teks (4.096 byte pertama
   untuk CSV, 20 baris pertama untuk XLSX, halaman pertama untuk PDF). Kembalikan
   `True` hanya kalau cirinya jelas milik sumber itu, supaya berkas lain tetap
   jatuh ke pengimpor umum.
3. `parse` mengembalikan daftar `RawTransaction`. Nominal adalah rupiah bulat
   bertanda. Kalau berkas tidak bisa dibaca, lempar `ParseError` dengan pesan
   berbahasa Indonesia yang tidak memuat isi mutasi.
4. Daftarkan objek parser di variabel `PARSERS` modul itu. Semua modul di folder
   `plugins/` dimuat otomatis, dan plugin selalu ditanya lebih dulu daripada
   pengimpor umum.
5. Tulis tes di `backend/tests/` dengan data **buatan** yang meniru bentuk berkas
   asli (kolom dan tata letaknya), bukan salinan berkas aslinya. Jangan pernah
   memasukkan isi `samples/` ke Git, ke tes, atau ke log.

Deduplikasi, kategori, dan pembagian ke Pos Dana dikerjakan oleh BubuBook setelah
`parse` selesai; plugin tidak perlu mengurusnya.

## Membuat paket maskot

Bubu bisa diganti. Satu paket maskot (paket karakter) adalah satu folder di
`mascots/` berisi `manifest.json` dan gambar-gambarnya. Nama folder menjadi id
paket: huruf kecil, angka, `-`, atau `_`, paling panjang 40 karakter.

Bagian ini ringkasannya. Panduan lengkap untuk pembuat aset (enam belas slot
karakter, ukuran, animasi, latar transparan, dan aturan cadangan) ada di
[`mascots/README.md`](mascots/README.md).

Contohnya paket bawaan, `mascots/bubu/`:

```
mascots/bubu/
  manifest.json
  bubu-senang.webp
  bubu-lapar.webp
  bubu-marah.webp
  bubu-peduli.webp
  bubu-waspada.webp
  bubu-santai.webp
  bubu-hero.webp
  bubu-avatar.webp
```

`mascots/bubu/manifest.json` (pesannya dipersingkat di sini):

```json
{
  "name": "Bubu",
  "author": "BubuBook",
  "version": "1.0.0",
  "description": "Kucing abu-abu gembul berkalung toska, teman mencatat keuanganmu.",
  "assets": {
    "senang": "bubu-senang.webp",
    "sedih": "bubu-lapar.webp",
    "marah": "bubu-marah.webp",
    "peduli": "bubu-peduli.webp",
    "waspada": "bubu-waspada.webp",
    "santai": "bubu-santai.webp",
    "hero": "bubu-hero.webp",
    "avatar": "bubu-avatar.webp"
  },
  "messages": {
    "senang": ["Nyam! Catatanmu rapi. {nama} bangga sampai mendengkur."],
    "sedih": ["{nama} kangen kabar keuanganmu. Cerita sedikit, yuk?"],
    "marah": ["Hmph! {nama} pura-pura cuek dulu. Satu catatan saja, nanti ekornya goyang lagi."]
  }
}
```

| Kolom | Wajib | Isi |
|---|---|---|
| `name` | disarankan | Nama maskot. Kalau kosong, id paket yang dipakai. |
| `author`, `version`, `description` | tidak | Ditampilkan di menu Paket Karakter. |
| `assets.senang`, `assets.sedih`, `assets.marah` | **ya** | Gambar untuk tiga suasana hati. Paket tanpa ketiganya dilewati. |
| `assets.peduli`, `waspada`, `santai`, `hero`, `avatar` | tidak | Gambar tambahan. Kalau tidak ada, gambar suasana hati dipakai (`waspada` memakai `sedih`, lainnya `senang`). |
| `assets.makan`, `catat`, `rencana`, `impor`, `tips`, `kosong`, `galat`, `tidur` | tidak | Gambar untuk tempat lain karakter muncul. Kalau tidak ada, slot cadangannya dipakai (lihat `mascots/README.md`). |
| `animations.<slot>` | tidak | Animasi pendek tanpa suara untuk sebuah slot: berkas `webm` atau `mp4`, paling besar 20 MB. `avatar` tidak memakai animasi. |
| `transparent` | tidak | `true` kalau gambarnya berlatar transparan. Bawaannya `false`: gambar dibaurkan ke kartu. |
| `messages` | tidak | Kalimat maskot per kunci (`senang`, `sedih`, `marah`, `peduli`, `waspada`): satu kalimat atau daftar kalimat. `{nama}` diganti nama maskot. |

Ketentuannya:

- Berkas gambar harus berada langsung di folder paket (tanpa subfolder), bertipe
  `svg`, `png`, `webp`, `jpg`, `jpeg`, atau `gif`; berkas animasi bertipe `webm`
  atau `mp4`. Hanya berkas yang disebut di manifest yang dilayani aplikasi.
- `manifest.json` paling besar 256 KB; paling banyak 20 kalimat per kunci, tiap
  kalimat paling panjang 300 karakter.
- Kolom yang tidak dikenal diabaikan, dan paket yang rusak dilewati tanpa
  mengganggu aplikasi.
- Jaga nada maskot: hangat, lucu, dan tidak pernah mempermalukan pengguna.

Memasang: salin folder paket ke `mascots/` (dengan Docker: pasang sebagai volume,
lihat [Menyesuaikan kontainer](#menyesuaikan-kontainer)), lalu buka menu
**Paket Karakter**. Di sana terlihat slot mana yang sudah punya gambar atau animasi
sendiri, dan tombol **Pakai** menjadikan paket itu aktif. Tidak perlu memulai ulang
aplikasi.

## Untuk kontributor

Panduan berbahasa Inggris ada di [CONTRIBUTING.md](CONTRIBUTING.md). Dokumen
produk dan teknis ada di folder `docs/`.

## Lisensi

Lisensi BubuBook belum ditentukan. Sampai pemilik proyek memilih lisensi, belum
ada berkas `LICENSE` di repositori ini.
