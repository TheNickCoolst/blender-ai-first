# Ideenliste

Stand: 10. Dezember 2026. Die ROADMAP spricht von „der Liste der 200 Ideen“ (die Nummern
reichen bis 210); ergänzt um die **100 neuen Ideen 211 bis 310 (Wellen 44 bis 53)**. Die
Originalliste 1–210 selbst liegt nicht im Repo; ihre Tabelle unten ist aus dem rekonstruiert,
was im Repo steht:

- [ROADMAP.md](ROADMAP.md): welche Nummern zu welcher Welle gehören (1 bis 10 Welle 22,
  11 bis 135 die Wellen 24 bis 36) und was jede Welle gebracht hat.
- [OPEN.md](OPEN.md): die Nummern 136 bis 210 (Wellen 37 bis 43, danach, Entscheidungen).
- Commit-Nachrichten: Welle 26 nennt ihre Ideen einzeln (29 bis 35), die Wellen 37 und 38
  stehen auf dem Branch `claude/wave22-179667258415320`.

Wo eine Nummer keinem einzelnen Punkt eindeutig zuzuordnen ist, steht beim Kurztitel „?“.
Was die Welle als Ganzes enthält, steht dann unter [Inhalt je Welle](#inhalt-je-welle). Die
Punkte einer Welle sind dort nicht der Reihe nach den Nummern zugeordnet, auch wenn ihre Zahl
passt. Wer die Originalliste hat, kann die „?“ ersetzen.

**Stand:**

- **erledigt:** in `main`.
- **in PR #151:** als Opt-in-Extension-Pack in `packs/wave44/`, `packs/wave45/` bzw. `packs/wave46/` gebaut und getestet.
- **lokal fertig:** gebaut, aber nicht in `main`. 136 bis 155 (Wellen 37, 38) liegen auf
  `claude/wave22-179667258415320`; 156 bis 187 (Wellen 39 bis 41) nur als lokale Commits im
  Cloud-Container des Wellen-Agenten (siehe OPEN.md).
- **geplant:** beschrieben, noch nicht gebaut.
- **wartet auf Entscheidung:** braucht Nicks Freigabe (OPEN.md, „Braucht deine Entscheidung“).

¹ Downloads von Poly Haven und ambientCG brauchen eine ausdrückliche Freigabe; welche der
beiden Nummern welche Seite ist, sagt OPEN.md nicht.

## Alle Ideen

| Nr | Kurztitel | Welle | Stand |
|---|---|---|---|
| 1 | ? | 22 | erledigt |
| 2 | ? | 22 | erledigt |
| 3 | ? | 22 | erledigt |
| 4 | ? | 22 | erledigt |
| 5 | ? | 22 | erledigt |
| 6 | ? | 22 | erledigt |
| 7 | ? | 22 | erledigt |
| 8 | ? | 22 | erledigt |
| 9 | ? | 22 | erledigt |
| 10 | ? | 22 | erledigt |
| 11 | ? | 24 | erledigt |
| 12 | ? | 24 | erledigt |
| 13 | ? | 24 | erledigt |
| 14 | ? | 24 | erledigt |
| 15 | ? | 24 | erledigt |
| 16 | ? | 24 | erledigt |
| 17 | ? | 24 | erledigt |
| 18 | ? | 24 | erledigt |
| 19 | ? | 25 | erledigt |
| 20 | ? | 25 | erledigt |
| 21 | ? | 25 | erledigt |
| 22 | ? | 25 | erledigt |
| 23 | ? | 25 | erledigt |
| 24 | ? | 25 | erledigt |
| 25 | ? | 25 | erledigt |
| 26 | ? | 25 | erledigt |
| 27 | ? | 25 | erledigt |
| 28 | ? | 25 | erledigt |
| 29 | kit.py und qc.py einmal kompiliert (`kit-cache/`) | 26 | erledigt |
| 30 | Aufwärmen: ein erstes Bild, während der Agent denkt | 26 | erledigt |
| 31 | `render_setup(quality="draft")` | 26 | erledigt |
| 32 | `render --draft` (halbe Größe, `check` kennt Draft-Bilder) | 26 | erledigt |
| 33 | `render --changed` (nur geänderte Bilder) | 26 | erledigt |
| 34 | `render --estimate` lernt aus früheren Renders | 26 | erledigt |
| 35 | `render --detach A,B`: Rendern auf anderen Rechnern über ssh | 26 | erledigt |
| 36 | ? | 27 | erledigt |
| 37 | ? | 27 | erledigt |
| 38 | ? | 27 | erledigt |
| 39 | ? | 27 | erledigt |
| 40 | ? | 27 | erledigt |
| 41 | ? | 27 | erledigt |
| 42 | ? | 27 | erledigt |
| 43 | ? | 27 | erledigt |
| 44 | ? | 27 | erledigt |
| 45 | ? | 27 | erledigt |
| 46 | ? | 28 | erledigt |
| 47 | ? | 28 | erledigt |
| 48 | ? | 28 | erledigt |
| 49 | ? | 28 | erledigt |
| 50 | ? | 28 | erledigt |
| 51 | ? | 28 | erledigt |
| 52 | ? | 28 | erledigt |
| 53 | ? | 28 | erledigt |
| 54 | ? | 28 | erledigt |
| 55 | ? | 28 | erledigt |
| 56 | ? | 29 | erledigt |
| 57 | ? | 29 | erledigt |
| 58 | ? | 29 | erledigt |
| 59 | ? | 29 | erledigt |
| 60 | ? | 29 | erledigt |
| 61 | ? | 29 | erledigt |
| 62 | ? | 29 | erledigt |
| 63 | ? | 29 | erledigt |
| 64 | ? | 29 | erledigt |
| 65 | ? | 29 | erledigt |
| 66 | ? | 30 | erledigt |
| 67 | ? | 30 | erledigt |
| 68 | ? | 30 | erledigt |
| 69 | ? | 30 | erledigt |
| 70 | ? | 30 | erledigt |
| 71 | ? | 30 | erledigt |
| 72 | ? | 30 | erledigt |
| 73 | ? | 30 | erledigt |
| 74 | ? | 30 | erledigt |
| 75 | ? | 30 | erledigt |
| 76 | ? | 31 | erledigt |
| 77 | ? | 31 | erledigt |
| 78 | ? | 31 | erledigt |
| 79 | ? | 31 | erledigt |
| 80 | ? | 31 | erledigt |
| 81 | ? | 31 | erledigt |
| 82 | ? | 31 | erledigt |
| 83 | ? | 31 | erledigt |
| 84 | ? | 31 | erledigt |
| 85 | ? | 31 | erledigt |
| 86 | ? | 32 | erledigt |
| 87 | ? | 32 | erledigt |
| 88 | ? | 32 | erledigt |
| 89 | ? | 32 | erledigt |
| 90 | ? | 32 | erledigt |
| 91 | ? | 32 | erledigt |
| 92 | ? | 32 | erledigt |
| 93 | ? | 32 | erledigt |
| 94 | ? | 32 | erledigt |
| 95 | ? | 32 | erledigt |
| 96 | ? | 33 | erledigt |
| 97 | ? | 33 | erledigt |
| 98 | ? | 33 | erledigt |
| 99 | ? | 33 | erledigt |
| 100 | ? | 33 | erledigt |
| 101 | ? | 33 | erledigt |
| 102 | ? | 33 | erledigt |
| 103 | ? | 33 | erledigt |
| 104 | ? | 33 | erledigt |
| 105 | ? | 33 | erledigt |
| 106 | ? | 34 | erledigt |
| 107 | ? | 34 | erledigt |
| 108 | ? | 34 | erledigt |
| 109 | ? | 34 | erledigt |
| 110 | ? | 34 | erledigt |
| 111 | ? | 34 | erledigt |
| 112 | ? | 34 | erledigt |
| 113 | ? | 34 | erledigt |
| 114 | ? | 34 | erledigt |
| 115 | ? | 34 | erledigt |
| 116 | ? | 35 | erledigt |
| 117 | ? | 35 | erledigt |
| 118 | ? | 35 | erledigt |
| 119 | ? | 35 | erledigt |
| 120 | ? | 35 | erledigt |
| 121 | ? | 35 | erledigt |
| 122 | ? | 35 | erledigt |
| 123 | ? | 35 | erledigt |
| 124 | ? | 35 | erledigt |
| 125 | ? | 35 | erledigt |
| 126 | ? | 36 | erledigt |
| 127 | ? | 36 | erledigt |
| 128 | ? | 36 | erledigt |
| 129 | ? | 36 | erledigt |
| 130 | ? | 36 | erledigt |
| 131 | ? | 36 | erledigt |
| 132 | ? | 36 | erledigt |
| 133 | ? | 36 | erledigt |
| 134 | ? | 36 | erledigt |
| 135 | ? | 36 | erledigt |
| 136 | ? | 37 | erledigt |
| 137 | ? | 37 | erledigt |
| 138 | ? | 37 | erledigt |
| 139 | ? | 37 | erledigt |
| 140 | ? | 37 | erledigt |
| 141 | ? | 37 | erledigt |
| 142 | ? | 37 | erledigt |
| 143 | ? | 37 | erledigt |
| 144 | ? | 37 | erledigt |
| 145 | ? | 37 | erledigt |
| 146 | ? | 38 | erledigt |
| 147 | ? | 38 | erledigt |
| 148 | ? | 38 | erledigt |
| 149 | ? | 38 | erledigt |
| 150 | ? | 38 | erledigt |
| 151 | ? | 38 | erledigt |
| 152 | ? | 38 | erledigt |
| 153 | ? | 38 | erledigt |
| 154 | ? | 38 | erledigt |
| 155 | ? | 38 | erledigt |
| 156 | ? | 39 | erledigt |
| 157 | ? | 39 | erledigt |
| 158 | ? | 39 | erledigt |
| 159 | ? | 39 | erledigt |
| 160 | ? | 39 | erledigt |
| 161 | Poly Haven oder ambientCG: freie HDRIs und Texturen laden ¹ | zurückgestellt | wartet auf Entscheidung |
| 162 | Poly Haven oder ambientCG: freie HDRIs und Texturen laden ¹ | zurückgestellt | wartet auf Entscheidung |
| 163 | ? | 39 | erledigt |
| 164 | ? | 39 | erledigt |
| 165 | ? | 39 | erledigt |
| 166 | ? | 39 | erledigt |
| 167 | ? | 39 | erledigt |
| 168 | ? | 40 | lokal fertig |
| 169 | ? | 40 | lokal fertig |
| 170 | ? | 40 | lokal fertig |
| 171 | ? | 40 | lokal fertig |
| 172 | ? | 40 | lokal fertig |
| 173 | ? | 40 | lokal fertig |
| 174 | ? | 40 | lokal fertig |
| 175 | ? | 40 | lokal fertig |
| 176 | ? | 40 | lokal fertig |
| 177 | ? | 40 | lokal fertig |
| 178 | ? | 41 | lokal fertig |
| 179 | ? | 41 | lokal fertig |
| 180 | ? | 41 | lokal fertig |
| 181 | ? | 41 | lokal fertig |
| 182 | ? | 41 | lokal fertig |
| 183 | ? | 41 | lokal fertig |
| 184 | ? | 41 | lokal fertig |
| 185 | ? | 41 | lokal fertig |
| 186 | ? | 41 | lokal fertig |
| 187 | ? | 41 | lokal fertig |
| 188 | ? | 42 | geplant |
| 189 | ? | 42 | geplant |
| 190 | ? | 42 | geplant |
| 191 | ? | 42 | geplant |
| 192 | ? | 42 | geplant |
| 193 | ? | 42 | geplant |
| 194 | ? | 42 | geplant |
| 195 | ? | 42 | geplant |
| 196 | ? | 42 | geplant |
| 197 | ? | 42 | geplant |
| 198 | ? | 43 | geplant |
| 199 | ? | 43 | geplant |
| 200 | ? | 43 | geplant |
| 201 | ? | 43 | geplant |
| 202 | ? | 43 | geplant |
| 203 | ? | 43 | geplant |
| 204 | ? | 43 | geplant |
| 205 | ? | 43 | geplant |
| 206 | ? | 43 | geplant |
| 207 | ? | 43 | geplant |
| 208 | Cloud-Rendering auf Kaggle-T4 | nach 43 | wartet auf Entscheidung |
| 209 | Webhook für fertige Videos | nach 43 | geplant |
| 210 | die Szene als git-freundliches Textformat | nach 43 | geplant |
| 211 | `scene-tree` / `--focus NAME`: kompakte Hierarchie | 44 | in PR #151 (`packs/wave44`) |
| 212 | `look --grid`: Koordinaten- und Drittel-Raster mit Labels | 44 | geplant |
| 213 | `look --depth` / `--normal` / `--id`: Falschfarben-Vorschauen | 44 | geplant |
| 214 | `look --diff PREV`: Differenz-Heatmap gegen voriges Bild | 44 | geplant |
| 215 | `build --estimate`: Vorab-Schätzung von Objekten & Renderzeit | 44 | geplant |
| 216 | `macro NAME "cmd1; cmd2"`: Projekt-Makros | 44 | geplant |
| 217 | `prompt-context`: Einzeiler-/JSON-Snapshot für Multi-Agent-Übergaben | 44 | in PR #151 (`packs/wave44`) |
| 218 | Automatische Micro-Checkpoints vor riskanten Operatoren | 44 | geplant |
| 219 | Strukturierte Fehler (`--json`) für alle CLI-Befehle | 44 | geplant |
| 220 | Adaptive `agent-hints` bei wiederholten Fehlern | 44 | geplant |
| 221 | `floorplan()`: mehrere verbundene Räume aus 2D-Grundriss | 45 | in PR #151 (`packs/wave45`) |
| 222 | `roof()`: prozedurale Dächer (`gable`, `hip`, `shed`, `flat`) | 45 | in PR #151 (`packs/wave45`) |
| 223 | `window()` & `door()`: Rahmen, Sprossen, Glas, Scharnier & Klinke | 45 | in PR #151 (`packs/wave45`) |
| 224 | `building()` / `arch-building`: parametrische Gebäudefassaden | 45 | in PR #151 (`packs/wave45`) |
| 225 | `road()` & `intersection()`: Straßen, Gehwege, Markierungen & Kreuzungen | 45 | in PR #151 (`packs/wave45`) |
| 226 | `bridge()`: Bogen-, Balken- und Hängebrücken | 45 | in PR #151 (`packs/wave45`) |
| 227 | `city_block()` / `arch-city`: Stadtblock aus Gebäuden & Laternen | 45 | in PR #151 (`packs/wave45`) |
| 228 | `interior_dress()` / `arch-room-dress`: automatische Einrichtung | 45 | in PR #151 (`packs/wave45`) |
| 229 | `curtain()` & `rug()`: gefaltete Vorhänge und Teppiche | 45 | in PR #151 (`packs/wave45`) |
| 230 | `cable()` & `wire()`: durchhängende 3D-Kabel und Mehrpunkt-Leitungen | 45 | in PR #151 (`packs/wave44`, `packs/wave45`) |
| 231 | `panel_cut()`: Hard-Surface-Panellinien und Fugen | 46 | in PR #151 (`packs/wave46`) |
| 232 | `greeble()`: deterministische Mikro-Details auf Flächen | 46 | in PR #151 (`packs/wave46`) |
| 233 | `array_radial()`, `array_grid()`, `array_linear()`: verlinkte Arrays | 46 | in PR #151 (`packs/wave44`, `packs/wave46`) |
| 234 | `gear()`, `bolt()`, `spring()`: parametrische Mechanik-Bauteile | 46 | in PR #151 (`packs/wave46`) |
| 235 | `packaging()`: Produktverpackungen (`box`, `bottle`, `can`, `tube`) | 46 | in PR #151 (`packs/wave46`) |
| 236 | `sign()` & `neon()`: Leuchtschilder und 3D-Neonröhren | 46 | in PR #151 (`packs/wave46`) |
| 237 | `loft()` & `sweep()`: Profil-Skinning und 3D-Pfad-Extrusion | 46 | in PR #151 (`packs/wave46`) |
| 238 | `retopo_quad()`: Voxel-Remesh-Wrapper für saubere Topologie | 46 | in PR #151 (`packs/wave46`) |
| 239 | `lod()` / `hs-lod`: automatische Level-of-Detail-Kette | 46 | in PR #151 (`packs/wave46`) |
| 240 | `explode_view()` & `explode_lines()`: technische Explosionszeichnung | 46 | in PR #151 (`packs/wave44`, `packs/wave46`) |
| 241 | `wear()` & `edge_wear()`: Kantenabnutzung und Kratzer über PBR | 47 | geplant |
| 242 | `dirt()` & `moss()`: AO-Schmutz und Moos/Schnee auf Oberseiten | 47 | geplant |
| 243 | `wet()` & `puddles()`: nasse Oberflächen und Pfützen-Masken | 47 | geplant |
| 244 | `triplanar()`: Box-/Triplanar-Mapping ohne UVs | 47 | geplant |
| 245 | `caustics()`: Ein-Befehl-Setup für Cycles-Shadow-Caustics | 47 | geplant |
| 246 | `screen()` & `hologram()`: Display- und Hologramm-Shader | 47 | geplant |
| 247 | `gradient_mat()` & `iridescent()`: Verläufe & Thin-Film-Irisierung | 47 | geplant |
| 248 | `pack_orm()`: AO/Roughness/Metallic in eine ORM-Textur packen | 47 | geplant |
| 249 | `udim_setup()`: UDIM-Tiles anlegen und zuordnen | 47 | geplant |
| 250 | `mat_replace()`: Material global/pro Collection tauschen & aufräumen | 47 | in PR #151 (`packs/wave44`) |
| 251 | `rack_focus()`: animierte Schärfeverlagerung von A nach B | 48 | geplant |
| 252 | `dolly_zoom()`: automatischer Vertigo-Effekt | 48 | geplant |
| 253 | `split_screen()`: mehrere Kameras in einem Frame kombinieren | 48 | geplant |
| 254 | `callout()`: animierte 3D-zu-2D-Beschriftungslinien | 48 | geplant |
| 255 | `reveal()`: Querschnitt-/Wireframe-Wipe-Präsentationen | 48 | geplant |
| 256 | `kinetic_text()`: animierte Typografie-Presets synchron zu Beats | 48 | geplant |
| 257 | `counter()`: animierte Zahlenzähler und Timer | 48 | geplant |
| 258 | `transition()`: Schnittübergänge (Wipe, Whip-Pan, Dip-to-White) | 48 | geplant |
| 259 | `match_cut()`: Objekt-Ausrichtung zwischen zwei Shots | 48 | geplant |
| 260 | `blocking_pass()`: ultraschneller Previs-Render mit Timecode-Burn-in | 48 | geplant |
| 261 | `sfx-synth`: prozeduraler WAV-Sound-Generator ohne Fremd-Pakete | 49 | in PR #151 (`packs/wave44`) |
| 262 | `audio_events()`: Sound-Trigger an Physik-Kollisionen | 49 | geplant |
| 263 | `audio_mix()`: Mehrspur-Audio-Mix mit Ducking beim Export | 49 | geplant |
| 264 | `audio_react()`: Animation aus Audio-Frequenzbändern | 49 | geplant |
| 265 | `voiceover_sync()`: Shot-Dauern automatisch an Transkript/SRT anpassen | 49 | geplant |
| 266 | `subtitles --style karaoke`: wortweise hervorgehobene Untertitel | 49 | geplant |
| 267 | `check --audio`: Clipping-, Stille- und Sync-Prüfung für Tonspuren | 49 | geplant |
| 268 | `ambience()`: nahtlos geloopte prozedurale Hintergrund-Atmos | 49 | geplant |
| 269 | `lip_phonemes()`: Viseme/Phoneme für `lipsync()` | 49 | geplant |
| 270 | `video --review`: Review-Burn-in mit Timecode, Shot & Checkpoint | 49 | geplant |
| 271 | `run_cycle()` & `idle_cycle()`: NLA-Bewegungsbausteine | 50 | geplant |
| 272 | `look_at()`: gestaffeltes Augen-/Kopf-Tracking inkl. Blinzeln | 50 | geplant |
| 273 | `secondary_motion()`: automatisches Nachschwingen aus Eltern-Bewegung | 50 | geplant |
| 274 | `crowd()`: einfache Personen-/Objekt-Menge auf Flächen & Wegen | 50 | geplant |
| 275 | `rain()` & `snow()`: vorkonfigurierte Wetter-Partikelsysteme | 50 | geplant |
| 276 | `conveyor()` & `path_traffic()`: gleichmäßige Bewegung entlang Kurven | 50 | geplant |
| 277 | `piston()`, `hinge()`, `wheel_roll()`: Mechanik-Constraints | 50 | geplant |
| 278 | `pose_library()` & `pose_blend()`: benannte Posen & Überblendung | 50 | geplant |
| 279 | `fluid_pour()`: Mantaflow-Flüssigkeits-Setup mit OOM-Limit | 50 | geplant |
| 280 | `cloth_drape()`: Stoff fallen lassen und als statisches Mesh einfrieren | 50 | geplant |
| 281 | `autofix` / `autofix_scene()`: automatische Behebung sicherer Funde | 51 | in PR #151 (`packs/wave44`) |
| 282 | `W scale-unapplied`: Warnung bei ungleichmäßiger Skalierung | 51 | geplant |
| 283 | `W over-subdivided`: Polygonzahl vs. reale Pixelgröße im Bild | 51 | geplant |
| 284 | `W shadow-acne` / `W light-leak`: Schattenlücken & dünne Wände | 51 | geplant |
| 285 | `W color-contrast`: WCAG-Kontrastprüfung für Text & Untertitel | 51 | geplant |
| 286 | `W motion-pop`: 1-Frame-Sprünge in Position/Rotation/Scale | 51 | geplant |
| 287 | `W seam-visible`: sichtbare UV-/Textur-Nähte im Hero-Bereich | 51 | geplant |
| 288 | `orphan-report` / `W orphan-data`: ungenutzte Datenblöcke melden | 51 | in PR #151 (`packs/wave44`) |
| 289 | `check --profile web\|film\|print\|game`: zielspezifische Schwellen | 51 | geplant |
| 290 | `visual-diff A B --threshold`: SSIM/PSNR + Abweichungs-Box als CLI | 51 | geplant |
| 291 | Shared-Memory-Framebuffer (`--shm`) für `look` & Live-GUI | 52 | geplant |
| 292 | In-Memory-Checkpoints (`checkpoint --ram`) ohne Disk-I/O | 52 | geplant |
| 293 | Cloud-Spot-Worker-Adapter für `--detach` | 52 | geplant |
| 294 | Background/Layer-Render-Cache für statische Hintergründe | 52 | geplant |
| 295 | Deterministischer Modus (`--deterministic`) für feste Seeds | 52 | geplant |
| 296 | `kit/`-Paket-Split mit Lazy-Loading | 52 | geplant |
| 297 | C++-Fast-Path in `blender/` für `visible` & `measure` | 52 | geplant |
| 298 | Headless-Vulkan-EEVEE unter Linux im eigenen `blender/`-Build | 52 | geplant |
| 299 | Live-GUI: Klick-zu-Objektname & Timeline-Scrub (`gui/`) | 52 | geplant |
| 300 | `stats --profile`: Pro-Step-Profiler für Agent-Läufe | 52 | geplant |
| 301 | `variants`: A/B-Design-Matrix als Kontaktblatt | 53 | geplant |
| 302 | `batch-csv`: Serienproduktion aus CSV-Tabellen | 53 | geplant |
| 303 | `from_cad()`: STEP/IGES/STL-Import inkl. Normalen & Studio-Licht | 53 | geplant |
| 304 | `web_export`: Draco-GLB + eigenständige HTML-Vorschauseite | 53 | geplant |
| 305 | `turntable_html`: interaktiver 360°-Slider als einzelne HTML-Datei | 53 | geplant |
| 306 | `look-preset` / `look_preset()`: kuratierte Komplett-Looks | 53 | in PR #151 (`packs/wave44`) |
| 307 | `ext add <git-url>`: Extension-Manager für `extensions/` | 53 | geplant |
| 308 | `merge_scenes`: konfliktfreie Multi-Agent-Szenen-Zusammenführung | 53 | geplant |
| 309 | `report --html`: interaktiver HTML-Review-Report mit Slider & Video | 53 | geplant |
| 310 | `bench --vlm-judge`: Vision-LLM-Qualitätsgate für `agent_bench.py` | 53 | geplant |

## Inhalt je Welle

Kurzfassung; die vollständige Beschreibung steht in ROADMAP.md (Wellen 22 bis 36) und OPEN.md
(ab Welle 39).

| Welle | Ideen | Inhalt |
|---|---|---|
| 22 | 1 bis 10 | Benchmark mit echten Agenten (`tests/agent_bench.py`), `recipe NAME`, `critique`, `build scene.yaml`, visuelle Regression (`tests/test_visual.py`), schnellerer Client-Start (`clientlib.py`), pip-Paket, Dockerfile, `init`; dabei gefunden: `mat` als Name oder Farbe, Outlines in Cycles, `engine="AUTO"`, qc `toon-cycles` |
| 24 | 11 bis 18 | Kompatibilität: nächtliche CI gegen Daily Builds und ARM, `doctor` und `doctor --fix` für ältere Versionen, Cycles statt EEVEE ohne GPU-Kontext, `render_setup(device="GPU")`, Python-3.8-Hinweis, `noui.py` gemessen und entfernt |
| 25 | 19 bis 28 | Kanal und Robustheit: Unix-Socket, Grenzen für Größe, Verbindungen und falsche Tokens, `start --watch`, `restart`, Checkpoint `auto`, Speicherwarnungen, `gc`, `history`/`replay`, `--name`, `start --sandbox`, `render` gibt lange Renders ab, `render --detach N` |
| 26 | 29 bis 35 | Geschwindigkeit (einzeln in der Tabelle) |
| 27 | 36 bis 45 | Modellierhilfen: `bevel()`, `subdivide()`, `solidify()`, `decimate()`, `remesh()`, `text()`, `room()`, `stairs()`, `terrain()`, `rock()` |
| 28 | 46 bis 55 | Bauen und Anordnen: `scatter()`, `align()`, `distribute()`, `fit_inside()`, `bisect()`, `pipe()`, `furniture()`, `plant()`, `from_heightmap()`, `from_svg()` |
| 29 | 56 bis 65 | Formkorrekturen und Materialien: `symmetrize()`, `boolean()`-Meldungen, `lowpoly()`, `glass()`, `metal()`, `plastic()`, `fabric()`, `skin()`, `cel()`, `wood()`, `marble()`, `rust()`, `decal()`, `bake_textures()` |
| 30 | 66 bis 75 | Look-Entwicklung: `texture_set()`, `palette()`, `nodes()`, `kelvin()`, `lights(ratio=)`, `time_of_day()`, `fog()`; check `W albedo`, `W uv-stretch`, `W no-bloom` |
| 31 | 76 bis 85 | Einstellungen: `light_link()`, `exposure(every=)`, `hdri(sun=)`, `dolly()`, `orbit()`, `crane()`, `handheld()`, `compose()`; check `W no-shadow` |
| 32 | 86 bis 95 | Schnitte und Bewegung: `lens_for()`, `focus(fstop="auto")`, `ease()`, `bounce()`, `pop()`, `fade()`; check `W short-shot`, `W cut-jump`, `W tilted`, `W camera-through`, `W title-safe` |
| 33 | 96 bis 105 | Animationswerkzeuge: `walk_cycle()`, `retime()`, `layer()`, `morph()`, `beats()`/`on_beat()`, `camera_shake()`, `track --csv`; check `W fast-motion`, `W camera-jerk`, `W intersect` auf jedem Bild |
| 34 | 106 bis 115 | Figuren und Effekte: `figure()`, `expression()`, `lipsync()`, `ik()`, `auto_rig()`, BVH `load()` und `retarget()`, `emit()`, `smoke()`, `water()`; check `W volume-loss` |
| 35 | 116 bis 125 | Vom Drehbuch zur Szene: `shot()`, `shot_list()`, `accept()` und Kriterien, `shotlist`, `storyboard`, `sheet --shots`, `build` mit `shots:`/`accept:`, `build --plan`, `recipe brief` |
| 36 | 126 bis 135 | Simulationen und Geometry Nodes: `grass()`, `hair()`, `soft()`, `shatter()`, `simulate`, check `E sim-explodes`/`E fell-through`, `nodes_text()`, `geonodes()`, `along()`, Rezepte fence, chain, lamps |
| 37 | 136 bis 145 | Text, 2D und Ausgabe: check `E node-error`, `api NODE`/`api examples`, `title_card()`, `subtitles()`, `lower_third()`, `credits()`, `titles()`, `sheet` eines Videos, `draw()`, `chart()`, Video als GIF, WebM, MOV, MKV |
| 38 | 146 bis 155 | Lieferung und Looks: `video --prores`, `passes()`/EXR, `camera_360()`, `stereo()`, `social()`, `product_sheet()`, `watermark()`, `inbetween`, `check --loop`, `thumbnail`, `tone()`, `grade` mit .cube-LUTs |
| 39 | 156 bis 160, 163 bis 167 | Compositing-Looks (`post(flare=, defocus=)`, `backdrop()`, `shadow_catcher()`, `shot_color()`); Austausch (`export --for unity/unreal/godot/print`, Roundtrip mit Rig, `printable()`, `library()`) |
| 40 | 168 bis 177 | Das Bild beurteilt: `relief()`, `reference()`, `silhouette()`, `match_camera()`, `critique` findet mehr, `imgstats` misst Rauschen, `W flicker-region`, `angle A B [C]`, Ziel als Name |
| 41 | 178 bis 187 | Vergleichen und weniger Tokens: `imgstats --at`, `scene --diff`, `--terse`, Beispiele unter `help NAME`, `explain`, `fix:`, `vars`, `stats --budget`, `try`/`if`/`unless`/`\|\|` in `do` |
| 42 | 188 bis 197 | Graustufenbilder für die Layoutprüfung, `run --dry`, Jobs (Prioritäten, alle abbrechen, Fortschritt beim Baken, Meldung am Ende), abgestürzte Jobs mit `--missing` neu starten, `checkpoint --prune`, Benchmark mit 20 bis 50 Aufträgen und sein Verlauf über die Commits |
| 43 | 198 bis 207 | Fuzzing des Kanals, `run_all.py` parallel, Coverage, wackelige Tests finden, Tests unter CPU-Drosselung, CLAUDE.md-Varianten für andere Agenten, kurzes englisches README, Changelog aus den Commits, MCP-Server, GitHub Action „Prompt rein, Video raus“ |
| nach 43 | 208 bis 210 | einzeln in der Tabelle |
| 44 | 211 bis 220 | Token-Ökonomie & KI-Steuerung: `scene-tree`, `look --grid/--depth/--normal/--id/--diff`, `build --estimate`, `macro`, `prompt-context`, Micro-Checkpoints, `--json`-Fehler, `agent-hints` |
| 45 | 221 bis 230 | Architektur, Innenräume & Stadtbau: `floorplan()`, `roof()`, `window()`, `door()`, `building()`, `road()`, `intersection()`, `bridge()`, `city_block()`, `interior_dress()`, `curtain()`, `rug()`, `cable()`, `wire()` |
| 46 | 231 bis 240 | Prozedurales Modeling & Hard-Surface: `panel_cut()`, `greeble()`, `array_radial()`/`array_grid()`/`array_linear()`, `gear()`, `bolt()`, `spring()`, `packaging()`, `sign()`, `neon()`, `loft()`, `sweep()`, `retopo_quad()`, `lod()`, `explode_view()`/`explode_lines()` |
| 47 | 241 bis 250 | Materialien, Shader & Textur-Pipeline: `wear()`, `dirt()`, `moss()`, `wet()`, `puddles()`, `triplanar()`, `caustics()`, `screen()`, `hologram()`, `gradient_mat()`, `iridescent()`, `pack_orm()`, `udim_setup()`, `mat_replace()` |
| 48 | 251 bis 260 | Kamera, Regie & Motion-Graphics: `rack_focus()`, `dolly_zoom()`, `split_screen()`, `callout()`, `reveal()`, `kinetic_text()`, `counter()`, `transition()`, `match_cut()`, `blocking_pass()` |
| 49 | 261 bis 270 | Sound, Musik & Audio-Synchronisation: `sfx-synth`, `audio_events()`, `audio_mix()`, `audio_react()`, `voiceover_sync()`, `subtitles --style karaoke`, `check --audio`, `ambience()`, `lip_phonemes()`, `video --review` |
| 50 | 271 bis 280 | Figuren, Animation & Physik-Erweiterungen: `run_cycle()`, `idle_cycle()`, `look_at()`, `secondary_motion()`, `crowd()`, `rain()`, `snow()`, `conveyor()`, `path_traffic()`, `piston()`/`hinge()`/`wheel_roll()`, `pose_library()`, `fluid_pour()`, `cloth_drape()` |
| 51 | 281 bis 290 | Qualitätsprüfung & Auto-Heilung: `autofix`, `W scale-unapplied`, `W over-subdivided`, `W shadow-acne`/`W light-leak`, `W color-contrast`, `W motion-pop`, `W seam-visible`, `W orphan-data`, `check --profile`, `visual-diff` |
| 52 | 291 bis 300 | Blender-Source, Performance & Infrastruktur: `--shm`, `checkpoint --ram`, Cloud-Spot-Worker, Layer-Render-Cache, `--deterministic`, `kit/`-Split, C++-Fast-Path, Headless-Vulkan-EEVEE, Live-GUI-Pick/Scrub, `stats --profile` |
| 53 | 301 bis 310 | Ökosystem, Workflows & Agent-Integration: `variants`, `batch-csv`, `from_cad()`, `web_export`, `turntable_html`, `look_preset`, `ext add`, `merge_scenes`, `report --html`, `bench --vlm-judge` |
