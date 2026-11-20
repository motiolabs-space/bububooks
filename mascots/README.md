# Paket Karakter BubuBook

Panduan ini untuk pemilik BubuBook dan pembuat paket karakter: aset apa saja yang
perlu dibuat, ukurannya, dan cara memasangnya. Status tiap paket bisa dilihat
langsung di aplikasi, menu **Paket Karakter** (`/karakter`).
Prompt siap tempel untuk membuat tiap aset ada di [PROMPTS.md](PROMPTS.md).

## Isi folder

Satu paket adalah satu folder di `mascots/<id>/`. Nama folder menjadi id paket: huruf
kecil, angka, `-`, atau `_`, paling panjang 40 karakter.

```
mascots/
  README.md            panduan ini
  bubu/                paket bawaan
    manifest.json
    bubu-senang.webp
    ...
  nama-paket/          paket baru
    manifest.json
    senang.webp
    senang.webm
    ...
```

Semua berkas gambar dan animasi berada langsung di folder paket, tanpa subfolder.
Hanya berkas yang namanya ditulis di `manifest.json` yang dilayani aplikasi.

## Manifest

Contoh lengkap (`mascots/nama-paket/manifest.json`):

```json
{
  "name": "Mimi",
  "author": "Nama pembuat",
  "version": "1.0.0",
  "description": "Kucing oren yang rajin mencatat.",
  "transparent": true,
  "assets": {
    "senang": "senang.webp",
    "sedih": "sedih.webp",
    "marah": "marah.webp",
    "peduli": "peduli.webp",
    "waspada": "waspada.webp",
    "santai": "santai.webp",
    "hero": "hero.webp",
    "avatar": "avatar.webp",
    "makan": "makan.webp",
    "catat": "catat.webp",
    "rencana": "rencana.webp",
    "impor": "impor.webp",
    "tips": "tips.webp",
    "kosong": "kosong.webp",
    "galat": "galat.webp",
    "tidur": "tidur.webp"
  },
  "animations": {
    "senang": "senang.webm",
    "sedih": "sedih.webm",
    "marah": "marah.webm",
    "makan": "makan.webm",
    "tidur": "tidur.webm"
  },
  "messages": {
    "senang": ["Nyam! Catatanmu rapi. {nama} bangga sampai mendengkur."],
    "sedih": ["{nama} kangen kabar keuanganmu. Cerita sedikit, yuk?"],
    "marah": "Hmph! {nama} pura-pura cuek dulu.",
    "baru": ["Halo, aku {nama}! Yuk isi mangkukku dengan catatan pertamamu."]
  }
}
```

| Kolom | Wajib | Isi |
|---|---|---|
| `name` | disarankan | Nama karakter. Kalau kosong, id paket yang dipakai. |
| `author`, `version`, `description` | tidak | Ditampilkan di menu Paket Karakter. |
| `transparent` | tidak | `true` kalau gambar dan animasinya berlatar transparan. Bawaannya `false`: gambar dianggap berlatar polos terang dan dibaurkan ke kartu. Berlaku untuk seluruh paket. |
| `assets.senang`, `assets.sedih`, `assets.marah` | **ya** | Gambar tiga suasana hati. Paket tanpa ketiganya dilewati. |
| `assets.<slot>` lainnya | tidak | Gambar untuk slot itu. Tipe: `svg`, `png`, `webp`, `jpg`, `jpeg`, `gif`. |
| `animations.<slot>` | tidak | Animasi untuk slot itu. Tipe: `webm` atau `mp4`, paling besar 20 MB per berkas (yang lebih besar diabaikan). |
| `messages` | tidak | Kalimat karakter per kunci (`senang`, `sedih`, `marah`, `peduli`, `waspada`, `baru`): satu kalimat atau daftar kalimat. `{nama}` diganti nama karakter. |

Ketentuan lain: `manifest.json` paling besar 256 KB; nama berkas hanya huruf, angka,
spasi, titik, `-`, dan `_`; kolom yang tidak dikenal diabaikan; paket yang rusak
dilewati tanpa mengganggu aplikasi. Jaga nada karakter: hangat, lucu, dan tidak
pernah mempermalukan pengguna.

## Aturan cadangan

