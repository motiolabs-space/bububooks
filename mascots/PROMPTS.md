# Prompt aset karakter Bubu

Prompt siap tempel untuk membuat ke-16 slot paket karakter dengan generator
gambar dan video (Google Flow atau yang lain). Ukuran, nama berkas, dan aturan
manifest ada di [README.md](README.md); berkas ini hanya berisi prompt dan urutan kerja.

Prompt ditulis dalam bahasa Inggris karena generator umumnya lebih patuh pada
prompt berbahasa Inggris. Prompt ini belum pernah dijalankan: anggap sebagai titik
awal, lalu sesuaikan setelah melihat hasil pertama.

## Urutan kerja

1. **Buat satu gambar induk** (bagian "Gambar induk"). Ulangi sampai karakternya
   pas, karena semua aset lain mengacu ke gambar ini.
2. **Buat gambar diam tiap slot** dengan gambar induk sebagai referensi karakter,
   supaya bulu, kalung, dan proporsinya tetap sama.
3. **Buat animasi tiap slot** dari gambar diam slot itu sebagai bingkai pertama.
   Kalau alatnya bisa menerima bingkai pertama dan bingkai terakhir, pakai gambar
   yang sama untuk keduanya supaya putarannya mulus.
4. **Hapus latar** gambar dan video, lalu simpan gambar sebagai WebP atau PNG
   transparan dan video sebagai WebM beralfa. Generator video menghasilkan latar
   penuh, jadi langkah ini perlu alat terpisah.
5. **Coba satu slot dulu** (misalnya `senang`) di aplikasi sebelum mengerjakan
   sisanya: taruh berkasnya di folder paket, daftarkan di `manifest.json`, lalu
   buka menu Paket Karakter.

## Blok yang dipakai di semua prompt

Tempel blok karakter dan blok gaya di setiap prompt. Mengulanginya kata demi kata
adalah cara termurah menjaga karakter tetap konsisten.

**Blok karakter**

```text
Bubu, a very chubby round gray tabby cat with soft fluffy fur, darker gray stripes on the head, back and tail, a cream-white muzzle, chest and belly, pink inner ears, pink nose and pink paw pads, large glossy dark amber eyes, short legs and a thick fluffy tail. He wears a teal collar with a small golden book-shaped charm.
```

**Blok gaya**

```text
Cute stylized 3D character render, plush toy-like fur, soft warm studio lighting, gentle soft shadows on the character only, no cast shadow on the ground, friendly children's-app mascot style, high detail fur, clean silhouette.
```

**Blok bingkai dan latar**

```text
Full body visible and centered, sitting on an invisible floor, the same camera distance and eye-level angle in every shot, generous empty margin around the character, nothing cropped. Plain flat solid pure blue background (#0047FF), perfectly uniform, no gradient, no floor line, no vignette, no text, no watermark, no extra objects.
```

Latar biru polos dipilih karena tidak ada warna biru pada karakternya, sehingga
mudah dihapus. Jangan pakai hijau (bukunya hijau, kalungnya toska) atau merah
muda (telinga dan telapaknya merah muda). Kalau alat penghapus latar Anda lebih
baik dengan warna lain, ganti warnanya di satu tempat ini saja.

**Tambahan untuk semua prompt video**

```text
Static locked camera, no zoom, no pan, no camera shake. The character stays in the same place and the same size for the whole clip. Subtle, calm, looping motion: the last frame matches the first frame. No sound, no text, no new objects entering the frame.
```

**Yang dihindari** (isi di kolom negative prompt kalau alatnya punya)

```text
text, letters, watermark, logo, human, extra limbs, extra tail, second cat, realistic photo, scary, angry teeth, blood, dark horror mood, busy background, floor, room, furniture, camera movement, zoom, cuts, scene change
```

## Gambar induk

Rasio 1:1. Simpan hasil terbaiknya sebagai referensi; gambar ini sendiri tidak
masuk ke paket.

```text
Character reference sheet of Bubu: [BLOK KARAKTER] Sitting upright facing the camera with a gentle happy smile, front paws resting on the belly, tail curled to one side. [BLOK GAYA] [BLOK BINGKAI DAN LATAR]
```

