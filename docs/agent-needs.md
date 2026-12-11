# Was KI-Agenten noch fehlt

Stand: 10. Dezember 2026. Ein Vorschlag, nicht beschlossen. Gehört zu [OPEN.md](../OPEN.md).

Das Werkzeug ist für **eine** Szene fast vollständig: bauen, sehen, prüfen, rendern, liefern.
Die nächsten Lücken liegen dort, wo ein Agent nicht sehen kann (Ton), wo er keine Shell hat
(MCP) und wo aus mehreren Szenen ein Film wird.

## Wie ich geprüft habe

- `python3 client.py help`: ein kurzer Kern (1.109 Zeichen), mit Befehlsliste und Themen 1.799
  Zeichen, etwa 450 Tokens. Der volle Nachschlageteil (682 Zeilen, 53.910 Zeichen) kommt nur
  auf Abruf. Das ist gut so. `help` braucht keine Kürzung.
- `client.py` hat 61 Befehle. `mcp_server.py` hat 62 Werkzeuge und einen Prompt.
- `qc.py` prüft Ton nur auf Anfrage (`check --audio`); `bpy.data.sounds` steht sonst nur in der Prüfung auf fremde Dateien.
- `video --audio` und `concat --audio` nehmen je genau eine Datei.
- `clientlib.py` kennt kein `--terse` und kein `explain`. `IDEAS.md` und `OPEN.md` führen beide
  als fertig, aber nur lokal. `do` kennt `try` und `||`, aber nicht `if`/`unless`.
- `init` schreibt drei Dateien: `client.py`, `CLAUDE.md`, `.claude/settings.json`.
- `server.py` hat einen `namespace` für alle Verbindungen. Zwei Clients teilen Szene und
  Variablen, ohne Besitz.
- **Nicht geprüft:** ein Lauf mit Blender. `bpy` fehlt in dieser Umgebung. Alle Aussagen unten
  kommen aus dem Code und aus `help`, nicht aus einem Render.

## Die Lücken

Die Tabelle sortiert nach Wirkung. Die Reihenfolge der Arbeit steht in „Welle 44“.
Aufwand: S ein Tag, M einige Tage, L eine ganze Welle.

| # | Lücke | Für wen | Aufwand | Wirkung |
|---|---|---|---|---|
| 1 | Der Agent hört nichts (WAV erledigt) | jede Film- und Tonarbeit | M | hoch |
| 2 | MCP: 61 von 61 Befehlen (erledigt) | Claude Desktop, Cursor, Windsurf | S | mittel |
| 3 | Welle 41 ist fertig, aber nicht in `main` | alle, vor allem kleine Modelle | S | hoch |
| 4 | `init` für jeden Agenten (erledigt) | jeder neue Arbeitsordner | S | hoch |
| 5 | Ein Film ist ein Projekt (erledigt) | lange Filme, mehrere Szenen | M | hoch |
| 6 | Keine Kontinuitätsprüfung über Shots | Filme mit Figuren und Requisiten | S | mittel |
| 7 | Ein Foto kann keine Textur projizieren | Produkt, Architektur, Etiketten | M | mittel |
| 8 | Keine Sicherheitsgrenze für fremden Code | Betrieb als Dienst | M | Entscheidung |
| 9 | Zwei Agenten, eine Szene: kein Besitz | Orchester aus mehreren Agenten | S | klein |
| 10 | Kein Vergleich mit einem Referenzvideo | Kundenwunsch „so wie das“ | L | später |

### 1. Der Agent hört nichts

**Erledigt am 11. Dezember 2026 (WAV und MP4).** `audio FILE` liest Dauer, Rate, Kanäle, Peak,
RMS, Stille und Clipping; `E` heißt ein Defekt. Bei einem MP4 liest `audio` die Spur aus dem
Container: fehlt sie, ist das E; endet sie vor dem Bild, ist das E. Mit ffmpeg prüft es auch
Clipping. `check --audio [FILE]` prüft in Blender dieselben Fälle, die Spur wird mit Audaspace
dekodiert. `waveform FILE OUT.png` zeigt die Welle als Bild. `mix` legt WAVs zusammen, `sfx`
macht neun Effekte. Alles außer `check --audio` läuft ohne Blender; MP4-Clipping in `audio`
braucht ffmpeg, sonst meldet `audio` E `audio-unchecked`.

