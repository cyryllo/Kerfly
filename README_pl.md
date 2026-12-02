# <img src="kerfly/gui/icons/kerfly.svg" width="48" alt="" align="center"> Kerfly

[![tests](https://github.com/cyryllo/Kerfly/actions/workflows/tests.yml/badge.svg)](https://github.com/cyryllo/Kerfly/actions/workflows/tests.yml)

**Strona i instrukcja obsługi:** [cyryllo.github.io/Kerfly/pl](https://cyryllo.github.io/Kerfly/pl/) · **Pobierz:** [najnowsze wydanie](https://github.com/cyryllo/Kerfly/releases/latest) · **English:** [README.md](README.md)

Kerfly to darmowy program do sterowania laserami CO2 klasy K40 z płytami
Lihuiyu (rodzina M2 Nano) i laserami z płytą GRBL (diodowymi i CO2). Działa
na Windows 10 / 11, Linuksie i macOS.

![Główne okno Kerfly](docs/screenshot_pl.png)

## Instalacja

Pobierz paczkę dla swojego systemu z
[najnowszego wydania](https://github.com/cyryllo/Kerfly/releases/latest):

- **Windows 10 / 11:** uruchom `Kerfly-<wersja>-windows-setup.exe`.
  Instalator nie jest podpisany, więc Windows może pokazać „System Windows
  ochronił ten komputer”: wybierz **Więcej informacji → Uruchom mimo to**. Za
  pierwszym razem zaznacz sterownik USB lasera K40.
- **Linux:** nadaj plikowi `Kerfly-<wersja>-x86_64.AppImage` prawo
  uruchamiania i uruchom go. Raz zezwól na dostęp do portu USB lasera:
  **Laser → Zezwól na dostęp do USB lasera…** (zapyta o hasło; zobacz
  [INSTALL_pl.md](INSTALL_pl.md#linux-appimage)). **Ustawienia → Dodaj
  Kerfly do menu aplikacji…** dodaje go do menu i otwiera projekty `.kerfly`
  dwuklikiem.
- **Debian 12, Ubuntu 22.04, Mint 21 i nowsze:** zainstaluj z repozytorium
  APT; kolejne wersje przychodzą wtedy z aktualizacją systemu, a reguła USB
  lasera jest w paczce:

      curl -fsSLo /tmp/cyryllo-archive-keyring.deb https://deb.cyryllo.pl/cyryllo-archive-keyring.deb
      sudo apt install /tmp/cyryllo-archive-keyring.deb
      sudo apt update && sudo apt install kerfly

  Albo pobierz `kerfly_<wersja>_amd64.deb` z wydania
  ([INSTALL_pl.md](INSTALL_pl.md#debian-ubuntu-mint-paczka-deb)). Pozostałe programy: https://deb.cyryllo.pl
- **macOS 11 lub nowszy** (wersja wstępna, jeszcze nie sprawdzona z
  laserem): otwórz `Kerfly-<wersja>-macos-arm64.dmg` (procesor Apple) albo
  `-macos-x86_64.dmg` (Intel) i przeciągnij Kerfly do Aplikacji. Nie jest
  podpisany przez Apple; jak go otworzyć za pierwszym razem:
  [INSTALL_pl.md](INSTALL_pl.md#macos).

Krok po kroku, z autotestem i pierwszym uruchomieniem z laserem:
[INSTALL_pl.md](INSTALL_pl.md). Jak używać Kerfly: [instrukcja
obsługi](https://cyryllo.github.io/Kerfly/pl/guide.html).

## Co potrafi

- **Układanie na stole.** Kilka plików na obrazie stołu lasera: przesuwanie,
  skalowanie i obracanie myszą albo wpisanie pozycji, rozmiaru i kąta.
  Kopiowanie, wycinanie i wklejanie, wyrównywanie, grupowanie, łączenie i
  odsuwanie kształtów, kolejność zadania, cofanie i ponawianie wszystkiego;
  menu pod prawym przyciskiem dla elementu pod kursorem. Pliki o tej samej
  nazwie odróżnisz po folderze (np. folder na każdego klienta).
- **Układanie części na stole.** Części ułożone tak ciasno, jak pozwalają
  ich prostokąty (szybko), albo po prawdziwych obrysach: małe części wchodzą
  w szczeliny i otwory dużych. Co się nie mieści, trafia na kolejne arkusze.
- **Rysowanie i edycja.** Prostokąt (także z zaokrąglonymi rogami), elipsa,
  wielokąt, linia, łamana, pióro (krzywe), rysowanie odręczne i tekst dowolną
  zainstalowaną czcionką, także wzdłuż linii, krzywej albo okręgu. Edycja
  węzłów narysowanych kształtów i otwartych plików SVG i DXF; łączenie
  luźnych linii w polilinie (Ctrl+J).
- **Narzędzia w oknach z podglądem.** **Wypełnienie** (19 grawerowanych
  wzorów: linie, fale, plaster miodu, koncentryczny…), **Zawias giętki**
  (nacięcia, dzięki którym sklejka się wygina), **Odsunięcie**, **Tekst** i
  **Tekst na ścieżce** ustawia się w oknie, które pokazuje kształt tak, jak
  wyjdzie, a rodzaje jako kafelki z obrazkami; na stole nic się nie zmienia,
  zanim klikniesz czynność.
- **Generatory.** Gotowe projekty z kilku liczb: test materiału, pudełko na
  wczepy (ułożone tak, żeby mieściły się na stole, arkusz po arkuszu, z
  podglądem 3D; przegródki, wysuwane wieczko i okrągłe pudełko z zawiasem
  giętkim w wersji beta), test kerfu, koło zębate, puzzle, linijka, kod QR, gumowe
  pieczątki, prostokątne (z edytorem tekstu: pogrubienie, kursywa, rozmiary)
  i okrągłe (odwrócone i odbite), i karta testowa lasera.
- **Warstwy jak w LightBurnie.** Grawer rastrowy, obrys i cięcie, każda z
  własną prędkością, liczbą przejść, mocą (płyty M3) i kolorem; warstwy
  cięcia kompensują kerf, więc części wychodzą w narysowanym rozmiarze. Baza
  materiałów (np. „Sklejka 3 mm”) ustawia wszystkie warstwy jednym wyborem.
- **Pliki.** SVG, DXF, G-code i obrazy (PNG, JPG, BMP, TIFF, GIF, WebP) do
  graweru rastrowego. Projekt (`.kerfly`) trzyma układ, warstwy, kształty i
  kopie plików źródłowych w jednym pliku.
- **Lasery K40 i GRBL.** K40 przez USB, laser z płytą
  GRBL przez port szeregowy (prędkości w mm/min, moc dla każdej warstwy,
  nadmuch powietrza) albo G-code zapisany dla dowolnego programu
  wysyłającego (LaserGRBL…). Każdy laser ma własne ustawienia, własną bazę
  materiałów i swój róg bazowania (dowolny z czterech).
- **Praca z laserem.** Połączenie, bazowanie, przesuwanie głowicy, objazd
  konturu, symulacja i czas zadania, pauza i wznowienie, stop. Projekt
  zostaje na swoim miejscu na stole i głowica do niego podjeżdża, albo
  projekt podąża za głowicą: jak wolisz. Tylko grawer, obrys albo cięcie,
  bazowanie po każdym zadaniu przed kolejną sztuką, raport z czasem zadania,
  własne programy przed zadaniem i po nim (włączenie i wyłączenie wyciągu).
  Kilka laserów? Każdy ma swój profil (płyta, stół, moc, oś obrotowa),
  wybierany jednym kliknięciem. Kerfly nie wyśle zadania,
  które wyprowadziłoby głowicę poza stół, i powie, gdy wyjdzie nowa wersja.
- **Twój język i wygląd.** Polski, angielski, niemiecki, hiszpański i
  francuski (Preferencje → Zaawansowane → Język); jasny albo ciemny motyw
  (Preferencje → Widok). Pomoc → Skróty klawiszowe pokazuje wszystkie klawisze.

**Kerfly 2.1 jest wersją stabilną, gotową do codziennej pracy.** Zmiany są w [CHANGELOG_pl.md](CHANGELOG_pl.md), plany w
[ROADMAP.md](ROADMAP.md) (po angielsku).

## Rysowanie i edycja: mysz i klawisze

| Czynność | Jak |
|---|---|
| Zaznaczenie kilku elementów | Przeciągnij wokół nich ramkę albo Ctrl+klik |
| Przesuwanie | Przeciągnij albo strzałki (1 mm albo jedno oczko siatki; Shift: 10×) |
| Przyciąganie | Do narożników, środków, połówek i linii innych elementów, do stołu i do siatki (**Widok → Przyciągaj do obiektów**, Ctrl+;) |
| Chwilowo bez przyciągania | **Przytrzymaj Alt** przy rysowaniu, przeciąganiu albo przesuwaniu węzła |
| Kwadrat / koło, linie co 45° | Przytrzymaj Shift przy rysowaniu |
| Łamana | Klikaj narożniki. Kliknij pierwszy punkt, żeby zamknąć; dwuklik albo Enter kończy otwartą linię; Backspace albo Ctrl+Z usuwa ostatni narożnik; Esc anuluje |
| Pióro (B) | Klik daje narożnik, wciśnięcie i przeciągnięcie daje gładką krzywą. Kliknij pierwszy punkt, żeby zamknąć; dwuklik albo Enter kończy; Backspace albo Ctrl+Z usuwa ostatni węzeł |
| Odręcznie (F) | Rysuj z wciśniętym przyciskiem; skończ blisko początku, żeby zamknąć kształt |
| Miarka (M) | Przeciągnij między dwoma punktami: odległość, szerokość, wysokość, kąt |
| Edycja węzłów (N) | Przeciągaj węzły i okrągłe uchwyty krzywych (Ctrl: jeden uchwyt osobno). Shift+klik zaznacza więcej. Dwuklik na boku dodaje węzeł, na węźle go usuwa. Klawisze: I wstaw, D usuń, L linia, C krzywa, O gładki, S symetryczny, Z zamknij / otwórz, B rozdziel |
| Edycja otwartego SVG / DXF | Rozgrupuj go: każda linia staje się osobnym kształtem, a obraz dzieli się na osobne części; klik przesuwa, dwuklik edytuje węzły |
| Edycja węzłów dowolnego elementu | Dwuklik na nim (tekst, zawias albo wypełnienie: otwiera jego okno; węzły: Edytuj węzły na wstążce) |
| Kopiuj, wytnij, wklej | Ctrl+C / Ctrl+X / Ctrl+V (pod kursorem), Ctrl+Alt+V w miejscu, Ctrl+A zaznacz wszystko, Esc odznacz |
| Grupuj / Rozgrupuj | Ctrl+G / Ctrl+Shift+G (jak w Inkscape). Klik w jeden element grupy zaznacza całą grupę |
| Obrót, odbicie, łączenie (jak w Inkscape) | Ctrl+[ / Ctrl+] obrót o 90°; H / V odbicie; Ctrl++ suma, Ctrl+- różnica, Ctrl+* część wspólna, Ctrl+^ wykluczenie |
| Lista elementów | Pokazuje, co jest zaznaczone na stole; klik w wiersz (Ctrl / Shift: kilka) zaznacza na stole |
| Powiększenie | Kółko myszy przybliża; nie oddala bardziej niż cały stół |
| Przesuwanie i powiększanie widoku | Środkowy albo prawy przycisk myszy przesuwa widok; kółko przybliża |
| Prawy przycisk (kliknięcie) | Menu: na elemencie jego polecenia (Warstwa ▸ przenosi zaznaczone elementy na inną warstwę), na pustym stole Przesuń głowicę tutaj |

W KDE Plasma 5 Alt+przeciąganie domyślnie przesuwa okna. Zmienisz to w
Ustawieniach systemowych → Zarządzanie oknami → Zachowanie okien → Działania
okien. W Plasmie 6 okna przesuwa się klawiszem Meta.

## Zgłaszanie problemów

W Kerfly wybierz **Pomoc → Zgłoś problem na GitHubie…** (albo przycisk **Zgłoś
błąd**). Kerfly zapisze raport diagnostyczny (ustawienia, autotest i dziennik
tego, co poszło do lasera) i otworzy
[formularz zgłoszenia](https://github.com/cyryllo/Kerfly/issues/new/choose) z
wpisaną wersją, systemem i płytą. Przeciągnij plik raportu do formularza. Są
formularze dla problemów z laserem (złe miejsce, moc albo prędkość), innych
błędów, pomysłów na funkcje i poprawek tłumaczeń. Formularze są po angielsku,
ale **zgłoszenie możesz napisać po polsku**.

## Zasady podpisywania kodu

Instalator dla Windows nie jest jeszcze podpisany cyfrowo, więc przy pierwszym
uruchomieniu Windows SmartScreen może ostrzec (Więcej informacji → Uruchom
mimo to). Podpisywanie pojawi się, gdy projekt będzie bardziej znany.
Instalatory są budowane z tego repozytorium przez GitHub Actions, tylko z
wydań zatwierdzonych przez członka zespołu. Autorzy i
recenzenci zmian: [członkowie projektu](https://github.com/cyryllo/Kerfly/graphs/contributors);
zatwierdzający: [cyryllo](https://github.com/cyryllo) (właściciel). Prywatność:
Kerfly raz dziennie pyta GitHuba o nową wersję (Preferencje → Zaawansowane
wyłącza to) i nic więcej nie wysyła; zobacz
[politykę prywatności](https://cyryllo.github.io/Kerfly/pl/privacy.html).

## Wsparcie projektu

Ten program jest darmowy i otwarty, i taki zostanie. Jeśli Ci się przydaje, możesz postawić mi kawę. Wpłaty pomagają opłacić serwery i domeny oraz kupić sprzęt do testów.

[![Postaw mi kawę](https://img.shields.io/badge/Postaw_mi_kaw%C4%99-buycoffee.to-F2A33A?style=for-the-badge)](https://buycoffee.to/cyryllo)

Link: https://buycoffee.to/cyryllo

Możesz też pomóc Kerfly się rozwijać:

- **Używaj go i zgłaszaj, co nie działa** albo czego brakuje (opis wyżej).
  Każde zgłoszenie zamienia się w test, więc ten sam błąd nie wraca.
- **Mów o nim innym**: na grupach i forach, i temu, kto sprzedał Ci laser.
- **Przetestuj go ze swoją maszyną i płytą**, zwłaszcza z płytami jeszcze
  niepotwierdzonymi (M3 Plus i inne) i na macOS.
- **Popraw tłumaczenie** albo dodaj nowy język.
- **Producenci, sprzedawcy i sklepy z laserami: jestem otwarty na
  współpracę**: testy Kerfly z Waszymi maszynami i nowymi płytami, gotowe
  ustawienia materiałów, polecanie Kerfly klientom albo Wasz własny pomysł.
  Kontakt przez mój profil na GitHubie,
  [@cyryllo](https://github.com/cyryllo).

## Licencja

Kerfly jest wolnym oprogramowaniem na licencji **GNU General Public License w
wersji 3 lub późniejszej** (GPL-3.0-or-later). Zobacz [LICENSE](LICENSE).

- Copyright (C) 2017–2026 Scorch: oryginalny K40 Whisperer.
- Copyright (C) 2026 Kerfly contributors: zmiany wprowadzone w tym forku.

Niektóre pliki pochodzą z innych projektów i mają własne informacje o
licencji. [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) wymienia każdy
plik, jego autora i licencję.

Ten program steruje laserem. Jest dostarczany BEZ JAKIEJKOLWIEK GWARANCJI
(zobacz punkty 15–16 licencji GPL). Nigdy nie zostawiaj pracującego lasera bez
nadzoru.

---

Kerfly jest niezależnym forkiem [K40 Whisperera](https://www.scorchworks.com/K40whisperer/k40whisperer.html)
autorstwa Scorcha, który napisał jego rdzeń sterowania laserem. Nie jest ze
Scorchem związany ani przez niego popierany; problemy z Kerfly zgłaszaj tutaj.
Dla programistów (uruchamianie ze źródeł, testy, tłumaczenia, paczki):
[DEVELOPMENT.md](DEVELOPMENT.md) (po angielsku).
