# shakemap-actions

Generate **ShakeMap v4** — mode **Preset** (event katalog) **dan** **Custom** (skenario sendiri) —
otomatis di **GitHub Actions hosted runner** (`ubuntu-latest`). Tanpa self-hosted runner,
tanpa server, tanpa install manual.

[![ShakeMap](https://github.com/akuncadangans1tu-beep/Shakemap-In-Github-Actions/actions/workflows/shakemap.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/shakemap.yml)
[![Doctor](https://github.com/akuncadangans1tu-beep/Shakemap-In-Github-Actions/actions/workflows/doctor.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/doctor.yml)

> Ganti `OWNER/REPO` di badge dengan repo kamu.

---

## Daftar isi

- [1. Apa yang dilakukan repo ini](#1-apa-yang-dilakukan-repo-ini)
- [2. Status verifikasi (baca dulu)](#2-status-verifikasi-baca-dulu)
- [3. Struktur repo](#3-struktur-repo)
- [4. Alur eksekusi](#4-alur-eksekusi)
- [5. Prasyarat & batasan runner](#5-prasyarat--batasan-runner)
- [6. Quickstart](#6-quickstart)
- [7. Konfigurasi](#7-konfigurasi)
  - [7.1 env/shakemap.yml](#71-envshakemapyml)
  - [7.2 config/events.yml](#72-configeventsyml)
  - [7.3 config/commands.yml](#73-configcommandsyml)
  - [7.4 config/overrides/](#74-configoverrides)
  - [7.5 data/custom/](#75-datacustom)
- [8. Workflow](#8-workflow)
- [9. Output & artifact](#9-output--artifact)
- [10. Data statis (topografi, VS30, shapefile)](#10-data-statis-topografi-vs30-shapefile)
- [11. Menjalankan di lokal](#11-menjalankan-di-lokal)
- [12. Troubleshooting](#12-troubleshooting)
- [13. Known limitations](#13-known-limitations)
- [14. Keamanan](#14-keamanan)
- [15. FAQ](#15-faq)
- [16. Lisensi & atribusi](#16-lisensi--atribusi)
- [17. Changelog](#17-changelog)

---

## 1. Apa yang dilakukan repo ini

Dua job paralel dalam satu workflow (`strategy.matrix.mode`), masing-masing menghasilkan
produk ShakeMap lengkap + log, lalu diunggah sebagai artifact.

| Mode | Sumber event | Yang disiapkan otomatis | Butuh internet ke katalog? |
|---|---|---|---|
| `preset` | Event id katalog (mis. ComCat `ci38457511`) | Data event + config diambil oleh ShakeMap sendiri (`sm_create`) | Ya |
| `custom` | Parameter buatan sendiri (`mag`, `lat`, `lon`, `depth`) | `event.xml` ditulis runner, config bawaan paket disalin, opsional `stationlist.xml` + override config | Tidak (kecuali butuh data stasiun) |

Fitur utama:

- **Satu lapisan adapter CLI** (`config/commands.yml`) — semua perintah `sm_*` / `shake`
  ada di satu file, dengan *fallback candidates* dan retry.
- **Workflow Doctor** — mencetak `--help` semua binary ShakeMap, daftar modul `coremods`,
  dan file config/data bawaan paket. Ini yang dipakai untuk memastikan flag CLI cocok
  dengan versi yang terpasang.
- **Cache environment conda + cache grid statis + cache cartopy**, opsi grid besar via
  GitHub Release asset.
- **Timeout per perintah + kill process group** (tidak ada job nyangkut 6 jam).
- **Log lengkap tiap percobaan** selalu diunggah, walaupun job gagal.
- **Step Summary** otomatis: tabel status event, jumlah produk, ukuran.
- **Jadwal harian** (cron) + trigger manual dengan input parameter.

---

## 2. Status verifikasi (baca dulu)

Yang **sudah pasti**: struktur workflow, aktivasi env micromamba di CI, caching, artifact,
timeout handling, penulisan `event.xml`, pengumpulan produk, dan seluruh glue code Python.

Yang **perlu diverifikasi lewat Doctor** pada run pertama:

1. **Flag CLI persis** `sm_create` / `shake` / `sm_setup` — berubah antar versi 4.x.
   Isi `config/commands.yml` saat ini adalah *kandidat* berbasis alur kerja ShakeMap 4,
   bukan hasil eksekusi yang sudah diuji.
2. **Nama modul** (`model mapping output`) — cek `shakemap-internals.txt` bagian `coremods:`.
3. **Key config** untuk override grid/GMPE — cek `packaged-files` di Doctor, jangan tebak.
4. **Provisioning data statis** (topo, VS30, shapefile) — repo ini tidak mengunduh URL
   data apa pun secara hardcoded; lihat [bagian 10](#10-data-statis-topografi-vs30-shapefile).

Alur yang benar: **Doctor → baca artifact → kunci `commands.yml` + pin versi → run utama.**

---

## 3. Struktur repo

```text
shakemap-actions/
├─ .github/workflows/
│  ├─ doctor.yml              # diagnostik env & CLI (jalankan pertama)
│  └─ shakemap.yml            # job matrix: preset + custom
├─ env/
│  └─ shakemap.yml            # spesifikasi environment conda/mamba
├─ config/
│  ├─ events.yml              # daftar event preset & skenario custom
│  ├─ commands.yml            # ⚠️ SATU-SATUNYA tempat flag CLI ShakeMap
│  └─ overrides/
│     └─ example.conf         # template override config (semua dikomentari)
├─ scripts/
│  ├─ bootstrap.sh            # mkdir, cek versi, laporan disk/RAM
│  ├─ doctor.sh               # dump --help, coremods, file bawaan paket
│  ├─ run_shakemap.py         # orchestrator: setup → create → run
│  └─ collect.py              # kumpulkan produk + manifest + step summary
├─ data/
│  └─ custom/                 # stationlist.xml, rupture.json, dll (opsional)
├─ .gitignore
└─ README.md
```

Direktori berikut **dibuat saat runtime** dan sudah di-`.gitignore`:

| Path | Isi |
|---|---|
| `.shake/` | `SHAKE_HOME` — event directory per event (`<id>/current/`, `<id>/config/`) |
| `.sm_data/` | `SHAKE_DATA` — grid statis & data mapping (di-cache) |
| `out/` | log, status JSON, manifest, produk (isi artifact) |

---

## 4. Alur eksekusi

```text
checkout
  └─ free disk (hapus dotnet/android/ghc/CodeQL, prune docker)
      └─ setup-micromamba (env "shakemap", cache environment + downloads)
          └─ restore cache: .sm_data + ~/.local/share/cartopy
              └─ [opsional] download grid dari Release asset
                  └─ bootstrap.sh
                      └─ run_shakemap.py --mode <preset|custom>
                          ├─ stage: setup            (optional, cwd = workspace)
                          ├─ stage: create_preset    (preset, retries 2)
                          │  atau create_custom      (custom, optional)
                          ├─ [custom] tulis event.xml + salin config + stationlist + overrides
                          ├─ cari event_dir (bounded walk, depth <= 4)
                          └─ stage: run              (timeout 3600s)
                              └─ collect.py --mode <...>   (if: always())
                                  └─ upload-artifact out/  (if: always())
```

Setiap stage mencoba `candidates` berurutan; kandidat pertama yang `exit 0` dipakai.
Kalau semua gagal dan stage `optional: true`, runner lanjut; kalau tidak, event ditandai gagal.

---

## 5. Prasyarat & batasan runner

| Item | Nilai / catatan |
|---|---|
| Runner | `ubuntu-latest` (4 vCPU, 16 GB RAM) |
| Disk | ±14 GB usable sebelum cleanup; lebih lega setelah step "Sisakan ruang disk" |
| Durasi job | `timeout-minutes: 90` (limit platform 6 jam) |
| Cache repo | maks **10 GB** total, entri tidak diakses 7 hari bisa di-evict |
| Release asset | maks **2 GB per file** |
| Artifact | retention 14 hari (ubah di workflow) |
| Jaringan | tersedia (ComCat, conda-forge, Natural Earth) |
| Secrets | **tidak ada yang dibutuhkan** untuk alur dasar |
| Permission | `contents: read` saja |

**Penting:** grid **global** (topo30 + VS30 global) bisa puluhan GB dan tidak realistis di
hosted runner. Pakai **grid regional** (span beberapa derajat) supaya satu run selesai
dalam hitungan menit dan artifact tetap kecil.

---

## 6. Quickstart

```bash
# 1. buat repo lokal dan salin semua file
mkdir shakemap-actions && cd shakemap-actions
git init
# ...paste file sesuai struktur di bagian 3...
mkdir -p data/custom && touch data/custom/.gitkeep

# 2. push
git add .
git commit -m "init: shakemap v4 CI (preset + custom)"
git branch -M main
git remote add origin https://github.com/OWNER/REPO.git
git push -u origin main
```

3. Buka tab **Actions** → **Doctor (env & CLI check)** → **Run workflow**.
4. Unduh artifact **`doctor-report`**, baca:
   - `cli-help.txt` → flag asli `sm_create`, `shake`, `sm_setup`
   - `shakemap-internals.txt` → nama modul `coremods`, path paket, daftar `*.conf`/`*.grd`
   - `conda-list.txt` → versi `shakemap` yang terpasang
5. Sesuaikan **`config/commands.yml`** (flag), **`config/events.yml`** (nama modul),
   dan **pin versi** di `env/shakemap.yml` (mis. `shakemap=4.2.1`).
6. **Actions** → **ShakeMap v4 (preset + custom)** → **Run workflow**.
   Dua job jalan paralel: `preset` dan `custom` (`fail-fast: false`).
7. Unduh artifact `shakemap-preset-run<N>` / `shakemap-custom-run<N>`.

> Job `custom` biasanya lebih dulu hijau karena tidak bergantung fetch katalog.

---

## 7. Konfigurasi

### 7.1 `env/shakemap.yml`

```yaml
name: shakemap
channels:
  - conda-forge
dependencies:
  - python >=3.9,<3.12
  - shakemap
  - pyyaml
  - requests
  - zstd
  - pip
```

- `pyyaml` dipakai runner untuk baca config; `zstd` untuk ekstrak grid dari Release asset.
- Setelah Doctor jalan, **pin versi tepat** supaya build reproducible dan cache tidak
  sering rotate.
- Kalau solver gagal, coba persempit Python (mis. `python=3.10`) — lihat troubleshooting.

### 7.2 `config/events.yml`

```yaml
preset:
  modules: "model mapping output"
  events:
    - id: ci38457511
      label: ridgecrest-m71

custom:
  modules: "model mapping output"
  events:
    - id: sc_sumsel_m7
      label: skenario-sumsel-m7
      mag: 7.0
      lat: -3.30
      lon: 104.60
      depth: 15.0
      locstring: "Skenario uji - Sumatera Selatan"
      origin_time: "2026-01-01T00:00:00Z"
      mech: ALL
      rake: 0.0
      # stationlist: data/custom/stationlist.xml
      # overrides:
      #   - config/overrides/example.conf
      # extra_files:
      #   - data/custom/rupture.json
```

**Field `preset.events[]`**

| Field | Wajib | Keterangan |
|---|---|---|
| `id` | ✅ | Event id katalog, termasuk prefix network (`ci…`, `us…`, `nc…`) |
| `label` | — | Nama folder produk & log. Default = `id` |

**Field `custom.events[]`**

| Field | Wajib | Default | Keterangan |
|---|---|---|---|
| `id` | ✅ | — | Id unik skenario (dipakai sebagai nama event dir) |
| `label` | — | `id` | Nama folder produk & log |
| `mag` | ✅ | — | Magnitudo |
| `lat` | ✅ | — | Lintang (derajat, selatan negatif) |
| `lon` | ✅ | — | Bujur (derajat) |
| `depth` | ✅ | — | Kedalaman (km) |
| `locstring` | — | `Custom scenario` | Label lokasi di produk |
| `origin_time` | — | `2026-01-01T00:00:00Z` | ISO-8601; dipecah jadi year/month/day/hour/minute/second (GMT) |
| `mech` | — | `ALL` | Mekanisme fokus |
| `rake` | — | `0.0` | Rake (derajat) |
| `netid` | — | `sc` | Kode network di `event.xml` |
| `network` | — | `Scenario` | Nama network |
| `source` | — | `custom` | Sumber event |
| `agency` | — | `CI-custom` | Agency pembuat |
| `stationlist` | — | — | Path repo ke `stationlist.xml`, disalin ke `<event_dir>/current/stationlist.xml` |
| `overrides` | — | — | List path `.conf`, disalin ke `<event_dir>/config/` (nama file dipertahankan) |
| `extra_files` | — | — | List path apa pun, disalin ke `<event_dir>/current/` |

Catatan perilaku:

- `modules` per-mode bisa dioverride input `modules` / env `SM_MODULES`.
- Override angka (`SM_MAG`, `SM_LAT`, `SM_LON`, `SM_DEPTH`) **hanya diterapkan ke event
  custom pertama** di daftar.
- `event.xml` custom **selalu ditulis ulang** oleh runner (parameter kamu yang menang),
  vaikka `create_custom` sukses lebih dulu.
- File opsional yang tidak ditemukan hanya memunculkan `WARNING`, tidak menggagalkan job.

### 7.3 `config/commands.yml`

Satu-satunya tempat perintah CLI. Skema:

```yaml
defaults:
  timeout: 2400        # detik per perintah
  retries: 0           # percobaan tambahan (total = retries + 1)
  cwd: "{shake_home}"  # working directory default

env:                   # di-export ke semua perintah, setelah placeholder disubstitusi
  SHAKE_HOME: "{shake_home}"
  SHAKE_DATA: "{data_dir}"

stages:
  <nama_stage>:
    optional: false    # true = gagal pun lanjut
    timeout: 3600      # override defaults.timeout
    retries: 2         # override defaults.retries
    cwd: "{workspace}" # override defaults.cwd
    candidates:        # dicoba berurutan, exit-0 pertama menang
      - "perintah pertama {event_id}"
      - "perintah alternatif {event_id}"
```

**Placeholder yang tersedia**

| Placeholder | Nilai |
|---|---|
| `{workspace}` | `GITHUB_WORKSPACE` (root checkout) |
| `{shake_home}` | `SHAKE_HOME_DIR` (default `<workspace>/.shake`) |
| `{data_dir}` | `SHAKE_DATA_DIR` (default `<workspace>/.sm_data`) |
| `{out}` | `SM_OUT` (default `<workspace>/out`) |
| `{python}` | `sys.executable` di env `shakemap` |
| `{event_id}` | Id event aktif |
| `{event_dir}` | Path event dir (hasil pencarian / scaffold) |
| `{label}` | Label event aktif |
| `{modules}` | String modul aktif |

Placeholder tak dikenal → `KeyError` dengan pesan jelas (bukan silent failure).

**Stage yang dipakai runner**

| Stage | Mode | Default | Fungsi |
|---|---|---|---|
| `setup` | keduanya | optional, retries 1, cwd workspace | Inisialisasi profil/data ShakeMap |
| `create_preset` | preset | retries 2, **fatal** | Ambil event katalog + scaffold |
| `create_custom` | custom | optional | Scaffold skenario via CLI (kalau gagal, runner scaffold manual) |
| `run` | keduanya | timeout 3600, **fatal** | Jalankan modul ShakeMap |

Nama env di blok `env:` (`SHAKE_HOME`, `SHAKE_DATA`) **perlu dikonfirmasi** ke versi
ShakeMap kamu — kalau versi itu memakai nama lain, ganti di sini, bukan di workflow.

### 7.4 `config/overrides/`

Tempat snippet config asli ShakeMap (`model.conf`, `grid.conf`, dll). `example.conf`
sengaja dikomentari semua supaya aman kalau ikut tersalin.

Cara pakai yang benar:

1. Ambil nama file config asli dari Doctor (`shakemap-internals.txt`, bagian `*.conf`).
2. Salin file itu ke `config/overrides/<nama_asli>.conf`, edit key yang perlu
   (mis. spacing/span grid regional).
3. Daftarkan di `config/events.yml` → `custom.events[].overrides`.

Runner menyalinnya ke `<event_dir>/config/` **dengan nama file yang sama**, jadi harus
persis nama yang dibaca ShakeMap.

### 7.5 `data/custom/`

Untuk input yang kamu commit sendiri:

- `stationlist.xml` — data stasiun format ShakeMap XML (tanpa ini, custom = peta GMPE saja).
- `rupture.json` / file rupture lain — untuk skenario finite fault (lihat limitations).
- File pendukung lain yang perlu ada di `<event_dir>/current/`.

---

## 8. Workflow

### 8.1 `shakemap.yml` — "ShakeMap v4 (preset + custom)"

**Trigger**

| Trigger | Perilaku |
|---|---|
| `workflow_dispatch` | Manual, dengan input di bawah |
| `schedule: 0 18 * * *` | Harian **01:00 WIB** (18:00 UTC) |
| `push` ke `main` | Hanya bila `config/**`, `scripts/**`, `env/**`, atau workflow ini berubah |

**Input `workflow_dispatch`**

| Input | Env yang diisi | Efek |
|---|---|---|
| `preset_event` | `SM_EVENT_ID` | Menggantikan seluruh daftar preset dengan satu event id ini |
| `custom_mag` | `SM_MAG` | Override `mag` event custom pertama |
| `custom_lat` | `SM_LAT` | Override `lat` |
| `custom_lon` | `SM_LON` | Override `lon` |
| `custom_depth` | `SM_DEPTH` | Override `depth` (km) |
| `modules` | `SM_MODULES` | Override string modul untuk kedua mode |

Semua input kosong = pakai `config/events.yml`. Pada trigger `schedule`/`push`, context
`inputs` kosong → otomatis pakai config.

> Untuk mode custom, `SM_EVENT_ID` **memilih** id yang sudah ada di config (bukan membuat
> baru). Kalau tidak ada yang cocok, runner berhenti dengan pesan jelas.

**Env level workflow**

| Variabel | Nilai | Alasan |
|---|---|---|
| `MPLBACKEND` | `Agg` | Headless, wajib di CI |
| `PYTHONUNBUFFERED` | `1` | Log realtime |
| `PYTHONDONTWRITEBYTECODE` | `1` | Hindari `__pycache__` di artifact |
| `OMP_NUM_THREADS` / `NUMEXPR_NUM_THREADS` | `2` | Cegah oversubscription & OOM |
| `SHAKE_HOME_DIR` | `<workspace>/.shake` | Event dir |
| `SHAKE_DATA_DIR` | `<workspace>/.sm_data` | Data statis (di-cache) |
| `SM_OUT` | `<workspace>/out` | Semua output/artifact |

**Langkah kunci**

- `shell: bash -leo pipefail {0}` di `defaults.run` → env micromamba aktif di **setiap** step.
  Ini penyebab #1 error "command not found" di CI conda kalau lupa.
- `actions/cache@v4` dengan key
  `sm-data-<OS>-<hash(env/shakemap.yml, config/commands.yml)>` + `restore-keys`.
  Mengubah env/commands otomatis rotate cache.
- Step Release asset hanya jalan bila repo variable `SM_DATA_RELEASE` diisi.
- `collect.py` dan `upload-artifact` pakai `if: always()` → log tetap ada saat gagal.
- `concurrency: shakemap-<ref>`, `cancel-in-progress: true` → run baru membatalkan yang lama.

### 8.2 `doctor.yml` — "Doctor (env & CLI check)"

Jalan manual atau saat `env/**`, `scripts/doctor.sh`, atau workflow-nya berubah.
Menghasilkan artifact `doctor-report`:

| File | Isi |
|---|---|
| `system.txt` | Tanggal, kernel, disk, RAM, versi Python |
| `conda-list.txt` | Semua paket + versi (untuk pin) |
| `binaries.txt` | Binary di env yang cocok `shake`, `sm_*`, `mapping`, `make_*`, `grid*` |
| `cli-help.txt` | `--help` tiap binary (timeout 60s, stdin `/dev/null`) |
| `shakemap-internals.txt` | Path `shakemap`/`shakelib`/`mapio`/`impactutils`/`libcomcat`, daftar `coremods`, dan daftar `*.conf`/`*.grd`/`*.xml`/`*.csv`/`*.json` bawaan paket |

Doctor sengaja tidak pakai `set -e`: satu binary yang error tidak menghentikan diagnostik.

### 8.3 Mengubah jadwal

```yaml
# di .github/workflows/shakemap.yml
on:
  schedule:
    - cron: "0 18 * * *"   # 01:00 WIB
    # - cron: "0 */6 * * *" # tiap 6 jam
```

Jadwal hanya aktif dari **default branch**. Untuk mematikan, komentari blok `schedule`.

---

## 9. Output & artifact

Nama artifact: `shakemap-preset-run<N>`, `shakemap-custom-run<N>`, `doctor-report`.

```text
out/
├─ run-<mode>.json              # status per event & per stage
├─ manifest-<mode>.json         # ringkasan produk yang dikumpulkan
├─ logs/
│  └─ <mode>/
│     ├─ setup/
│     │  └─ setup__c1__try1.log
│     └─ <label>/
│        ├─ create_custom__c1__try1.log
│        ├─ create_custom__c2__try1.log
│        └─ run__c1__try1.log
└─ products/
   └─ <mode>/
      └─ <label>/
         └─ current/…         # struktur relatif dari event_dir dipertahankan
```

**Nama log**: `<stage>__c<nomor_kandidat>__try<nomor_percobaan>.log`.
Baris pertama log = perintah lengkap yang dijalankan; di console dicetak 40 baris terakhir.

**`run-<mode>.json`**

```json
{
  "mode": "custom",
  "generated_at": "2026-12-09T18:05:12.345678+00:00",
  "modules": "model mapping output",
  "events": [
    {
      "id": "sc_sumsel_m7",
      "label": "skenario-sumsel-m7",
      "event_dir": "/home/runner/work/REPO/REPO/.shake/sc_sumsel_m7",
      "ok": true,
      "stages": {
        "create_custom": "skipped/failed (optional)",
        "run": "ok"
      }
    }
  ]
}
```

**`manifest-<mode>.json`**: `label`, `id`, `ok`, `files`, `bytes`, `skipped_large`, `stages`.

**Produk yang dikumpulkan** (pattern di `collect.py`): `*.png *.jpg *.jpeg *.pdf *.svg`,
`grid.xml grid.json *.grd *.tif *.tiff`, `stationlist.xml event.xml info.json`,
`*.json *.csv *.txt *.zip`, `*.shp *.shx *.dbf *.prj *.kml *.kmz`, `*.conf *.log`.

- File **> 60 MB dilewati** (dihitung sebagai `skipped_large`) supaya artifact tidak bengkak.
  Ubah `MAX_BYTES` di `scripts/collect.py` bila perlu.
- Kalau tidak ada file cocok, upload tetap jalan dengan `if-no-files-found: warn`.

**Exit code**

| Kode | Arti |
|---|---|
| `0` | Semua event sukses |
| `1` | Ada event gagal (lihat `stages` di `run-<mode>.json`) |
| `124` | Perintah kena timeout (dicatat di log, bukan exit job langsung) |

---

## 10. Data statis (topografi, VS30, shapefile)

ShakeMap butuh grid topografi, grid VS30, dan shapefile mapping. Repo ini **tidak**
menghardcode URL unduhan apa pun; ada tiga strategi:

### Opsi A — biarkan stage `setup` yang menyiapkan (paling ringan)

Kalau versi ShakeMap kamu punya tool setup yang mengunduh/menyiapkan data, isi
`stages.setup` di `commands.yml` dengan perintah yang benar (cek Doctor). Hasilnya
masuk `.sm_data/` dan otomatis di-cache.

### Opsi B — cache biasa (untuk data ≤ beberapa GB)

Sudah aktif. Catatan:

- Cache di-save oleh post-step `actions/cache`; kalau job gagal di tengah, entri bisa
  tidak tersimpan → run berikutnya ulang dari awal.
- Batas total cache repo 10 GB.

### Opsi C — GitHub Release asset (paling stabil, direkomendasikan untuk grid besar)

Siapkan data sekali di lokal, lalu:

```bash
# dari folder .sm_data yang sudah lengkap
tar -I 'zstd -19 -T0' -cf sm_data-v1.tar.zst -C .sm_data .

gh release create sm-data-v1 sm_data-v1.tar.zst \
  --title "ShakeMap static data v1" \
  --notes "Grid regional + shapefile mapping"

gh variable set SM_DATA_RELEASE --body "sm-data-v1"
```

Workflow akan otomatis:

```bash
gh release download "$TAG" -p 'sm_data*.tar.zst' -D /tmp
tar -I zstd -xf /tmp/sm_data*.tar.zst -C "$SHAKE_DATA_DIR"
```

⚠️ Step ini mengasumsikan **satu** arsip. Kalau kamu pecah jadi beberapa part, ubah
step-nya jadi loop ekstraksi per file (lihat [limitations](#13-known-limitations)).

### Cache cartopy

`~/.local/share/cartopy` ikut di-cache supaya Natural Earth tidak diunduh tiap run
(sering jadi sumber gagal acak di CI).

---

## 11. Menjalankan di lokal

Skrip yang sama, tanpa GitHub Actions:

```bash
micromamba create -f env/shakemap.yml -y
micromamba activate shakemap

export SHAKE_HOME_DIR="$PWD/.shake"
export SHAKE_DATA_DIR="$PWD/.sm_data"
export SM_OUT="$PWD/out"
export MPLBACKEND=Agg
export PYTHONUNBUFFERED=1

bash scripts/bootstrap.sh
bash scripts/doctor.sh                       # opsional, untuk cek CLI
python scripts/run_shakemap.py --mode custom
python scripts/collect.py --mode custom
```

Argumen runner:

| Argumen | Default | Keterangan |
|---|---|---|
| `--mode` | wajib | `preset` atau `custom` |
| `--events` | `config/events.yml` | Path config event |
| `--commands` | `config/commands.yml` | Path adapter CLI |

Override lewat env sama seperti di CI (`SM_EVENT_ID`, `SM_MAG`, …).

---

## 12. Troubleshooting

| Gejala | Penyebab | Perbaikan |
|---|---|---|
| `sm_create: command not found` padahal env terinstall | Step tidak pakai login shell | Pastikan `defaults.run.shell: bash -leo pipefail {0}` dan `init-shell: bash` |
| `unrecognized arguments: -i` / `--scenario` | Flag CLI beda versi | Baca `cli-help.txt` dari Doctor, ganti `candidates` di `config/commands.yml` |
| `Unknown module 'mapping'` | Nama modul beda | Cek `coremods:` di `shakemap-internals.txt`, update `modules` di `events.yml` |
| `KeyError: Placeholder {xxx}` | Placeholder tak dikenal di `commands.yml` | Pakai hanya placeholder di [7.3](#73-configcommandsyml) |
| Job gagal di stage `setup` tapi lanjut | Stage memang `optional: true` | Normal. Isi perintah setup yang benar bila data memang dibutuhkan |
| `FileNotFoundError` grid VS30 / topo | Data statis belum ada | [Bagian 10](#10-data-statis-topografi-vs30-shapefile) |
| `No such file: stationlist.xml` (WARNING) | Path di `events.yml` salah / file belum dicommit | Perbaiki path relatif terhadap root repo |
| Produk kosong, `files: 0` | Modul output tidak jalan / `event_dir` salah | Cek `run__c*.log`; pastikan stage `run` exit 0 |
| Proses `Killed` / exit 137 | OOM (grid terlalu besar) | Perkecil span/spacing grid, turunkan `OMP_NUM_THREADS` |
| `No space left on device` | Grid global / artifact raksasa | Pakai grid regional; naikkan cleanup disk |
| Log berakhir `[timeout]`, rc 124 | Stage melebihi `timeout` | Naikkan `stages.run.timeout` & `timeout-minutes` |
| Solver micromamba gagal / lama | Rentang Python terlalu lebar | Pin `python=3.10` dan versi `shakemap` |
| `cartopy` gagal unduh Natural Earth | Network flaky | Cache cartopy sudah aktif; ulang run, atau pre-seed ke Release asset |
| ComCat timeout saat `create_preset` | Katalog lambat / event tanpa data | `retries: 2` sudah aktif; ganti event id, atau andalkan mode custom |
| `gh release download` 404 | Tag/pola salah, atau variable kosong | Cek `gh release view <tag>`; pastikan pola `sm_data*.tar.zst` |
| Cache tidak pernah tersimpan | Job gagal sebelum post-step | Pakai Opsi C (Release asset) |
| Artifact tidak muncul | Tidak ada file di `out/` | Cek log `collect.py`; `if-no-files-found: warn` artinya memang kosong |
| Job dibatalkan sendiri | `concurrency` + run baru | Normal (`cancel-in-progress: true`); matikan bila tidak diinginkan |
| Workflow schedule tidak jalan | Bukan di default branch / repo lama tidak aktif | Pindahkan ke `main`, aktifkan Actions |

Cara debug tercepat: unduh artifact → buka `out/run-<mode>.json` → lihat stage mana yang
`fail` → buka log dengan pola `<stage>__c*__try*.log`.

---

## 13. Known limitations

1. **Flag CLI belum diuji eksekusi.** `commands.yml` berisi kandidat; wajib dikunci lewat
   Doctor pada run pertama.
2. **Belum ada unduhan data statis otomatis.** Tidak ada URL hardcoded; pilih Opsi A/B/C.
3. **Override grid harus manual.** Key config tidak ditebak; ambil dari file `.conf` asli.
4. **Custom = point source.** Finite fault butuh file rupture + config yang sesuai;
   `extra_files` sudah menyediakan tempatnya, tapi belum ada generator rupture.
5. **Step Release asset mengasumsikan satu arsip.** Multi-part perlu loop ekstraksi.
6. **Override angka custom hanya ke event pertama.** Untuk banyak skenario, edit
   `events.yml` langsung.
7. **Tidak ada transfer/PDL.** Produk hanya jadi artifact, tidak dikirim ke PDL/server.
8. **`event.xml` tanpa DOCTYPE.** Ditulis via ElementTree; kalau parser versi kamu ketat,
   tambahkan DOCTYPE di `write_event_xml()`.
9. **Pencarian `event_dir` dibatasi depth 4** dari `.shake`/workspace dan mengabaikan
   `.git`, `out`, `.sm_data`. Struktur yang lebih dalam perlu penyesuaian `find_event_dir()`.
10. **Belum ada publish ke GitHub Pages / badge peta.** Bisa ditambah sebagai step lanjutan.

---

## 14. Keamanan

- `permissions: contents: read` (minimum).
- Semua input `workflow_dispatch` diteruskan lewat **`env:`**, bukan interpolasi
  `${{ }}` di dalam `run:` → menghindari script injection.
- Tidak ada secret yang dibutuhkan untuk alur dasar; `gh release download` memakai
  `GITHUB_TOKEN` bawaan.
- Perintah dijalankan dengan `shell=True` dari `commands.yml` — **file itu trusted
  configuration**. Jangan mengisinya dari input pengguna eksternal.
- Jangan commit data stasiun/lisensi terbatas ke repo publik tanpa izin.

---

## 15. FAQ

**Kenapa dipisah dua job, bukan satu job dua mode?**
Supaya `preset` yang bergantung jaringan tidak menahan `custom`, dan artifact/log tiap
mode terpisah. `fail-fast: false` memastikan keduanya tetap jalan.

**Kenapa conda/micromamba, bukan pip?**
ShakeMap butuh stack geo (GDAL/PROJ/cartopy/rasterio) yang jauh lebih stabil lewat
conda-forge dibanding wheel pip di CI.

**Bisa tambah lebih dari satu event?**
Bisa. Tambah entri di `preset.events` / `custom.events`; runner loop dan mengumpulkan
produk per `label` dalam satu artifact.

**Bisa jadwal lebih sering?**
Bisa, ubah cron. Ingat biaya menit Actions untuk repo privat dan batas cache.

**Kok `create_custom` gagal tapi job hijau?**
Karena stage itu `optional: true`; runner lalu membuat `event.xml` + config sendiri.
Selama stage `run` sukses, produk tetap valid.

**Bagaimana cara tahu versi ShakeMap yang dipakai?**
`conda-list.txt` (Doctor) atau log `bootstrap.sh`.

---

## 16. Lisensi & atribusi

- Kode glue repo ini: pilih lisensi kamu (mis. MIT) dan tambahkan file `LICENSE`.
- **ShakeMap v4** dikembangkan oleh U.S. Geological Survey; cek lisensi & ketentuan di
  repositori resmi `usgs/shakemap` dan dokumentasinya.
- Data topografi, VS30, shapefile, dan data stasiun punya lisensi/sumber masing-masing.
  Cantumkan atribusi di sini setelah kamu menentukan dataset yang dipakai.
- Produk skenario custom adalah **skenario hipotetik**, bukan estimasi kejadian nyata —
  beri disclaimer bila dipublikasikan.

---

## 17. Changelog

### v0.1.0
- Workflow matrix `preset` + `custom` di hosted runner.
- Workflow Doctor untuk verifikasi CLI/modul/config bawaan.
- Adapter CLI terpusat dengan fallback candidates, retry, timeout + kill process group.
- Generator `event.xml` custom, penyalinan config/stationlist/override/extra files.
- Collector produk + manifest + GitHub Step Summary.
- Cache env conda, grid statis, cartopy; opsi grid via Release asset.
- Jadwal harian 01:00 WIB + input manual parameter skenario.