**Rest.** `music()` macht eine WAV-Datei mit Stimmung und Hintergrund (Regen, Wind, Grillen,
Vögel). `video --audio FILE` legt genau eine Datei unter das Bild, `concat --audio` ebenso.
Sprache kommt nur als fertige Datei des Nutzers. `check --audio` meldet eine fehlende Spur;
`audio` und `check` prüfen sie auch in einem MP4.

**Prüfung.** [tests/test_audio.py](../tests/test_audio.py) prüft Lesen und Schreiben, Mischen,
Effekte, das Wellenbild, die Analyse und die MP4-Spurdaten ohne Blender.
[tests/test_qc.py](../tests/test_qc.py) prüft `check --audio` mit Blender: sauber, fehlend, zu
kurz und Clipping.

**Warum zuerst.** Ton ist die einzige Sinneslücke. Bilder prüft das Werkzeug mit vielen
Befehlen (`look`, `imgstats`, `diff`, `critique`, `check`); Ton jetzt mit `audio`, `waveform`
und `check --audio`, auch in einem MP4.

### 2. MCP: 61 von 61 Befehlen

**Behoben am 10. Dezember 2026.** Vier Fehler im Aufbau sind repariert. So sahen sie aus:

| Fehler | Aufruf vorher | Ergebnis |
|---|---|---|
| `--name` stand hinter dem Befehl | `scene --name foo` | `unrecognized arguments`, Exit 2 |
| `blender_load` rief `load` | `client.py load x.blend` | `unknown command load`, Exit 2 |
| `blender_video` schickte `--audio` ohne Datei | `video out/frames out/a.mp4 --audio` | Exit 2 |
| `blender_look` schickte `--camera` | `look out/a.jpg --camera Cam` | Exit 2 |

`--name` ist eine globale Option und steht jetzt vor dem Befehl. `client.py load FILE` ist ein
neuer Befehl: er öffnet eine `.blend`-Datei, das Gegenstück zu `save`. `blender_video` nimmt
`audio` als Pfad, `blender_look` hat kein `--camera` mehr.

**Ergänzt am 10. Dezember 2026.** Zehn Werkzeuge: `blender_still`, `blender_export`,
`blender_deliver`, `blender_report`, `blender_visible`, `blender_measure`, `blender_imgstats`,
`blender_diff`, `blender_pick`, `blender_preview`. `still`, `preview` und `diff` hängen das Bild
inline an, wie `blender_look`.

**Ergänzt am 10. Dezember 2026.** Die übrigen 18: `stats`, `track`, `simulate`, `concat`,
`thumbnail`, `inbetween`, `grade`, `import`, `init`, `criteria`, `shotlist`, `storyboard`,
`reset`, `vars`, `gc`, `history`, `replay`, `restart`.

**Jetzt.** `mcp_server.py` hat 62 Werkzeuge. `blender_cmd` nimmt jeden Befehl roh; die anderen
61 decken alle 61 Befehle des Clients. `storyboard`, `thumbnail`, `grade` (ein Bild) und
`waveform` hängen das Bild inline an; `include_image: false` lässt es weg.

**Kosten.** `tools/list` zeigt standardmäßig 27 Kernwerkzeuge (12.7 KB, rund 3.200 Tokens). Mit
`BLENDER_AI_FIRST_MCP_TOOLS=all` kommen alle 62 (30 KB, rund 7.700 Tokens). Jedes Werkzeug ist
auch dann aufrufbar, wenn es nicht in der Liste steht.

**Prüfung.** `tests/test_mcp.py` läuft ohne Blender. Es schickt jedes erzeugte Argument durch
die Argparse des Clients und prüft, dass kein Befehl ohne Werkzeug bleibt.

### 3. Welle 41 zu Ende bringen

**Heute.** `OPEN.md` sagt: `--terse`, `explain`, Beispiele unter `help NAME` und `if`/`unless`
in `do` sind „lokal“ fertig. In `clientlib.py` gibt es keinen Treffer für `terse` oder `explain`.

**Folge.** Jeder Schritt kostet mehr Tokens als nötig. Ein kleines Modell bekommt keine kurze
Erklärung, was ein Schritt getan hat.

**Vorschlag.** Zuerst die lokalen Commits sichern und auf `main` setzen, dann die Suite auf
5.3, 5.2, 4.5, 4.4 und 4.2. Das ist die billigste Verbesserung in dieser Liste.

