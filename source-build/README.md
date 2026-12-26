# source-build

Blender selbst liegt in diesem Repo: `blender/` ist der Quellcode von Blender 5.2.5, die
Änderungen für die KI sind schon drin. Daraus baut `build.sh` ein eigenes Blender nur für die
KI. Das ist wahlweise: `client.py` läuft weiter mit jedem Blender 5.2/5.3 oder `pip install bpy`.

## Was wo liegt

| Pfad | Wofür |
|---|---|
| `blender/` | Blender `v5.2.5` (`5f2fd03c`), jede Datei wie im Original bis auf die unten genannten |
| `source-build/build.sh` | holt die fertigen Bibliotheken, konfiguriert und baut nach `build_ai/` |
| `source-build/upstream.py` | vergleicht `blender/` mit dem Original und nennt jede Abweichung |

Gegenüber dem Original sind sieben Dateien geändert und sieben neu. Die Liste steht in
`upstream.py` und wird dort geprüft:

- **GPU ohne Fenster auf macOS** (`intern/ghost/intern/GHOST_ContextMTL.mm`,
  `GHOST_SystemHeadless.hh`). Das headless Blender bekommt einen Metal-Kontext, der nichts
  anzeigt. Damit laufen EEVEE und andere GPU-Renderer ohne Fenstersystem.
- **Schnellere Schleifen mit Operatoren** (`source/blender/python/intern/bpy_operator_function.cc`
  und `.hh`, `bpy_rna.cc`, `bpy_rna_anim.cc`). Nach einem Operator, der ein Objekt hinzufügt,
  rechnet Blender die Szene nicht sofort neu, sondern erst, wenn etwas den Unterschied sehen
  könnte. Eine Schleife mit vielen `bpy.ops.mesh.primitive_..._add()` wird so nicht mehr mit
  jedem Objekt langsamer. Die Umgebungsvariable `BLENDER_OPS_EAGER_UPDATE` stellt das alte
  Verhalten her. Die Grenzen stehen im Kommentar in `bpy_operator_function.cc`.
- **Neu:** `build_files/cmake/config/blender_ai.cmake` (Build-Einstellung: headless, alles nur
  für Menschen aus, FFmpeg bleibt), `scripts/modules/bl_ai/` (Sitzung, MCP-Server und
  Hilfsfunktionen in Python) und `scripts/startup/bl_ai_command.py` (meldet den Befehl
  `blender --command ai` an).
- **`.gitattributes`:** Icons, Schriften, Pinsel und Startdateien (360 Dateien, 27 MB) liegen
  im Original in Git LFS, hier sind es gewöhnliche Dateien.

Zwei Dinge aus dem Original sind nicht hier:

- `tests/files/`, das Material für Blenders eigene Regressionstests (7064 Dateien, 793 MB).
  Der Build braucht es nicht.
- `lib/`, die fertig übersetzten Bibliotheken (für macOS arm64 2,3 GB). `build.sh` holt sie
  beim ersten Lauf nach `blender/lib/`, in genau dem Stand, den Blender 5.2.5 für sie nennt.
  Der Ordner steht in `.gitignore`.

## Bauen

Braucht git mit git-lfs, CMake, Ninja und einen C++-Compiler (macOS: Xcode).

```sh
source-build/build.sh
```

Das holt beim ersten Mal die Bibliotheken, konfiguriert mit `blender_ai.cmake` und baut nach
`build_ai/` (ebenfalls in `.gitignore`). Auf macOS liegt das Programm danach in
`build_ai/bin/Blender.app/Contents/MacOS/Blender`. Es hat kein Fenster.

`build.sh --libs` holt nur die Bibliotheken, `build.sh --configure` hört nach CMake auf,
`build.sh --slim` baut mit `blender_ai_slim.cmake` (ohne Cycles, FFmpeg, Audio, Fluid, Alembic
und Bullet; konfiguriert, nicht ausprobiert), weitere Argumente (`-DWITH_...=OFF`) gehen an
CMake. `BLENDER_AI_BUILD_DIR` nennt einen anderen Build-Ordner.

## Benutzen

```sh
BLENDER=build_ai/bin/Blender.app/Contents/MacOS/Blender
$BLENDER --factory-startup --command ai help          # Befehle, Hilfsfunktionen, MCP-Eintrag
$BLENDER --factory-startup --command ai install ~/bin # schreibt den Starter `blender-ai`
blender-ai 'add("cube"); scene()'                     # Sitzung bleibt zwischen Aufrufen offen
blender-ai --stop
```

