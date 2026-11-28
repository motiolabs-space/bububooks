# content/

## links.json

Channel shortcuts for the Tips Keuangan menu. Each entry has:

| Field | Meaning |
|---|---|
| `platform` | `instagram`, `tiktok`, or `youtube` |
| `label` | Name shown on the card |
| `description` | One line shown under the name |
| `url` | Full `https://` address of the channel |

The file ships with empty `url` values. The project owner fills in the real channel
addresses and, if wanted, a one-line description supplied by the channel owner.
An entry with an empty `url` is hidden in the app.

Rules:

- Do not guess or invent URLs or handles.
- Do not write descriptions or any other content on behalf of Coach Ferra Trisiana.
- The app only opens these links in the user's browser. The backend never contacts
  the platforms, and no article content is stored here.

## addons.json

The catalog of the Add-on page (`/addon`). One entry per optional extra. The keys are
fixed in `backend/bububook/services/addons.py`; an entry with another key is ignored,
and so is a second entry with the same key. Removing an entry hides its card.

| Key | Card | Group |
|---|---|---|
| `karakter` | Change the character pack (a page of the app, always available) | Karakter |
| `toko_karakter` | More character packs | Karakter |
| `cloud` | Cloud backup | Data |
| `tabungan` | Savings account offer | Produk keuangan |
| `deposito` | Time deposit offer | Produk keuangan |
| `asuransi` | Insurance offer | Produk keuangan |
| `konsultasi` | Financial consultation with Coach Ferra Trisiana | Konsultasi |

| Field | Meaning |
|---|---|
| `key` | One of the keys above |
| `url` | Full `http://` or `https://` address, at most 500 characters. Empty: the card says "Segera hadir" and has no button. Ignored for `karakter`. |
| `partner` | Optional name of the party behind the link, at most 200 characters. Shown only next to a link. |
| `note` | Optional one-line note from the owner, at most 200 characters. Shown as "Catatan pengelola". |

The file ships with every `url`, `partner`, and `note` empty. The title and the
description of a card are not read from this file: they are the app's own neutral
words in `frontend/src/i18n/id.ts`.

Rules:

- Do not guess or invent a URL, a partner, a bank or insurer name, a price, an
  interest rate, or a product claim. Fill in only what the party itself gave you.
- Do not write a `note` on behalf of Coach Ferra Trisiana or of a partner.
- The app only opens these links in the user's browser. The backend never contacts a
  partner and sends no user data anywhere. There is no payment, account, or cloud
  service in the app.