### 4. `init` für jeden Agenten

**Erledigt am 10. Dezember 2026.** `init --agent claude|gemini|cursor|copilot|codex|all`
schreibt `client.py` und den Leitfaden des Agenten: `CLAUDE.md` mit `.claude/settings.json`,
`GEMINI.md`, die Cursor-Regel, die Copilot-Anleitung oder `AGENTS.md`. Für Claude Code kommt
`.mcp.json` dazu, für Cursor `.cursor/mcp.json`.

**Vorher.** `init` schrieb nur die drei Dateien für Claude Code. Ein neuer Ordner für Gemini,
Cursor, Copilot oder Codex bekam die falsche Anleitung und keine MCP-Verbindung.

**Prüfung.** [tests/test_init.py](../tests/test_init.py) prüft die Dateien je Agent und die
beiden MCP-Konfigurationen. Der Test braucht keinen Blender.

### 5. Ein Film ist ein Projekt (erledigt)

**Erledigt am 11. Dezember 2026.** `film FILE` liest Bildrate, Größe, Musik, Szenen und Abnahme
aus einer YAML- oder JSON-Datei. `film FILE --plan` zeigt Szenen, Längen und Zieldatei, ohne zu
rendern. `film FILE` baut jede Szene, setzt Bildrate, Größe und Bereich, rendert sie, macht je
Szene ein Video und hängt sie mit der Musik zusammen. `length` und `no E` prüfen die Abnahme.

```yaml
fps: 24
size: [1280, 720]
music: out/music.wav
scenes:
  - file: out/kitchen.yaml
    seconds: 6
  - file: out/street.yaml
    seconds: 6
accept:
  - length 12 s
  - no E
```

**Prüfung.** [tests/test_film.py](../tests/test_film.py) prüft Datei, Plan, Schritte und Fehler
ohne Blender. Ein echter Lauf mit zwei Szenen fehlt; hier gibt es kein bpy.

**Risiko.** Ein Schritt darf 100 s dauern. Darum baut und rendert jede Szene als eigener
Schritt; der Befehl ist dann eher wie `render` als wie `run`.

### 6. Kontinuität über Shots

**Heute.** `check` findet `W cut-jump` (zwei Kameras zu nah beieinander) und `W subject-lost`
(das Motiv läuft aus dem Bild). Es prüft nicht, ob eine Figur oder ein Auto zwischen zwei Shots
gleich groß und gleich farbig bleibt.

**Vorschlag.** `check --shots`: Für jedes Motiv, das in zwei oder mehr Shots vorkommt, die
Skalierung des Objekts und die zwei häufigsten Materialfarben vergleichen. Bei über 10 %
Unterschied: `W continuity` mit beiden Shot-Namen. Motive mit `posture()` oder `gait()`
überspringen: Sitzen und Laufen ändern die Höhe gewollt.

**Prüfung.** Eine Figur, zwischen zwei Shots um 1,2 skaliert, ergibt `W continuity`; eine
sitzende Figur nicht.

### 7. Ein Foto kann keine Textur projizieren

**Heute.** `decal()` klebt ein Bild auf die nächste Fläche. `texture(..., projection="BOX")`
braucht keine UV-Karte. `match_camera()` dreht die Kamera auf ein Foto. Ein Etikett über eine
gewölbte Fläche ziehen kann der Agent nicht.

**Vorschlag.** `project_texture(target, image, cam=None, mix=None)` mit dem UV-Project-Modifier
von Blender, aus der Szene-Kamera oder einer eigenen. Dazu `image_plane(path, width=...)` für
eine Rückwand im richtigen Maßstab.

**Prüfung.** Ein Schachbrett auf eine schräge Fläche projiziert, gerendert, mit `imgstats --at`
die Farben an zwei Punkten geprüft.

### 8. Keine Sicherheitsgrenze für fremden Code

**Heute.** `README.md` sagt es selbst: der Kanal ist keine Sicherheitsgrenze. `start --sandbox`
ist ein Riegel gegen Versehen. Wer das Token hat, führt beliebigen Code aus. Das ist für einen
Dienst, der fremde Aufträge annimmt, die wichtigste offene Frage.

**Vorschlag.** Kein Versprechen in-process. Stattdessen:

- ein geprüftes Container-Rezept: `--network none`, read-only, `--memory`, `--pids-limit`,
  eigener Benutzer, nur `out/` beschreibbar;
