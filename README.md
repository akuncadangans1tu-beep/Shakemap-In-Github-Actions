# shakemap-actions

Generate ShakeMap v4 **preset** (event katalog) dan **custom** (skenario sendiri)
di GitHub Actions hosted runner (`ubuntu-latest`), tanpa self-hosted runner.

## Definisi mode
- `preset`: event id katalog (mis. ComCat) → data & config diambil otomatis.
- `custom`: mag/lat/lon/depth ditulis ke `event.xml`, opsional `stationlist.xml`
  dan override config.

## Pakai
1. Push repo ini, lalu jalankan workflow **Doctor (env & CLI check)**.
2. Unduh artifact `doctor-report`, baca `cli-help.txt` + `shakemap-internals.txt`.
3. Sesuaikan `config/commands.yml` (flag CLI) dan nama modul di `config/events.yml`
   bila berbeda dengan versi ShakeMap yang terpasang. Pin versi di `env/shakemap.yml`.
4. Jalankan workflow **ShakeMap v4 (preset + custom)**. Dua job paralel:
   `preset` dan `custom`. Produk + log ada di artifact `shakemap-<mode>-run<N>`.

Input manual (workflow_dispatch): event id preset, mag/lat/lon/depth custom, modul.

## Struktur output
