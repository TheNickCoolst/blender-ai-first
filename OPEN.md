# Offene Punkte

Stand: 21. Dezember 2026. `main` hat die Wellen 1 bis 43, die Film-Findings und die Ideen
211 bis 310 (Wellen 44 bis 53, als Extensions in `extensions/`, siehe
[docs/ideas-211-310.md](docs/ideas-211-310.md)). GitHub Actions (`tests` und `lint`) laufen
grün auf `main`. Was jede Welle bringt, steht in [ROADMAP.md](ROADMAP.md).
Alle 310 Ideen mit Nummer, Welle und Stand: [IDEAS.md](IDEAS.md). Die nächsten 100 Ideen,
311 bis 410 (Wellen 54 bis 63), sind geplant und stehen in [docs/ideas-311-410.md](docs/ideas-311-410.md);
sie kommen einzeln, jede als eigener Commit mit PR und Test.

Regel für jede Welle: Sie kommt erst auf den Branch, wenn die vorige gepusht ist und die volle
Suite (`tests/run_all.py`) auf Blender 5.3, 5.2, 4.5, 4.4 und 4.2 grün ist. Die Wellen laufen
streng nacheinander.

## Offene Punkte im Code

- **Idee 208 (Cloud-Rendering mit Kaggle-T4):** wartet auf einen Kaggle-API-Schlüssel
  (siehe „Braucht deine Entscheidung“).
- **Idee 210 (Snapshot):** gebaut als `snapshot [FILE]` / `snapshot --load FILE`
  (`kit_93_snapshot.py`). Format 2 schreibt Meshes mit UV-Maps, Shape Keys (Referenz,
  relative Keys mit Value/Range/Vertex-Gruppe und Vertex-Deltas, Keyframe-Animation auf
  `key_blocks[...].value`) und Vertex-Gruppen mit Gewichten, Materialien
  (Principled/Emission), Lichter, Kameras, Kurven (POLY/NURBS/BEZIER), Text-Objekte
  (Textkörper, Extrude, Size, Align, Spacing, Bevel, Materialien), Armaturen (Bones mit
  Head/Tail/Roll, Parent und Flags, Pose-Bones mit Transforms/Rotation-Mode und einfachen
  Constraints, `ARMATURE`-Modifier mit Objekt-Zeiger, Keyframe-Animation auf
  `pose.bones[...]`-Pfaden), Keyframe-Animationen von Objekten und ihren Daten, Parameter
  von Subsurf/Bevel/Mirror/Array/Solidify/Weld/Triangulate, Transforms, Welt und
  Render-Einstellungen; `--load` liest weiter Format-1- und ältere Format-2-Snapshots ohne
  die optionalen Felder `fonts`, `armatures`, `shape_keys`, `vertex_groups` und `pose`.
  Format 2 speichert jetzt zusätzlich vollständige Material-Shader-Node-Graphen (Nodes,
  Parameter, Socket-Defaults, Links), Material-/Socket-Animation, Animation und Driver auf
  Materialien, Objekten, Daten, Pose-Bones und Shape Keys, erweiterte Constraint-Details
  (alle RNA-Felder, Objekt-Constraints) sowie die Modifier BOOLEAN, DISPLACE, CAST,
  DECIMATE, REMESH und SIMPLE_DEFORM. `--load` liest weiter Format-1- und ältere
  Format-2-Snapshots ohne die optionalen Felder `fonts`, `armatures`, `shape_keys`,
  `vertex_groups`, `pose`, `constraints`, `drivers`, `node_graph`, `animation`.
  Grenzen: eigene Font-Dateien (Text lädt mit der Standard-Schrift), Texture-Datablocks und
  Node-Groups in Material-Node-Graphen nur als Referenz, Collection-Operanden von
  BOOLEAN nur best-effort (Docstring von `scene_snapshot()`).
- **`kit.py` ist geteilt:** `kit.py` lädt die Teile `kit_00_reference.py` bis `kit_95_api.py`
  (ohne Blender in eigenem Namespace, in Blender schickt `clientlib.py` die Teile). PR #8
  (alter Draft) ist damit erledigt und kann geschlossen werden.
- **Grenzen der Ideen 211 bis 310:** jede Grenze steht bei ihrer Idee in
  [docs/ideas-211-310.md](docs/ideas-211-310.md), zum Beispiel: der C++-Socket-Loop
  (`source-build/native/ai_socket_loop.cpp`) und der Slim-Build (`build.sh --slim`) sind
  nicht kompiliert, `s3_upload` ist nicht gegen einen echten Bucket gelaufen (Signieren ist
  getestet), `import_cad` ist mit OBJ getestet, nicht mit STEP, `cost_report` schätzt.
- **Wellen 41 und 42, was fehlt:** `--terse` und `explain` (Welle 41) sind nicht in `main`; `do`
  kennt `try` und `||`, aber kein `if`/`unless`. Den Benchmark mit Aufträgen (Welle 42,
  `tests/agent_bench.py`) gibt es seit der Verkleinerung der Testsuite (PR #146) nicht mehr.
- **Kanal, Half-Close:** ein Client, der seine Schreibseite nach der Anfrage schließt
  (halbe Verbindung), gilt als gegangen: der Schritt läuft nicht, und eine Antwort an einen
  inzwischen gegangenen Client wird verworfen (`server.py`, `tests/test_fuzz.py`).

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
3. **PR #143 (`blender/` im Repo):**
   - Entscheiden, ob der volle Blender-Source direkt im Repo liegt oder als Submodul/eigenes Repo.

## Bekannte Grenzen der Prüfungen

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
- **`audit` (Ideen 281 bis 290):** die Prüfungen geben `W code`-Zeilen aus und ändern
  `qc.py` nicht; `audio_lufs` nutzt mittlere Lautheit statt voller K-Wichtung,
  `check_light_leak` ist geometrisch und simuliert kein Licht.
