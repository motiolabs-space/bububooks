# BubuBook: Owner Decisions

Fill this in before running `./run_all.sh`. Claude Code reads it in every step. Anything left blank falls back to the safest default, and the fallback is logged in `docs/ASSUMPTIONS.md`.

## 1. License
Choice (MIT, Apache-2.0, or AGPL-3.0):

Blank means: no LICENSE file is added.

## 2. Tips Keuangan channel URLs (Coach Ferra Trisiana)
- Instagram:
- TikTok:
- YouTube:

Blank means: `content/links.json` ships with empty URLs and the cards stay hidden.

## 3. Statement samples
Sources with real sample files placed in `samples/` (for example: BCA CSV, Mandiri PDF, Gojek, Shopee, Tokopedia):

Blank means: only the generic CSV, XLSX, and PDF importers are built. No source-specific parser is written.

## 4. Default allocation strategy
3 Warna Uang: Merah 60%, Biru 20%, Hijau 10%, Emas 10%.
Confirmed by Coach Ferra (yes or no):

## 5. Bubu mood thresholds
- Sedih after days without a record: 3
- Marah after days without a record: 7

## 6. Mascot artwork
Path to final Bubu artwork per mood, if available:

Blank means: placeholder SVGs.

## 7. Other notes for the builder