## Prompt per slot

Setiap slot punya dua prompt: **Gambar** (rasio 1:1) dan **Animasi** (dibuat dari
gambar slot itu). Di depan prompt gambar, tempel blok karakter; di belakangnya,
blok gaya dan blok bingkai. Di belakang prompt animasi, tempel tambahan video.
Benda pendamping (buku, mangkuk, celengan) dibuat kecil dan menempel pada
karakter, supaya ikut terpotong rapi saat latar dihapus.

### `senang` (kartu mood: semuanya baik)

- Gambar: `Bubu sits happily hugging a small dark green spiral notebook with a golden cat face on its cover against his chest, eyes bright, mouth open in a small joyful smile, three small golden sparkle marks near one ear.`
- Animasi (3 sampai 4 detik): `Bubu gently sways his fluffy tail left and right and squeezes the notebook in a tiny happy hug, blinking once, ears twitching slightly.`

### `sedih` (kartu mood: beberapa hari tanpa catatan)

- Gambar: `Bubu sits with drooping ears and big watery pleading eyes, looking down at a small empty teal food bowl in front of his paws, tail wrapped around his body. Sad but adorable, not crying.`
- Animasi (4 sampai 6 detik, pelan): `Bubu slowly looks from the empty bowl up to the camera and back down, gives a small sigh so his chest rises and falls, ears droop a little more, then return.`

### `marah` (kartu mood: lama sekali tanpa catatan)

- Gambar: `Bubu sits with his body turned slightly away, cheeks puffed, front paws crossed, eyes narrowed in a sulky pout, glancing sideways at the camera. Grumpy and funny, never aggressive, no teeth, no claws.`
- Animasi (3 sampai 5 detik): `Bubu turns his head away with a little huff, tail flicking impatiently, then peeks back at the camera from the corner of his eye and returns to the starting pose.`

### `peduli` (kartu mood: ada pengeluaran Darurat)

- Gambar: `Bubu sits facing the camera with soft caring eyes and a gentle reassuring smile, both front paws held forward as if offering a warm hug, a tiny pink heart floating beside his head.`
- Animasi (3 sampai 5 detik, lembut): `Bubu slowly opens his paws a little wider and brings them back as if giving a soft hug, tilts his head gently, blinks slowly.`

### `waspada` (kartu mood: Pos Dana kelewat jatah)

- Gambar: `Bubu sits upright and alert, ears straight up, eyes wide and looking to one side, one front paw slightly raised, holding the green notebook under the other arm, a small golden exclamation mark above his head. Concerned and attentive, not scared.`
- Animasi (3 sampai 4 detik): `Bubu's ears perk and swivel, his eyes glance to the side and back to the camera, the tip of his tail twitches, then he settles into the starting pose.`

### `santai` (cadangan untuk tips, kosong, galat, tidur)

- Gambar: `Bubu lies on his belly in a relaxed loaf pose, front paws tucked under his chest, eyes half closed and content, tail resting along his side.`
- Animasi (4 sampai 6 detik): `Bubu gives one big slow yawn, stretches his front paws forward a little, then tucks them back and settles, breathing gently.`

### `hero` (halaman perkenalan)

Sumber lebih besar: 768 x 768.

- Gambar: `Bubu sits facing the camera with a big welcoming smile, one front paw raised high in a friendly wave, the other paw holding the dark green spiral notebook with a golden cat face and a small golden bar chart on its cover, three golden sparkle marks near one ear.`
- Animasi (3 sampai 4 detik): `Bubu waves his raised paw side to side twice, bounces very slightly with excitement, blinks, and returns to the starting pose.`

### `avatar` (logo sidebar; gambar saja)

Sumber 256 x 256. Tanpa animasi.

- Gambar: `Close-up portrait of Bubu's head and the top of his teal collar only, facing the camera, calm friendly smile, the face fills the square frame, simple bold shapes that stay readable at very small size.`

### `makan` (kartu mood tepat setelah mencatat)

