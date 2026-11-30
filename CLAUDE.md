# CLAUDE.md - Kerfly

## Wydawanie .deb - repozytorium APT deb.cyryllo.pl (od 2026-11-30)

Paczki `.deb` programów cyryllo trafiają do wydań na GitHubie **i** do wspólnego repozytorium
`https://deb.cyryllo.pl`. Pełne zasady, polecenia, wymagania wobec paczki (sekcja „Nowa paczka .deb”)
i tekst do README: **`~/Projekty/apt-selfhost/INSTRUKCJA-DLA-PROJEKTOW.md` - przeczytaj przed
pracą nad paczką lub wydaniem.**

Skrót:
- **Nie zakładaj własnego repo APT** (GitHub Pages itp.) - wszystko idzie do deb.cyryllo.pl.
- po wydaniu na GitHubie z plikiem .deb: `~/Projekty/apt-selfhost/build-repo.sh --github cyryllo/Kerfly@vX.Y.Z`
  - gpg poprosi użytkownika o hasło klucza w okienku, uprzedź go.
- tylko `amd64`/`all`, wersja zawsze rośnie, pierwsza linia `Description:` niepusta, plik `.desktop`
  i ikona w `hicolor` (strona repo z nich korzysta), paczka **nie** dodaje własnego wpisu źródła ani klucza.
- skryptów repo nie zmieniaj stąd - to robota projektu `~/Projekty/apt-selfhost`.

Stan (2026-11-30):
- Paczka `kerfly_<wersja>_amd64.deb` robiona przez `packaging/linux/build-deb.sh`: ten sam program
  co AppImage (PyInstaller, Python i Qt w środku) w `/opt/kerfly`, polecenie `kerfly`, wpis w menu,
  ikony w `hicolor`, typ `.kerfly`, reguła udev K40 w `/usr/lib/udev/rules.d/` (postinst przeładowuje
  udev). Wersja „na bibliotekach systemu” odpada: Kerfly to PySide6 (nie Tkinter), a PySide6 nie ma
  w Debianie 12 ani w Ubuntu 22.04 (w 2.0 dochodzi spyrrow).
- Budowana w `.github/workflows/release.yml` (job linux, ubuntu-22.04) obok AppImage, instalowana i
  sprawdzana `--self-test` / `--release-test` na runnerze, dołączona do wydania; lokalnie:
  `packaging/linux/build-appimage-docker.sh`.
- Wersja rozwojowa dostaje wersję Debiana `2.0.0~rc1` (przed `2.0.0`); pre-release nie idą do repo.
- Z paczki: `kerfly.core.udev.from_package()` → menu nie pokazuje „Allow USB access for the laser…”.
- README / README_pl / INSTALL / INSTALL_pl / strona: sekcja instalacji z repozytorium.
