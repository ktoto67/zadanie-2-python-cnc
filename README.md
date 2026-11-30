# Zadanie 2 – Python | CNC Posuv & Moment Studio (Artem Lavrishko)

Desktopová aplikácia v jazyku Python (`Tkinter` + `Matplotlib` + `NumPy`) s dizajnom inšpirovaným teplým technickým výkresom (*Warm Drafting Paper & Burnt Copper / Deep Petrol*), vytvorená podľa požiadaviek **Zadanie 2 – Python** a vzorcov z aplikácie Mendix pre **Artema Lavrishka**.

- **GitHub repozitár**: https://github.com/ktoto67/zadanie-2-python-cnc
- **Priame stiahnutie `.exe` (bez Pythonu)**: https://github.com/ktoto67/zadanie-2-python-cnc/raw/main/dist/Artem_Lavrishko_Zadanie2.exe

## Implementované vzorce z Mendixu

1. **01 · Posuv CNC ($v_f$) — Posuvová rýchlosť CNC frézy**
   - Vzorec: `vf = fz × z × n [mm/min]`
   - Popis: Výpočet pracovného posuvu CNC frézy na základe posuvu na zub `fz` `[mm/zub]`, počtu zubov nástroja `z` `[-]` a otáčok vretena `n` `[ot/min]`.
   - Predvolený rozsah poľa: `64` náhodných otáčok `n` v intervale `500 – 6000 ot/min` (pri `fz = 0.08 mm/zub`, `z = 4`, bezpečnostný limit `1500 mm/min`).

2. **02 · Krútiaci moment ($M_k$) — Krútiaci moment hriadeľa**
   - Vzorec: `Mk = (9550 × P × η / 100) / n [N·m]`
   - Popis: Výpočet krútiaceho momentu na hriadeli z prenášaného výkonu `P` `[kW]`, účinnosti prevodu `η` `[%]` a otáčok hriadeľa `n` `[ot/min]`.
   - Predvolený rozsah poľa: `64` náhodných otáčok `n` v intervale `300 – 3000 ot/min` (pri `P = 7.5 kW`, `η = 88.0 %`, bezpečnostný limit `80 N·m`).

## Splnenie požiadaviek zadania (body 1–6)

1. **Pole vstupných hodnôt** – Generuje sa pole s minimálne 50 náhodnými hodnotami (predvolene `64`, používateľ môže zvoliť ľubovoľný počet `>= 50`, vlastný interval `n min` / `n max` aj typ rozdelenia: `Rovnomerné`, `Normálne`, `CNC stupne`).
2. **Práca s poľom hodnôt** – Aplikácia vykonáva viac ako 2 operácie nad poľom:
   - zoradenie vzostupne (`Zoradiť ↑`) a zostupne (`Zoradiť ↓`),
   - zoradenie podľa absolútnej odchýlky od priemeru (`Podľa odchýlky`),
   - návrat k pôvodnému vygenerovanému poradiu (`Pôvodné poradie`),
   - výpočet detailnej štatistiky (`Minimum`, `Maximum`, `Priemer`, `Medián`, `Std. odch. (σ)`, `Q1 / Q3`) pre pôvodné aj vypočítané hodnoty.
3. **Výpočet** – Nad celým poľom vstupných hodnôt sa vypočíta vybraný vzorec z Mendixu (`vf` alebo `Mk`) s okamžitým prepočtom po úprave parametrov alebo výbere predvoľby frézy/pohonu.
4. **Graf a GUI** – Porovnávací graf v `Matplotlib` vykresľuje pôvodné aj vypočítané hodnoty v jednom grafe (3 režimy: `Porovnanie (Čiary)`, `Stĺpce + Krivka`, `Závislosť f(n) + Porovnanie`; prepínateľné `Dve osi Y`, `Normalizovať (%)`, `Kĺzavý priemer (MA-5)`, `Zobraziť limit` a zvýraznenie bodov po kliknutí v tabuľke). Grafické rozhranie v `Tkinter` obsahuje tlačidlá, vstupné polia, popisy, interaktívnu tabuľku s filtrami a kartu na výpočet vzorca pre ľubovoľné číslo s možnosťou `+ Pridať do poľa`.
5. **Kompilácia** – Aplikácia sa kompiluje cez `PyInstaller` do samostatného spustiteľného súboru `dist\Artem_Lavrishko_Zadanie2.exe`, ktorý funguje aj na počítači bez nainštalovaného Pythonu.
6. **Odovzdanie a obhajoba** – Projekt je nahraný na GitHub (https://github.com/ktoto67/zadanie-2-python-cnc) a odkaz na repozitár je uložený v súbore `lavrishko_artem.txt` pre Moodle.

## Rozšírená funkcionalita navyše

- Predvoľby frézovacích nástrojov (`MILLING_TOOL_PRESETS`) a pohonov (`DRIVE_PRESETS`).
- Kontrola bezpečnostného limitu s farebným vyhodnotením prekročení v grafe, tabuľke aj v stavových čipoch.
- Pridanie ľubovoľne vypočítaného bodu priamo do aktívneho poľa (`+ Pridať do poľa`).
- Export technickej správy do `.txt`, štruktúrovaný export dát a štatistiky do `.json` a uloženie grafu do `.png`.

## Štruktúra priečinka

- `main.py` – vstupný bod aplikácie a zapnutie High-DPI na Windows
- `studio_app.py` – hlavné grafické rozhranie (`Tkinter` + `Matplotlib`)
- `cnc_engine.py` – výpočtové jadro, predvoľby, generátor poľa, operácie s poľom, štatistika a exporty
- `theme.py` – farebná téma *Teplý výkresový papier & Medená / Petrol* a štýly `ttk`
- `test_studio.py` – jednotkové a integračné GUI testy (`unittest`)
- `requirements.txt` – zoznam závislostí (`numpy`, `matplotlib`, `pyinstaller`)
- `build_exe.py` / `build_exe.bat` – zostavenie samostatného `.exe` súboru (vrátane opravy `bpo-45711` pre Python 3.10.0)
- `lavrishko_artem.txt` – súbor na odovzdanie odkazu na GitHub cez Moodle

## Spustenie zo zdrojového kódu

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Spustenie testov

```powershell
.\.venv\Scripts\python.exe -m unittest test_studio.py -v
```

## Kompilácia `.exe` súboru

```powershell
.\build_exe.bat
```

Výsledný spustiteľný súbor sa vytvorí v `dist\Artem_Lavrishko_Zadanie2.exe`.