- Gambar: `Bubu sits in front of a small teal bowl full of golden kibble, leaning down toward it with happy closed eyes and cheeks full.`
- Animasi (2 sampai 3 detik): `Bubu munches from the bowl with quick little chewing motions, lifts his head, licks his lips once with a tiny pink tongue, and leans back down to the starting pose.`

### `catat` (Catat Transaksi)

- Gambar: `Bubu sits with the dark green spiral notebook open on his lap, holding a short golden pencil in one paw, tongue tip slightly out in concentration, eyes on the page.`
- Animasi (3 sampai 4 detik): `Bubu writes a few small strokes in the notebook with the pencil, pauses to look up and think, then looks back down at the page.`

### `rencana` (Rencana Keuangan dan formulir rencana)

- Gambar: `Bubu sits next to a small round teal piggy bank shaped like a cat, holding one shiny gold coin above its slot with both paws, eyes sparkling with anticipation.`
- Animasi (3 sampai 4 detik): `Bubu lowers the gold coin toward the slot of the piggy bank and lifts it back up in a playful hesitating motion, tail swaying, eyes following the coin.`

Koinnya sengaja tidak dijatuhkan: benda yang hilang di tengah klip membuat
putaran tidak mulus.

### `impor` (kotak unggah di Impor)

Sumber 256 x 256; tampil kecil (112 x 90 px), jadi bentuknya harus sederhana.

- Gambar: `Bubu stands on his hind legs carrying a small neat stack of white paper sheets in both front paws, peeking over the top of the stack with curious eyes.`
- Animasi (3 sampai 4 detik): `Bubu shifts the stack of paper slightly in his paws to keep it balanced, the top sheet flutters a little, he peeks over it and blinks.`

### `tips` (catatan di Tips Keuangan)

Sumber 256 x 256; tampil 92 x 92 px.

- Gambar: `Bubu sits wearing tiny round golden reading glasses, holding an open dark green book in both paws, looking at the page with a wise, pleased expression.`
- Animasi (4 sampai 6 detik): `Bubu's eyes move along the page, he nods slowly once as if agreeing with what he reads, and one ear flicks.`

### `kosong` (daftar yang belum ada isinya)

- Gambar: `Bubu peeks out of a small open cardboard box, only his head and both front paws visible over the edge, eyes wide and curious, ears up.`
- Animasi (4 sampai 6 detik): `Bubu slowly ducks down into the box until only his ears show, then rises back up to peek over the edge with the same curious look.`

### `galat` (halaman tidak ditemukan atau gagal dimuat)

- Gambar: `Bubu sits tangled in a loose ball of teal yarn, one strand looped over his head and around a front paw, looking at the camera with a confused, sheepish expression and a small golden question mark above his head.`
- Animasi (3 sampai 5 detik): `Bubu tilts his head from one side to the other in confusion, lifts the tangled paw and looks at the yarn, then lowers it again.`

### `tidur` (pojok bawah sidebar)

Tampil sangat kecil; gerakannya harus halus supaya tidak mengganggu.

- Gambar: `Bubu sleeps curled into a tight round ball, tail wrapped around his body and covering his paws, eyes closed with a peaceful little smile.`
- Animasi (4 sampai 6 detik): `Bubu sleeps without changing pose; only his body rises and falls slowly with each breath and one ear twitches once.`

## Catatan pemeriksaan sebelum dipasang

- Karakter sama besar dan berdiri di garis dasar yang sama di semua slot. Kalau
  satu slot tampak lebih besar, potong ulang kanvasnya, jangan dibuat ulang.
- Bingkai pertama dan terakhir tiap animasi sama, dan gambar diam slot itu
  berpose sama dengan bingkai pertamanya.
- Tidak ada sisa warna latar di sela bulu. Periksa di tema terang dan tema gelap,
  karena pinggiran biru paling terlihat di tema gelap.
- Tidak ada teks atau tanda air yang ikut tergambar.
- Ukuran tiap video di bawah sasaran yang disebut di README.
- Setelah semua berkas transparan, setel `"transparent": true` di manifest.
  Jangan mencampur berkas transparan dan berlatar polos dalam satu paket.
