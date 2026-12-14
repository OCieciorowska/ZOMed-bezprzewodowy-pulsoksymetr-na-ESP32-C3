# ZOMed: bezprzewodowy pulsoksymetr na ESP32-C3

Bezprzewodowy moduł pomiaru saturacji krwi tlenem (SpO₂) i tętna (BPM), zasilany akumulatorem Li-Pol. Wyniki są wyświetlane na ekranie OLED i przesyłane przez **Bluetooth Low Energy (BLE)** do aplikacji desktopowej **ZOMed**, która pokazuje je w czasie rzeczywistym.

Projekt zrealizowany w ramach kursu *Zespołowy Projekt Konstrukcyjny* na Politechnice Wrocławskiej.

## Spis treści

- [Jak to działa](#jak-to-działa)
- [Sprzęt](#sprzęt)
- [Schemat połączeń](#schemat-połączeń)
- [Struktura repozytorium](#struktura-repozytorium)
- [Uruchomienie firmware'u](#uruchomienie-firmwareu)
- [Uruchomienie aplikacji ZOMed](#uruchomienie-aplikacji-zomed)
- [Protokół komunikacji (BLE)](#protokół-komunikacji-ble)
- [Pobór mocy i czas pracy](#pobór-mocy-i-czas-pracy)
- [PCB i obudowa](#pcb-i-obudowa)
- [Status projektu](#status-projektu)
- [Autorzy](#autorzy)
- [Podziękowania i licencje](#podziękowania-i-licencje)

## Jak to działa

Czujnik MAX30102 zawiera dwie diody LED (czerwoną ok. 660 nm i podczerwoną ok. 880 nm) oraz fotodetektor. Oksyhemoglobina i deoksyhemoglobina inaczej pochłaniają te dwie długości fali, a przy każdym uderzeniu serca zmienia się objętość krwi w palcu, co daje pulsujący sygnał (składowa AC) na tle składowej stałej (DC).

Saturację wyznacza się ze współczynnika R:

```
R = (AC_czerwone / DC_czerwone) / (AC_podczerwone / DC_podczerwone)
SpO2 ≈ A − B · R
```

Współczynniki A i B pochodzą z kalibracji (tutaj: z biblioteki `hrcalc`).

**Przebieg działania programu (`firmware/main.py`):**

1. Po podaniu zasilania ESP32-C3 uruchamia BLE i zaczyna rozgłaszać się jako **`ZOMed-Pulse`**.
2. Inicjalizuje magistralę I²C (SCL = GPIO7, SDA = GPIO6, 400 kHz), ekran OLED SSD1306 128×64 i czujnik MAX30102.
3. W pętli głównej sprawdza poziom sygnału IR. Poniżej progu **10000** uznaje, że nie ma palca, i wyświetla prośbę o jego przyłożenie.
4. Po wykryciu palca zbiera bufor **200 próbek** RED i IR, a `hrcalc.calc_hr_and_spo2` wylicza tętno i SpO₂ wraz z flagami poprawności.
5. Poprawny wynik jest wyświetlany na OLED, a jeśli aplikacja jest połączona, wysyłany jako powiadomienie BLE.
6. Przy niepoprawnym pomiarze na ekranie pojawia się komunikat „Błąd pomiaru”. Nieobsłużony wyjątek jest wypisywany na OLED i w konsoli.
7. Po rozłączeniu klienta urządzenie automatycznie wznawia rozgłaszanie.

## Sprzęt

| Element | Rola |
|---|---|
| Seeed Studio XIAO ESP32-C3 | mikrokontroler, BLE |
| MAX30102 | czujnik tętna i SpO₂ (I²C) |
| Wyświetlacz OLED 0,96" SSD1306 (I²C) | podgląd wyników |
| Akumulator Li-Pol Akyga 550 mAh, 3,7 V | zasilanie |
| Ładowarka (moduł TP4056, USB-C) | ładowanie ogniwa |
| Przetwornica step-up MT3608 | podniesienie napięcia z akumulatora |
| Przełącznik suwakowy | włączanie urządzenia |

Orientacyjny koszt części: ok. 80 zł.

> **Uwaga:** układ nie ma zarządzania zasilaniem (power-path), więc ładowanie i praca odbywają się jednocześnie, a akumulator jest stale obciążany.

## Schemat połączeń

MAX30102 i ekran OLED są podłączone do wspólnej magistrali I²C ESP32-C3:

| Sygnał | Pin XIAO ESP32-C3 | GPIO |
|---|---|---|
| SDA | D4 | 6 |
| SCL | D5 | 7 |

Zasilanie modułów pochodzi z wyjścia przetwornicy MT3608 / pinów zasilania mikrokontrolera, zgodnie ze schematem elektrycznym.

<!-- Wstaw obrazy po dodaniu ich do repo:
![Schemat blokowy](hardware/schemat_blokowy.png)
![Schemat elektryczny](hardware/schemat_elektryczny.png)
-->

## Struktura repozytorium

```
.
├── firmware/          # kod na ESP32-C3 (MicroPython)
│   ├── main.py
│   ├── hrcalc.py     #[doug-burrell/max30102](https://github.com/doug-burrell/max30102)
│   ├── max30102.py  #[MAX30102 MicroPython driver (n-elia)](https://github.com/n-elia/MAX30102-MicroPython-driver)
│   └── ssd1306.py    #MicroPython repo
├── app.py               # aplikacja desktopowa ZOMed (Python, CustomTkinter, Bleak)
├── diagrams.png          # schematy
            
```

> Dostosuj ten układ do faktycznej zawartości repozytorium.

## Uruchomienie firmware'u

### Wymagania

- płytka XIAO ESP32-C3 z wgranym [MicroPythonem](https://micropython.org/download/ESP32_GENERIC_C3/) (z obsługą modułu `bluetooth`)
- pliki `max30102.py`, `ssd1306.py` i `hrcalc.py` w katalogu głównym systemu plików płytki
- narzędzie do wgrywania plików, np. [Thonny](https://thonny.org/) lub `mpremote`

### Wgranie plików

```bash
mpremote connect auto cp firmware/main.py :main.py
mpremote connect auto cp firmware/hrcalc.py :hrcalc.py
mpremote connect auto cp firmware/max30102.py :max30102.py
mpremote connect auto cp firmware/ssd1306.py :ssd1306.py
```

Po restarcie `main.py` uruchomi się automatycznie. Na ekranie pojawi się nazwa urządzenia BLE (`ZOMed-Pulse`). Konfiguracja Wi-Fi nie jest potrzebna.

## Uruchomienie aplikacji ZOMed

Aplikacja desktopowa napisana w Pythonie z użyciem [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (interfejs) i [Bleak](https://github.com/hbldh/bleak) (komunikacja BLE).

### Wymagania

- Python 3.9+
- komputer z działającym Bluetooth 4.0+ (BLE)

### Instalacja i uruchomienie

```bash
cd app
pip install customtkinter bleak
python main.py
```

> Jeśli plik z aplikacją nazywa się inaczej niż `main.py`, popraw komendę. Warto też dodać plik `requirements.txt` z zależnościami.

### Jak działa

- Aplikacja sama skanuje otoczenie i łączy się z urządzeniem o nazwie **`ZOMed-Pulse`** (lub o usłudze UART o podanym wyżej UUID). Nie trzeba wpisywać żadnego adresu.
- Po połączeniu subskrybuje powiadomienia z charakterystyki TX, składa odebrane fragmenty w linie i wyświetla tętno oraz SpO₂ na dwóch kartach.
- Wskaźnik w prawym górnym rogu pokazuje stan połączenia (czerwony: brak, zielony: połączono). Po rozłączeniu aplikacja automatycznie próbuje połączyć się ponownie.
- Wykres EKG na dole to **animacja poglądowa** dopasowana tempem do aktualnego tętna. To nie jest rzeczywisty sygnał z czujnika.
- Urządzenie wysyła tylko poprawne wyniki. Podczas braku palca lub błędu pomiaru aplikacja zachowuje ostatnio wyświetlone wartości (na początku pokazuje `--`).

### Rozwiązywanie problemów

- **Aplikacja nie znajduje urządzenia:** upewnij się, że Bluetooth jest włączony, a płytka zasilona i rozgłasza się (na OLED widać komunikat startowy).
- **Windows / macOS:** przy pierwszym uruchomieniu system może poprosić o zgodę na dostęp do Bluetooth.
- **Linux:** wymagany jest działający BlueZ.

## Protokół komunikacji (BLE)

Urządzenie implementuje usługę typu **Nordic UART Service (NUS)**:

| Element | UUID | Właściwości |
|---|---|---|
| Usługa | `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` | |
| TX (urządzenie → komputer) | `6E400003-B5A3-F393-E0A9-E50E24DCCA9E` | odczyt, powiadomienia |
| RX (komputer → urządzenie) | `6E400002-B5A3-F393-E0A9-E50E24DCCA9E` | zapis (obecnie nieużywane) |

Po każdym poprawnym pomiarze urządzenie wysyła powiadomienie z jedną linią tekstu zakończoną znakiem nowej linii:

```
tętno,saturacja\n
```

Przykład: `76,98` oznacza 76 BPM i SpO₂ = 98 %.

## Pobór mocy i czas pracy

| Komponent | Pobór |
|---|---|
| Wyświetlacz OLED | 14 mA |
| MAX30102 | 10 mA |
| MT3608 | 2 mA |
| XIAO ESP32-C3 (szczyt, aktywne radio) | 200 mA |
| **Suma** | **226 mA ≈ 0,75 W** |

Przy sprawności przetwornicy 85 % pobór z akumulatora wynosi ok. 238 mA, co daje szacunkowy czas pracy **ok. 2,3 h** na ogniwie 550 mAh.

To oszacowanie najgorszego przypadku (szczytowy pobór przy ciągłym Wi-Fi). Ponieważ firmware korzysta z BLE, który zużywa znacznie mniej energii, rzeczywisty czas pracy powinien być dłuższy. Wymaga to jednak pomiaru.

## PCB i obudowa

- Projekt płytki wykonano w Autodesk Fusion. Do zamówienia prototypu potrzebne są pliki Gerber (eksport z Fusion).
- Płytkę można zamówić m.in. w: [Bazeko](https://bazeko.pl/plytki-jednostronne-pcb-2/), [TS PCB](https://tspcb.pl/), [Torabi](https://torabi.pl/pl/pcb/).
- Wstępny projekt obudowy zakłada półkę na płytkę i moduły, osobną półkę na akumulator, otwór na palec, ekran i przycisk na górze oraz otwór USB-C w ściance bocznej.

## Status projektu

- [x] pomiar tętna i SpO₂ na prototypie (płytka stykowa)
- [x] wyświetlanie wyników na OLED
- [x] przesyłanie wyników do komputera przez BLE
- [x] projekt PCB
- [x] interfejs graficzny aplikacji ZOMed
- [ ] wykonanie PCB i montaż
- [ ] obudowa
- [ ] kalibracja współczynników A i B

> **Uwaga:** urządzenie jest projektem edukacyjnym i **nie jest wyrobem medycznym**. Nie należy go używać do diagnostyki ani podejmowania decyzji zdrowotnych.

## Autorzy

- Marianna Gawlicka
- Aleksandra Cieciorowska
- Zuzanna Kubicka

Politechnika Wrocławska, kurs *Zespołowy Projekt Konstrukcyjny*, 2026.

## Podziękowania i licencje

- `hrcalc.py`: algorytm wyznaczania tętna i SpO₂ pochodzi z repozytorium [doug-burrell/max30102](https://github.com/doug-burrell/max30102) (kod na Raspberry Pi). Według jego autorów kod bazuje na [vrano714/max30102-tutorial-raspberrypi](https://github.com/vrano714/max30102-tutorial-raspberrypi), a ten z kolei jest portem na Pythona referencyjnego projektu Maxim Integrated dla Arduino UNO: [MaximIntegratedRefDesTeam/RD117_ARDUINO](https://github.com/MaximIntegratedRefDesTeam/RD117_ARDUINO/). Plik wykorzystujemy bez zmian w algorytmie.
- `max30102.py`: sterownik czujnika, prawdopodobnie [MAX30102 MicroPython driver (n-elia)](https://github.com/n-elia/MAX30102-MicroPython-driver). Sprawdź licencję w jego repozytorium i skopiuj ją do `firmware/`.
- `ssd1306.py`: sterownik wyświetlacza OLED, źródło i licencję (zwykle pochodzi z repozytorium MicroPython).
- Obsługa BLE (usługa UART i `advertising_payload`) wzorowana jest na przykładach z repozytorium MicroPython (licencja MIT): sprawdź i dopisz, jeśli kod pochodzi stamtąd.
- Licencja własnego kodu: **uzupełnij** (np. MIT).