Tidak semua slot harus diisi. Slot yang kosong memakai slot cadangannya, dan
cadangan itu berantai: `impor` memakai `waspada`, dan kalau `waspada` juga kosong,
`sedih`. Rantai selalu berakhir di salah satu dari tiga suasana hati, itulah
sebabnya ketiganya wajib punya gambar.

Yang tampil di sebuah slot:

1. Aplikasi menyusuri rantai mulai dari slot itu. Kunci pertama yang punya gambar
   **atau** animasi di manifest menjadi pemenangnya.
2. Animasi yang diputar hanya animasi milik pemenang itu sendiri. Animasi tidak
   pernah dipinjam dari kunci yang lebih jauh di rantai.
3. Gambarnya adalah gambar si pemenang. Kalau pemenang hanya punya animasi,
   gambarnya diambil dari kunci terdekat berikutnya yang punya gambar. Gambar ini
   tampil sebelum animasi termuat, dan menggantikan animasi bagi pengguna yang
   meminta gerakan dikurangi di perangkatnya.

Contoh: paket punya gambar `catat` tetapi tidak punya animasi `catat`. Slot `catat`
menampilkan gambar itu saja; animasi `senang` tidak ikut diputar di belakangnya.
Sebaliknya, kalau paket sama sekali tidak punya apa-apa untuk `catat`, slot itu
menampilkan gambar dan animasi `senang` seutuhnya.

Dua pengecualian:

- `avatar` tidak pernah memutar animasi (tampilnya hanya 38 px).
- `makan` muncul di kartu mood tepat setelah mencatat. Kalau paket tidak punya
  aset `makan` sendiri, kartu mood tetap memakai gambar suasana hati saat itu
  (bukan `senang`), supaya karakter yang sedang ngambek tidak mendadak tampak
  gembira.

## Daftar slot

Ukuran tampil diambil dari tampilan desktop; di layar kecil lebih kecil lagi.
Ukuran sumber yang disarankan kira-kira dua kali ukuran tampil, di kanvas persegi.
Cara termudah: buat semua aset di 512 x 512 px (`hero` di 768 x 768 px).

| Kunci | Cadangan | Muncul di | Ukuran tampil | Sumber disarankan | Jenis | Putaran | Saran gerakan | Nama berkas |
|---|---|---|---|---|---|---|---|---|
| `senang` | (wajib) | Kartu mood di Beranda saat semuanya baik | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 3 sampai 4 detik | Ekor bergoyang sambil memeluk buku | `senang.webp`, `senang.webm` |
| `sedih` | (wajib) | Kartu mood saat beberapa hari tanpa catatan | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 4 sampai 6 detik, pelan | Menatap mangkuk yang kosong | `sedih.webp`, `sedih.webm` |
| `marah` | (wajib) | Kartu mood saat lama sekali tanpa catatan | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 3 sampai 5 detik | Ngambek, membuang muka lalu melirik | `marah.webp`, `marah.webm` |
| `peduli` | `senang` | Kartu mood saat ada pengeluaran Darurat | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 3 sampai 5 detik, lembut | Memeluk atau menepuk lembut | `peduli.webp`, `peduli.webm` |
| `waspada` | `sedih` | Kartu mood saat ada Pos Dana yang kelewat jatah | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 3 sampai 4 detik | Telinga tegak, melirik ke samping | `waspada.webp`, `waspada.webm` |
| `santai` | `senang` | Cadangan untuk `tips`, `kosong`, `galat`, `tidur` | mengikuti slot yang memakainya | 512 x 512 | gambar + animasi | berulang mulus, 4 sampai 6 detik | Rebahan sambil menguap | `santai.webp`, `santai.webm` |
| `hero` | `senang` | Halaman perkenalan (onboarding) | tinggi 260 px | 768 x 768 | gambar + animasi | berulang mulus, 3 sampai 4 detik | Melambai menyapa | `hero.webp`, `hero.webm` |
| `avatar` | `senang` | Logo di menu samping (38 x 38 px), tombol Catat di layar kecil (55 x 55 px, bulat), daftar paket (52 x 52 px, bulat) | 38 sampai 55 px | 256 x 256 | gambar saja | tidak ada | Wajah saja, diam, memenuhi kanvas | `avatar.webp` |
| `makan` | `senang` (lihat pengecualian) | Kartu mood tepat setelah mencatat atau menekan "Beri makan" | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 2 sampai 3 detik | Makan dari mangkuk lalu menjilat bibir | `makan.webp`, `makan.webm` |
| `catat` | `senang` | Halaman Catat Transaksi | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 3 sampai 4 detik | Menulis di buku catatan | `catat.webp`, `catat.webm` |
| `rencana` | `senang` | Halaman Rencana Keuangan dan formulir rencana | tinggi 215 px | 512 x 512 | gambar + animasi | berulang mulus, 3 sampai 4 detik | Menabung koin ke celengan | `rencana.webp`, `rencana.webm` |
| `impor` | `waspada` | Kotak unggah di halaman Impor | 112 x 90 px | 256 x 256 | gambar + animasi | berulang mulus, 3 sampai 4 detik | Membawa atau memilah setumpuk kertas | `impor.webp`, `impor.webm` |
| `tips` | `santai` | Catatan di halaman Tips Keuangan | 92 x 92 px | 256 x 256 | gambar + animasi | berulang mulus, 4 sampai 6 detik | Membaca buku atau menunjuk papan tulis | `tips.webp`, `tips.webm` |
| `kosong` | `santai` | Daftar yang belum ada isinya | 140 x 100 px | 320 x 320 | gambar + animasi | berulang mulus, 4 sampai 6 detik | Mengintip dari kotak kosong | `kosong.webp`, `kosong.webm` |
| `galat` | `santai` | Halaman tidak ditemukan atau gagal dimuat | 140 x 100 px | 320 x 320 | gambar + animasi | berulang mulus, 3 sampai 5 detik | Bingung dengan benang kusut | `galat.webp`, `galat.webm` |
| `tidur` | `santai` | Pojok bawah menu samping | 48 x 48 px | 256 x 256 | gambar + animasi | berulang mulus, 4 sampai 6 detik, sangat tenang | Tidur melingkar, napas naik turun | `tidur.webp`, `tidur.webm` |

