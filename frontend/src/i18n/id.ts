// Every UI string lives here. Bahasa Indonesia only.
export const id = {
  app: {
    name: "BubuBook",
    tagline: "AI Personal Finance",
  },
  shell: {
    eyebrow: "Segera hadir",
    title: "Halo, aku Bubu!",
    subtitle: "Rumahku masih dibangun. Sebentar lagi kita bisa mulai mencatat keuangan bareng.",
    methodCredit: "Metode 3 Warna Uang oleh Coach Ferra Trisiana",
  },
  health: {
    label: "Status server",
    loading: "Memeriksa server…",
    ok: "Server aktif",
    error: "Server belum bisa dihubungi",
    version: "Versi",
  },
} as const;

export type Strings = typeof id;
