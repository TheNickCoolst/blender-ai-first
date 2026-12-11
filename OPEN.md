# Offene Punkte

Stand: 10. Dezember 2026. `main` hat die Wellen 21 bis 39 sowie die ersten Film-Findings
(PR #140 und #141). GitHub Actions (`tests` und `lint`) laufen wieder grün auf `main`.
Was jede Welle bringt, steht in [ROADMAP.md](ROADMAP.md).
Alle 210 Ideen mit Nummer, Welle und Stand: [IDEAS.md](IDEAS.md).

Regel für jede Welle: Sie kommt erst auf den Branch, wenn die vorige gepusht ist und die volle
Suite (`tests/run_all.py`) auf Blender 5.3, 5.2, 4.5, 4.4 und 4.2 grün ist. Die Wellen laufen
streng nacheinander.

## Offene Pull Requests (Auswahl)

- **#143** (`claude/blender-in-tree`): Blender 5.2.5 Source direkt im Repo (`blender/`)
- **#142** (`film-findings-2`): weitere Fixes aus der Filmproduktion
- **#137–#139**: `W motion-cut`, `frame()` ohne Kamera, `imgstats --at X Y`
- **#18**: Fix für flaky Wrong-Token-Check in `test_server`
- **#8** (Draft, veraltet): `kit.py`-Split auf altem `wave22`-Branch (sollte neu auf `main` aufgesetzt werden)

## Fertig, aber noch nicht vollständig gemergt

| Welle | Ideen | Inhalt | Stand |
|---|---|---|---|
| 40 | 168 bis 177 | Das Bild beurteilt: `relief()`, `reference()`, `silhouette()`, `match_camera()`; `critique` findet Clipping, eine Farbe, leeres Bild, Rauschen; `imgstats` misst Rauschen; `check` findet `W flicker-region`; `angle A B [C]`; Ziel einer Lampe oder Kamera auch als Name | teilweise über PRs/Branches auf GitHub; Rest noch lokal |
| 41 | 178 bis 187 | Zahlen, die vergleichen, und weniger Tokens: `imgstats --at`, `scene --diff`, `--terse`, Beispiele unter `help NAME`, `explain`, Fehler mit korrigierter Zeile (`fix:`), `vars`, `stats --budget`, `try`/`if`/`unless`/`\|\|` in `do` | teilweise als PR (#139) offen; Rest lokal |
| 42 | 188 bis 197 | Erst probieren, dann tun: `run --dry`, `look --gray`, Jobs mit `--low`, `jobs --cancel all`, abgestürzte Jobs starten selbst neu, Fortschritt beim Baken, `checkpoint --prune`; Benchmark mit 24 Aufträgen nach Schwierigkeit und Verlauf | lokal auf `wave42` |

## Geplant

- **Welle 43 (Ideen 198 bis 207):**
  - Fuzzing des Kanals
  - `run_all.py` parallel
  - Coverage
  - wackelige Tests finden (jeden dreimal laufen lassen)
  - Tests unter CPU-Drosselung
  - CLAUDE.md-Varianten für andere Agenten
  - kurzes englisches README
  - Changelog aus den Commits
  - MCP-Server mit denselben Befehlen
  - GitHub Action: Prompt rein, Video raus
- **Danach (Ideen 208 bis 210):**
  - 208: Cloud-Rendering auf Kaggle-T4 (siehe unten)
  - 209: Webhook für fertige Videos
  - 210: die Szene als git-freundliches Textformat
- **Welle 44 (Vorschlag, nicht beschlossen):** was Agenten noch fehlt — `check --shots`.
  Erledigt: Ton in einem MP4 (`audio`, `check --audio`), die vier MCP-Fehler, alle 61 Befehle
  als MCP-Werkzeuge, `init --agent`, WAV-Ton (`audio`, `waveform`, `mix`, `sfx`), `film FILE`,
  `trim`/`cut`, `mix --loop`/`--duck`, die Presets (`preset`: Holz, Metall, Glas, Studiolicht,
  cinematisch) und `--json` für `scene`, `inspect`, `check`, `track` und `stats`.
  Begründung, Prüfungen und die übrigen Lücken:
  [docs/agent-needs.md](docs/agent-needs.md).

## Braucht deine Entscheidung

1. **Ideen 161 und 162 (Poly Haven, ambientCG: freie HDRIs und Texturen laden):**
   - Die Hosts `api.polyhaven.com`, `dl.polyhaven.org` und `ambientcg.com` sind in der
     Cloud-Umgebung „blender-ai-first“ freigegeben.
   - Der automatische Prüfer des Auto-Modus hat den ersten Download trotzdem blockiert.
   - Diese Ideen brauchen deine ausdrückliche Freigabe für Downloads von dort. Bis dahin
     sind sie zurückgestellt.
2. **Idee 208 (Cloud-Rendering mit Kaggle-T4):**
   - Der Kaggle-API-Schlüssel kommt nur über das sichere Formular der Umgebung, nie in den
     Chat oder eine Datei.
   - Die drei Kaggle-Tokens aus den Screenshots gelten als offengelegt. Bitte widerrufe sie
     bei Kaggle und erzeuge neue.
3. **PR #143 (`blender/` im Repo) & `kit.py`-Split:**
   - Entscheiden, ob der volle Blender-Source direkt im Repo liegt oder als Submodul/eigenes Repo.
   - Nach dem Merge von #137–#142 den `kit.py`-Split sauber auf `main` neu aufsetzen (PR #8 schließen).
4. **Sicherung verbliebener lokaler Commits (`wave40`–`wave42`):**
   - Prüfen, welche Commits noch nicht über PRs auf GitHub sind, und ggf. auf einen Backup-Branch pushen.

## Bekannte Grenzen der neuen Prüfungen

- **Rauschmessung (`imgstats`, `critique`):**
  - Sie misst das Korn dort, wo es am stärksten ist.
  - Sehr feine Texturen können als Rauschen zählen.
  - Der Wert ist ein Hinweis, kein Urteil.
- **`critique` und Leere:** Eine große leere Fläche ist nur ein Hinweis (`~`), kein Fehler.
  Freiraum kann gewollt sein.
- **`scene --diff`:** Es vergleicht nur mit Checkpoints, die mit dieser Version angelegt
  wurden. Ältere haben keinen Zahlenstand: dann `restore NAME` und neu `checkpoint NAME`.
- **`match_camera()`:**
  - Es dreht nur eine ruhende Kamera.
  - Die Brennweite bleibt.
  - Die Umrisse brauchen Alpha oder einen gleichmäßigen Hintergrund.