Catatan ukuran:

- Di kartu mood dan halaman perkenalan, gambar dipaskan ke kotaknya tanpa dipotong
  (tinggi 215 px atau 260 px di desktop, 132 sampai 190 px di layar kecil).
- Dengan `"transparent": false`, slot `tidur` dan `impor` dipotong menjadi bulat
  atau lonjong dan memenuhi kotaknya, jadi karakter harus berada di tengah kanvas.
  Dengan `"transparent": true` gambar dipaskan utuh tanpa dipotong.
- `avatar` selalu dipotong memenuhi kotak kecilnya (di logo, bagian atas kanvas yang
  dipertahankan), jadi isi kanvas dengan wajah.
- Slot `tidur` dan `impor` tampil sangat kecil: gerakan halus hampir tidak
  terlihat, jadi gambar diam pun sudah cukup di sana.

## Ketentuan teknis

**Gambar diam**

- WebP atau PNG dengan latar transparan, kanvas persegi.
- Setiap animasi sebaiknya punya gambar diam dengan pose yang sama dengan bingkai
  pertamanya: gambar itu tampil sebelum animasi termuat dan saat pengguna meminta
  gerakan dikurangi.

**Animasi**

- WebM (VP9 dengan kanal alfa) untuk latar transparan, atau MP4.
- Panjang 2 sampai 6 detik, berulang mulus: bingkai terakhir menyambung ke bingkai
  pertama tanpa lompatan.
- Tanpa suara. Aplikasi memutarnya otomatis, berulang, senyap, dan tanpa tombol.
- Target ukuran di bawah 2 MB per berkas. Semua animasi di satu halaman diunduh
  oleh peramban, jadi makin kecil makin baik. Batas kerasnya 20 MB; berkas yang
  lebih besar diabaikan dan slotnya kembali memakai gambar.
- MP4 tidak membawa transparansi di kebanyakan peramban; pakai MP4 hanya untuk
  paket berlatar polos (`"transparent": false`).
- Dukungan transparansi WebM berbeda-beda antar peramban. Cobalah paket di peramban
  yang benar-benar kamu pakai sebelum membuat semua asetnya.

**Konsistensi antar slot**

- Karakter di tengah kanvas, dengan pembingkaian dan skala yang sama di semua slot,
  supaya ukurannya tidak berubah-ubah saat berpindah halaman.
