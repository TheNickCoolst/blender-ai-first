# Offene Punkte

Stand: 20. Dezember 2026. `main` hat die Wellen 1 bis 39, Welle 40, Welle 42 (bis auf
`render ... --low`), Welle 43 (Ideen 198 bis 207) sowie 209 (`report` sendet an einen Webhook)
und 210 (`scene --text FILE`). Dazu die Token-Rotation (`rotate`, PR #163) und `diff-tokens`
(PR #162). Was jede Welle bringt, steht in [ROADMAP.md](ROADMAP.md).
Alle 210 Ideen mit Nummer, Welle und Stand: [IDEAS.md](IDEAS.md).

Regel für jede Welle: Sie kommt erst auf den Branch, wenn die vorige gepusht ist und die volle
Suite (`tests/run_all.py`) auf Blender 5.3, 5.2, 4.5, 4.4 und 4.2 grün ist. Die Wellen laufen
streng nacheinander.

## Noch nicht in `main`

- **Welle 41 (Ideen 178 bis 187):** `imgstats --at`, `scene --diff`, Beispiele unter `help NAME`,
  `fix:` in Fehlermeldungen, `vars`, `stats --budget` und `try`/`if`/`unless`/`||` in `do` sind
  in `main`. Es fehlen `--terse` und `explain` (und was von Welle 41 sonst nur lokal im
  Cloud-Container des Wellen-Agenten lag).
- **Welle 42 (Ideen 188 bis 197):**   `look --gray`, `run --dry`, `jobs --cancel all`, `render ... --missing` (was ein
  abgestürzter Job offen ließ, nachholen), Fortschritt beim Baken und `checkpoint --prune`
  sind in `main`. Es fehlt `--low` für Jobs (die Priorität gibt es nur über
  `BLENDER_AI_FIRST_JOB_PRIORITY`) und ein Benchmark mit 24 Aufträgen.
- **Ideen 161 und 162 (Poly Haven, ambientCG):** Downloads brauchen Nicks Freigabe (siehe
  unten).
- **Idee 208 (Kaggle-T4):** braucht einen neuen Kaggle-Schlüssel (siehe unten).

## Offene Pull Requests

- **#150 bis #159:** die Wellen 44 bis 53 (Extensions-Pakete, Ideen 211 bis 310 in #152,
  Look-Dev, Kamera/Schnitt, Rig/Animation, Pipeline/USD/S3, Test-Trim-Reste).
- **#172 bis #175:** Fehlerbehebungen an den Tests und am Kanal (fehlende Test-Helfer,
  Token-Rotation-Test, `rotate` in `test_server`/`doctor`, Socket-Schluss bei aufgegebenen
  Clients).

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
3. **Wellen 44 bis 53 (PRs #150 bis #159):** entscheiden, welche davon auf `main` sollen; die
   Ideen 211 bis 310 in #152 sind nur die Liste, die Extensions-Pakete bauen darauf auf.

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
- **`scene --text FILE`:** Gelesen wird nur, was die Datei selbst nennt (Zahlen je Objekt und
  Material); es ist ein Stand zum Vergleichen in git, kein Ersatz für `save`.
