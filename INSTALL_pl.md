# Kerfly: instalacja

Opis programu po polsku jest w [README_pl.md](README_pl.md).

Kerfly ma gotowe paczki dla Windows, Linuksa (AppImage i paczka .deb dla
Debiana, Ubuntu i Minta) i macOS. Pobierz tę dla swojego systemu ze
[strony wydań](https://github.com/cyryllo/Kerfly/releases/latest). Nic więcej
nie jest potrzebne.

## Windows 10 / 11: instalator

1. Pobierz **`Kerfly-<wersja>-windows-setup.exe`**.
2. Podłącz kabel USB lasera i włącz laser.
3. Uruchom instalator. Windows może pokazać **„System Windows ochronił ten
   komputer”**: instalator nie jest podpisany (certyfikat do podpisu jest
   płatny), więc Windows nie zna wydawcy. Wybierz **Więcej informacji →
   Uruchom mimo to**.
4. Za pierwszym razem zaznacz **„Zainstaluj sterownik USB lasera K40”**.
   Instaluje on sterownik libusb-win32, którego potrzebuje laser. Jeśli
   Kerfly albo inny program do tego lasera już z nim działał na tym
   komputerze, sterownik jest i możesz tego nie zaznaczać. Po zmianie
   sterownika LaserDRW i CorelLaser nie będą działać z laserem.
5. **„Otwieraj projekty Kerfly (.kerfly) w Kerfly”** jest zaznaczone: dwuklik
   na projekcie otwiera go w Kerfly.
6. Uruchom Kerfly z menu Start (albo ikoną na pulpicie, jeśli ją wybrałeś).

## Debian, Ubuntu, Mint: paczka .deb

Na Debianie 12, Ubuntu 22.04, Mint 21 i nowszych (64-bit) najprościej
zainstalować Kerfly z repozytorium. Kolejne wersje przychodzą wtedy ze
zwykłą aktualizacją systemu:

    curl -fsSLo /tmp/cyryllo-archive-keyring.deb https://deb.cyryllo.pl/cyryllo-archive-keyring.deb
    sudo apt install /tmp/cyryllo-archive-keyring.deb
    sudo apt update && sudo apt install kerfly

Pierwsze polecenie pobiera klucz repozytorium, drugie go instaluje (razem z
wpisem źródła), trzecie instaluje Kerfly. Pozostałe programy z tego
repozytorium: https://deb.cyryllo.pl

Bez repozytorium: pobierz **`kerfly_<wersja>_amd64.deb`** ze strony wydań i
zainstaluj go poleceniem `sudo apt install ./kerfly_<wersja>_amd64.deb` (albo
dwuklikiem w menedżerze paczek).

Paczka dodaje Kerfly do menu programów, kojarzy z nim pliki `.kerfly` i
instaluje regułę udev dla portu USB lasera K40: **Zezwól na dostęp do USB
lasera…** nie jest potrzebne. Jeśli laser był podłączony w czasie
instalacji, odłącz jego kabel USB i podłącz go ponownie. Kerfly uruchamia
się z menu albo poleceniem `kerfly`; odinstalowanie: `sudo apt remove kerfly`.

## Linux: AppImage

1. Pobierz **`Kerfly-<wersja>-x86_64.AppImage`**.
2. Nadaj mu prawo uruchamiania: w menedżerze plików Właściwości → Zezwól na
   uruchamianie jako program, albo w terminalu:

   ```bash
   chmod +x Kerfly-*.AppImage
   ```

3. Uruchom AppImage (dwuklik albo `./Kerfly-*.AppImage`). Żeby Kerfly był w
   menu aplikacji pulpitu, a projekty `.kerfly` otwierały się dwuklikiem,
   wybierz raz **Ustawienia → Dodaj Kerfly do menu aplikacji…** (tylko dla
   Twojego użytkownika, bez hasła). Nowsze AppImage samo poprawi wpis przy
   uruchomieniu.
4. Daj swojemu użytkownikowi dostęp do portu USB lasera, raz na komputer.
   Najprościej: w Kerfly wybierz **Laser → Zezwól na dostęp do USB
   lasera…**. System raz zapyta o hasło; potem odłącz kabel USB lasera i
   podłącz go ponownie. (Kerfly sam to zaproponuje, gdy nie może się połączyć
   z braku uprawnień.)

   Albo ręcznie w terminalu, a potem wyloguj się i zaloguj ponownie:

   ```bash
   sudo groupadd -f lasercutter
   sudo usermod -a -G lasercutter $USER
   echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="5512", ENV{DEVTYPE}=="usb_device", MODE="0664", GROUP="lasercutter"' | sudo tee /etc/udev/rules.d/97-ctc-lasercutter.rules
   ```

   Sama grupa `dialout` nie wystarczy: płyta lasera nie jest portem
   szeregowym.

## macOS

*Wersja wstępna: jeszcze nie sprawdzona z laserem. Daj znać, jak działa,
przez **Pomoc → Zgłoś problem**.*

1. Pobierz **`Kerfly-<wersja>-macos-arm64.dmg`** dla Maca z procesorem
   Apple (M1 lub nowszy) albo **`Kerfly-<wersja>-macos-x86_64.dmg`** dla
   Maca z procesorem Intel (menu Apple → Ten Mac pokazuje, który masz). macOS 11 lub
   nowszy.
2. Otwórz plik `.dmg` i przeciągnij **Kerfly** do **Aplikacji**.
3. Pierwsze uruchomienie: Kerfly nie jest podpisany przez Apple (certyfikat
   jest płatny), więc macOS napisze, że nie może sprawdzić dewelopera. Otwórz
   **Ustawienia systemowe → Prywatność i ochrona**, przewiń w dół i wybierz
   **Otwórz mimo to** przy komunikacie o Kerfly (w starszym macOS: prawy
   przycisk na Kerfly w Aplikacjach → **Otwórz**). Jeśli macOS napisze, że
   aplikacja „jest uszkodzona”, wpisz raz w Terminalu:

   ```bash
   xattr -dr com.apple.quarantine /Applications/Kerfly.app
   ```

4. USB na macOS nie potrzebuje sterownika ani reguły: podłącz laser i połącz
   się z nim.

## Autotest

Przed pierwszym zadaniem sprawdź instalację. Podłącz i włącz laser, a potem
uruchom w wierszu poleceń (Windows) albo w terminalu (Linux, macOS):

- Windows: `"C:\Program Files\Kerfly\kerfly-console.exe" --self-test`
- Linux: `./Kerfly-<wersja>-x86_64.AppImage --self-test`
- macOS: `/Applications/Kerfly.app/Contents/MacOS/Kerfly --self-test`

Kerfly wypisze po jednej linii na każde sprawdzenie: biblioteki, sterownik
USB, czy widzi laser (nie rusza nim), Inkscape, folder ustawień i czy okno
otwiera projekt. Linie `FAIL` trzeba naprawić. Linie `WARN` dotyczą rzeczy
opcjonalnych albo niepodłączonego lasera.

## Pierwsze uruchomienie z laserem

Trzymaj rękę przy wyłączniku lasera.

1. **Ustawienia → Lasery…**: ustaw maszynę (K40 albo płyta GRBL), dla K40
   jej płytę (np. LASER-M2 albo M3), dla GRBL port szeregowy, wymiary stołu i
   **róg bazowania** (obrazek stołu: róg, do którego głowica jedzie przy
   bazowaniu, zwykle lewy górny), potem **Zapisz**. Jednostki są w
   Ustawienia → Preferencje… → Widok.
2. **Połącz** (ikona wtyczki) w sekcji **Laser** lewego panelu. Głowica zjedzie do rogu
   bazowania.
3. Przesuń głowicę strzałkami i sprawdź, czy kierunki się zgadzają.
4. Narysuj prostokąt 20 × 20 mm i uruchom **Objazd konturu** przy wyłączonym
   laserze.
5. Zrób małe cięcie przy niskiej mocy na skrawku materiału. Sprawdź **Pauzę**
   (drugie kliknięcie wznawia) i **Stop**.

Resztę opisuje [instrukcja obsługi](https://cyryllo.github.io/Kerfly/pl/guide.html).

## Gdy coś nie działa

- **„Błąd USB … sterownik libUSB nie jest zainstalowany”**: na Windows
  uruchom instalator jeszcze raz i zaznacz sterownik USB; na Linuksie wybierz
  **Laser → Zezwól na dostęp do USB lasera…** (krok 4), potem podłącz laser
  ponownie.
- **Brakuje tekstu z SVG albo nie jest cięty**: zainstaluj
  [Inkscape](https://inkscape.org/release/) (opcjonalny). Kerfly otwiera pliki
  SVG sam, ale do zamiany tekstu z SVG na linie potrzebuje Inkscape. Kerfly
  sam go znajdzie, a jeśli nie, wskaż go w Preferencje → Zaawansowane.

Żeby zgłosić problem, wybierz **Pomoc → Zgłoś problem na GitHubie…** (albo
przycisk **Zgłoś błąd**). Kerfly zapisze raport diagnostyczny i otworzy
formularz zgłoszenia na GitHubie z wpisaną wersją, systemem i płytą.
Przeciągnij plik raportu do pola „Diagnostic report”. Do wysłania potrzebne
jest darmowe konto GitHub. Formularz jest po angielsku, ale zgłoszenie można
napisać po polsku.

---

Uruchamianie ze źródeł, budowanie paczek i testy:
[DEVELOPMENT.md](DEVELOPMENT.md) (po angielsku).