- `start --sandbox --strict`: zusätzlich kein `open()` außerhalb des Sitzungsordners und keine
  Ressourcen ohne Grenze;
- ein Test, der Netz, `/etc/passwd` und einen Fork-Versuch versucht und scheitern sieht.

**Entscheidung nötig.** Ob das Werkzeug als Dienst angeboten wird. Wenn nein: nur Dokumentation.

### 9. Zwei Agenten, eine Szene: kein Besitz

**Heute.** Schritte laufen nacheinander auf dem Hauptthread. Aber ein `namespace` gilt für alle
Verbindungen: Zwei Clients teilen Variablen, und wer zuletzt schreibt, gewinnt. `--name` trennt
nur ganze Blender.

**Vorschlag.** `claim NAME` setzt einen Besitzer für die Sitzung; ein zweiter Client bekommt
eine Warnung mit dem Besitzer und `--force`. `who` sagt den Besitzer. Klein, nur nötig, wenn
ein Orchester aus mehreren Agenten gebaut wird.

### 10. Kein Vergleich mit einem Referenzvideo

**Heute.** `reference()` vergleicht den Umriss mit einem Foto. Ein Kunde, der ein Video als
Vorlage gibt, bekommt nur `sheet` und die Augen des Agenten.

**Vorschlag.** `reference --video CLIP` vergleicht je Sekunde den Umriss und den Schnittrhythmus.
Aufwand L. Nicht in Welle 44.

## Welle 44 (Vorschlag)

| Schritt | Inhalt | Dateien | Prüfung |
|---|---|---|---|
| 1 | Welle 41 mergen: `--terse`, `explain`, Beispiele, `if`/`unless` | `clientlib.py`, `kit.py` | Suite auf 5 Versionen |
| 2 | erledigt: MCP-Fehler repariert, alle 61 Befehle als Werkzeuge | `mcp_server.py` | `tests/test_mcp.py` |
| 3 | erledigt: `init --agent` | `clientlib.py`, `docs/mcp.md` | `tests/test_init.py` (neu) |
| 4 | erledigt (WAV): `mix`, `sfx`, `waveform`, `audio` | `soundlib.py` (neu), `clientlib.py`, `kit.py` | `tests/test_audio.py` (neu) |
| 5 | erledigt: `film FILE` | `clientlib.py`, `kit.py` | `tests/test_film.py` (neu) |
| 6 | `check --shots`, `W continuity` | `qc.py` | `tests/test_qc.py` |

Reihenfolge: billig zuerst. 1 und 2 brauchen keinen neuen Denkansatz. 3 macht jeden neuen
Arbeitsordner richtig. 4 schließt die größte Sinneslücke. 5 und 6 machen Filme prüfbar.

## Was ich nicht bauen würde

- **Kein LLM im Werkzeug.** Der Agent bringt sein Modell mit. Ein Aufruf hier wäre ein zweiter
  Agent, den niemand steuert.
- **Keine Bild-zu-3D-Rekonstruktion.** Das braucht ein ML-Modell, keine Blender-Hilfe.
- **Keine Online-Assets** vor der Entscheidung zu 161/162.
- **Kein zweiter Renderer, keine Oberfläche, kein Dashboard.** `gui/` und `report` reichen.
- **`--json` nur für die fünf Lesebefehle.** `scene`, `inspect`, `check`, `track` und `stats`
  geben mit `--json` ein Objekt aus; Text bleibt der Standard, weil er billiger ist. Die
  übrigen Befehle bleiben Text. `scene --text` und `report` bleiben die Formen für git und
  Menschen.

## Was schon gut ist (nicht doppelt bauen)

`help` mit 450 Tokens Kern, `check` mit seinen `E`/`W`-Prüfungen, `accept`/`criteria`,
`render --estimate --changed`, `jobs`/`wait`, `history`/`replay`, `checkpoint`/`restore`,
`recipe`, `build --plan`, `report`, `doctor --fix`.

## Was du entscheiden musst

1. Welle 44 starten? Und in dieser Reihenfolge?
2. Ton zuerst oder MCP zuerst? (Ich würde MCP und `init` zuerst nehmen: klein, kein Risiko.)
3. Sicherheitsgrenze: Container-Rezept dokumentieren oder `--strict` bauen?
4. 161/162 (Poly Haven, ambientCG) und 208 (Kaggle) bleiben offen.