`ai mcp` bedient das Model Context Protocol mit einem Werkzeug, `py(code)`. In einer Sitzung
stehen bereit: `scene look doc add select material aim fcurves load sky animate render`.
`render()` rendert im Hintergrund und nennt bei Cycles danach, wie viele Sekunden ein Bild
für Vorbereiten, Rechnen und Entrauschen brauchte.

Das ist ein zweiter, eigener Weg neben `client.py`. Einige Hilfsfunktionen heißen gleich wie
in `kit.py` (`load`, `sky`, `look`, `material`, `add`), verhalten sich aber anders. Beide
laufen in getrennten Blender-Prozessen und kommen sich nicht in die Quere.

## Mit `client.py` dieses Repos

Das gebaute Programm geht auch als `--blender` für `client.py`:

```sh
python3 client.py start --blender build_ai/bin/Blender.app/Contents/MacOS/Blender
```

Auf einem Mac mit Apple Silicon liefen damit: `doctor`, `start`, `run`, `scene`, `look` (auch
`--fast` und mit Cycles auf Metal), `check`, `imgstats`, `stop`. `tests/run_all.py` lief damit
nicht.

## Blender ändern, Blender erneuern

Eine Änderung an Blender ist eine Änderung in `blender/`, wie an jeder anderen Datei hier.
Kommt eine weitere Datei von Blender dazu oder eine neue hinein, gehört sie in die Liste
`CHANGED` oder `ADDED` in `upstream.py`:

```sh
python3 source-build/upstream.py             # holt v5.2.5 (350 MB) und vergleicht
python3 source-build/upstream.py --patch     # die Änderungen an Blenders Dateien als Patch
python3 source-build/upstream.py --write-patch ai.patch   # der Patch in eine Datei
python3 source-build/upstream.py --apply ai.patch DIR     # den Patch auf einen v5.2.5-Checkout anwenden
```

`source-build/native/ai_socket_loop.cpp` ist ein kleiner C++-Ringpuffer-Test für den
Socket-Loop (TCP_NODELAY, poll) neben `socket_tune()`; er gehört nicht zum Blender-Build.

Auf eine neuere Blender-Version: mit `--patch` den Patch schreiben, die neuen Dateien (`ADDED`)
beiseitelegen, `blender/` durch den neuen Quellcode ersetzen (ohne `tests/files/`, LFS-Dateien
ausgecheckt, `.gitattributes` ohne `filter=lfs`), Patch anwenden, Dateien zurücklegen. Dann
`TAG` und `COMMIT` in `upstream.py` und die Commits der Bibliotheken in `build.sh` anpassen.

## Lizenz

Blender steht unter der GPL, Version 2 oder später, wie dieses Repo; einzelne Teile unter
anderen freien Lizenzen. Die Texte liegen in `blender/doc/license/`, wer Blender geschrieben
hat, steht in `blender/AUTHORS`. Blender ist eine Marke der Blender Foundation. Dieses Repo ist
kein Projekt der Blender Foundation.

## Grenzen

- Gebaut und benutzt nur auf macOS mit Apple Silicon. Dort lief `build.sh` am 10. Dezember 2026
  aus `blender/` von null durch, und das Programm rendert mit `client.py` (`start`, `run`,
  `check`, `look`, `look --fast`, `imgstats`, `stop`). `build.sh` kennt auch Linux x86_64, dort
  ist nur das Konfigurieren geprüft (`.github/workflows/source-build.yml`). Windows: nicht
  versucht.
- Für dieses Blender gibt es hier keine Tests in `tests/`, die es starten.
  `tests/test_source_build_parity.py` liest `bl_ai/` und `server.py` ohne Blender und prüft,
  dass beide Kanäle gleich bleiben, wo sie dasselbe meinen; gewollte Unterschiede stehen dort
  mit Begründung.
- Blenders eigene Tests (`ctest`) laufen ohne `tests/files/` nur zum Teil.
- `doctor` meldet auf dem Mac `no GPU device` für Cycles, obwohl `use_gpu()` danach `METAL`
  einstellt und Cycles auf der Grafikkarte rendert.