- Kaki (atau alas duduk) berada di garis dasar yang sama di semua slot.
- Sisakan sedikit ruang kosong di tepi kanvas agar gerakan tidak terpotong.

**Soal latar dari pembuat video**

Pembuat video berbasis AI seperti Google Flow menghasilkan video dengan latar
penuh, bukan transparan. Ada dua jalan, dan keduanya sah:

1. **Hapus latarnya.** Latar dibuang setelah video dibuat, lalu klip diekspor
   sebagai WebM dengan kanal alfa, dan manifest diberi `"transparent": true`. Ini
   hasil terbaik: tepi karakter bersih di tema terang maupun gelap. Supaya
   latarnya mudah dibuang, minta video dengan latar satu warna polos yang kontras
   dengan warna karakter.
2. **Biarkan latarnya polos.** Klip dibuat di atas latar polos yang warnanya persis
   sama dengan kartu tempat ia tampil, dan `transparent` tetap `false`. Aplikasi
   lalu membaurkan gambar ke kartu (mode "multiply"), cara yang sama dengan paket
   bawaan sekarang. Batasannya perlu diketahui: latar yang warnanya tidak persis
   sama akan terlihat sebagai kotak; kartu mood berlatar gradasi, jadi satu warna
   tidak bisa pas di seluruh kotak; pembauran sedikit menggelapkan warna karakter;
   dan di tema gelap gambar pada daftar kosong dan halaman Tips tampil sebagai
   kotak berlatar sendiri dengan sudut membulat.

Pilih satu jalan untuk seluruh paket: `transparent` berlaku untuk semua gambar dan
animasi di dalamnya.

## Memasang dan mencoba

1. Salin folder paket ke `mascots/` (dengan Docker: pasang sebagai volume, lihat
   README utama, bagian "Menyesuaikan kontainer").
2. Buka menu **Paket Karakter** dan muat ulang halamannya. Paket yang terbaca
   langsung muncul, tanpa memulai ulang BubuBook.
3. Tekan **Lihat slot** untuk memeriksa paket tanpa memakainya: tiap slot
   menampilkan pratinjau, apakah gambarnya milik sendiri atau cadangan, dan apakah
   animasinya ada.
4. Tekan **Pakai** untuk menjadikannya karakter aktif.

Kalau paket tidak muncul, biasanya salah satu dari tiga gambar wajib tidak terbaca
(nama berkas di manifest tidak sama dengan nama berkasnya, atau tipenya bukan
gambar). Log aplikasi menyebut id paket dan masalahnya.

## Status paket bubu saat ini

Paket bawaan `mascots/bubu/` punya delapan gambar dan belum punya animasi:

| Slot | Berkas | Ukuran (px) |
|---|---|---|
| `senang` | `bubu-senang.webp` | 202 x 188 |
| `sedih` | `bubu-lapar.webp` | 203 x 188 |
| `marah` | `bubu-marah.webp` | 193 x 188 |
| `peduli` | `bubu-peduli.webp` | 187 x 188 |
| `waspada` | `bubu-waspada.webp` | 185 x 188 |
| `santai` | `bubu-santai.webp` | 197 x 188 |
| `hero` | `bubu-hero.webp` | 702 x 659 |
| `avatar` | `bubu-avatar.webp` | 400 x 359 |

- Kedelapannya potongan gambar **tidak transparan** di atas latar krem. Aplikasi
  menyamarkan latar itu dengan pembauran "multiply", dan itulah yang membuat tepi
  karakter terlihat kasar.
- Enam gambar ekspresi (sekitar 190 x 188 px) lebih kecil daripada ukuran tampilnya
  di kartu mood (tinggi 215 px), apalagi dua kalinya. `hero` dan `avatar` cukup
  besar untuk ukuran tampilnya, tetapi tetap tidak transparan dan kanvasnya tidak
  persegi.
- Delapan slot baru (`makan`, `catat`, `rencana`, `impor`, `tips`, `kosong`,
  `galat`, `tidur`) belum punya gambar sendiri dan memakai cadangannya.

Jadi kedelapan gambar adalah calon untuk diganti, dan seluruh enam belas slot
masih terbuka untuk aset baru. Urutan yang paling terasa hasilnya: tiga suasana
hati (`senang`, `sedih`, `marah`), lalu `makan`, `hero`, dan `avatar`, kemudian
sisanya.
