"""Wave 50 Camera, Direction, VSE Editing & Audio-Sync helpers (Ideas 271-280)."""
import json
import os
import struct
import wave

REFERENCE = """\
  vse_assemble(shots, transitions="cut", fade_frames=8)                         assemble VSE timeline with cuts, crossfades, J/L-cuts
  audio_mix(music=None, sfx=None, voice=None, ducking=True, duck_db=-12.0)      multi-channel VSE audio mix with automatic voice ducking
  audio_reactive(obj, prop, wav_path, band="bass", start=1, end=72, scale=1.0)  drive object property from WAV bass/mid/high energy
  foley_markers(events, out_path=None)                                          create timeline markers & optional JSON/EDL export
  rack_focus(target_a, target_b, f1=1, f2=36, fstop=2.0, camera=None)           pull DOF focus smoothly between two targets
  vertigo_zoom(target, f1=1, f2=48, start_lens=28.0, end_lens=85.0)             Hitchcock dolly-zoom keeping subject framing constant
  camera_rig_car(vehicle, mode="chase", distance=5.5, height=1.8)               vehicle camera rig (chase/hood/wheel/drone)
  anamorphic(ratio=2.39, flare_tint="#4cc9f0", camera=None)                     widescreen aspect, oval bokeh & horizontal glare
  animatic(shots)                                                               fast Workbench pre-vis setup with markers & burn-in notes
  match_cut(shot_a_obj, shot_b_obj, camera_a, camera_b)                         align camera_b framing to match shot_a_obj apparent size
"""


def _cin_resolve_obj(obj):
    ob = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    if ob is None:
        raise ValueError("object not found: {!r}".format(obj))
    return ob


def _cin_resolve_camera(camera=None):
    cam = _cin_resolve_obj(camera) if camera is not None else bpy.context.scene.camera
    if cam is None or cam.type != "CAMERA":
        raise ValueError("no active camera found")
    return cam


def _cin_vse_strips(scene):
    seq = scene.sequence_editor or scene.sequence_editor_create()
    strips = getattr(seq, "strips", None)
    if strips is None:
        strips = seq.sequences
    return seq, strips


def _cin_hex_to_rgb(hex_color):
    h = str(hex_color).lstrip("#")
    if len(h) == 6:
        return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)
    return (0.3, 0.8, 0.95)


def vse_assemble(shots, transitions="cut", fade_frames=8):
    """Assemble shots into Blender's VSE with cut, crossfade, j_cut, or l_cut transitions."""
    valid = ("cut", "crossfade", "j_cut", "l_cut")
    if transitions not in valid:
        raise ValueError("vse_assemble: unknown transition {!r} (use {})".format(
            transitions, ", ".join(valid)
        ))
    sc = bpy.context.scene
    _seq, strips = _cin_vse_strips(sc)
    cursor = 1
    created = []
    overlap = max(1, int(fade_frames)) if transitions != "cut" else 0

    for idx, shot in enumerate(shots):
        name = shot.get("name", "Shot_{:02d}".format(idx + 1))
        dur = max(2, int(shot.get("frames", 24)))
        path = shot.get("path")
        channel = 2 if (transitions == "crossfade" and idx % 2 == 1) else 1
        start = max(1, cursor - (overlap if (idx > 0 and transitions == "crossfade") else 0))

        if path and os.path.isfile(path):
            ext = os.path.splitext(path)[1].lower()
            if ext in (".mp4", ".mov", ".mkv", ".avi", ".webm"):
                st = strips.new_movie(name, path, channel, start)
            else:
                st = strips.new_image(name, path, channel, start)
                st.frame_final_duration = dur
        else:
            st = strips.new_color(name, channel, start, start + dur)
            st.color = shot.get("color", (0.15 + (idx * 0.17) % 0.7, 0.25, 0.35))

        audio_path = shot.get("audio")
        if audio_path and os.path.isfile(audio_path):
            a_start = max(1, start - overlap) if transitions == "j_cut" else (
                start + overlap if transitions == "l_cut" else start
            )
            strips.new_sound(name + "_Audio", audio_path, 4, a_start)

        created.append({"name": st.name, "start": int(st.frame_start), "end": int(st.frame_final_end)})
        cursor = int(st.frame_final_end)

    sc.frame_start = 1
    sc.frame_end = max(1, cursor - 1)
    return {"transition": transitions, "strips": created, "frame_end": sc.frame_end}


def audio_mix(music=None, sfx=None, voice=None, ducking=True, duck_db=-12.0):
    """Load music, sfx, and voice WAV/audio strips into VSE and optionally duck music under voice."""
    sc = bpy.context.scene
    _seq, strips = _cin_vse_strips(sc)
    added = {}
    voice_strip = None
    music_strip = None

    if voice and os.path.isfile(voice):
        voice_strip = strips.new_sound("Mix_Voice", voice, 1, 1)
        added["voice"] = voice_strip.name
    if sfx and os.path.isfile(sfx):
        s_strip = strips.new_sound("Mix_SFX", sfx, 2, 1)
        added["sfx"] = s_strip.name
    if music and os.path.isfile(music):
        music_strip = strips.new_sound("Mix_Music", music, 3, 1)
        added["music"] = music_strip.name

    ducked = False
    if ducking and music_strip is not None and voice_strip is not None:
        duck_gain = max(0.05, min(1.0, 10.0 ** (float(duck_db) / 20.0)))
        v0 = int(voice_strip.frame_start)
        v1 = int(voice_strip.frame_final_end)
        ramp = 4
        for frame, vol in (
            (max(1, v0 - ramp), 1.0),
            (v0, duck_gain),
            (v1, duck_gain),
            (v1 + ramp, 1.0),
        ):
            music_strip.volume = vol
            music_strip.keyframe_insert(data_path="volume", frame=frame)
        ducked = True
    return {"channels": added, "ducked": ducked}


def _cin_read_wav_mono(wav_path):
    with wave.open(wav_path, "rb") as wf:
        n_ch = wf.getnchannels()
        sw = wf.getsampwidth()
        rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)
    if sw == 2:
        total = len(raw) // 2
        vals = struct.unpack("<{}h".format(total), raw)
        scale = 32768.0
    elif sw == 1:
        vals = [b - 128 for b in raw]
        scale = 128.0
    else:
        raise ValueError("audio_reactive: only 8-bit or 16-bit PCM WAV supported")
    if n_ch > 1:
        mono = [sum(vals[i:i + n_ch]) / (n_ch * scale) for i in range(0, len(vals), n_ch)]
    else:
        mono = [v / scale for v in vals]
    return rate, mono


def audio_reactive(obj, prop, wav_path, band="bass", start=1, end=72, scale=1.0):
    """Drive an object property (scale/location_z/energy) from WAV bass, mid, or high energy."""
    if band not in ("bass", "mid", "high"):
        raise ValueError("audio_reactive: band must be bass, mid, or high")
    if not os.path.isfile(wav_path):
        raise ValueError("audio_reactive: WAV file not found: {!r}".format(wav_path))
    ob = _cin_resolve_obj(obj)
    rate, samples = _cin_read_wav_mono(wav_path)
    fps = float(bpy.context.scene.render.fps or 24)
    spf = max(1, int(rate / fps))
    f0 = int(start)
    f1 = max(f0 + 1, int(end))

    energies = []
    for idx in range(f1 - f0 + 1):
        i0 = idx * spf
        chunk = samples[i0:i0 + spf]
        if not chunk:
            energies.append(0.0)
            continue
        if band == "high":
            vals = [chunk[i] - chunk[i - 1] for i in range(1, len(chunk))] or chunk
        elif band == "bass":
            win = max(2, min(16, len(chunk) // 4 or 2))
            acc = 0.0
            vals = []
            for s in chunk:
                acc = acc * (1.0 - 1.0 / win) + s * (1.0 / win)
                vals.append(acc)
        else:
            vals = chunk
        rms = math.sqrt(sum(v * v for v in vals) / float(len(vals)))
        energies.append(rms)

    peak = max(energies) or 1.0
    norm = [e / peak for e in energies]
    amp = float(scale)

    for offset, val in enumerate(norm):
        frame = f0 + offset
        if prop == "scale":
            s = 1.0 + val * amp
            ob.scale = (s, s, s)
            ob.keyframe_insert(data_path="scale", frame=frame)
        elif prop == "location_z":
            ob.location.z = val * amp
            ob.keyframe_insert(data_path="location", index=2, frame=frame)
        elif prop == "energy" and ob.type == "LIGHT":
            ob.data.energy = 10.0 + val * 100.0 * amp
            ob.data.keyframe_insert(data_path="energy", frame=frame)
        else:
            raise ValueError("audio_reactive: unsupported prop {!r}".format(prop))
    return {"object": ob.name, "prop": prop, "band": band, "frames": len(norm)}


def foley_markers(events, out_path=None):
    """Create timeline markers for foley/sound events and optionally write JSON or EDL."""
    sc = bpy.context.scene
    fps = int(sc.render.fps or 24)
    added = []
    for ev in events:
        frame = int(ev.get("frame", 1))
        label = str(ev.get("label", "foley"))
        m = sc.timeline_markers.new(label, frame=frame)
        added.append({"frame": m.frame, "label": m.name, "type": ev.get("type", "sfx")})

    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        if out_path.lower().endswith(".edl"):
            lines = ["TITLE: BLENDER_AI_FIRST_FOLEY", "FCM: NON-DROP FRAME"]
            for idx, item in enumerate(added, 1):
                f = max(0, item["frame"] - 1)
                tc = "{:02d}:{:02d}:{:02d}:{:02d}".format(
                    f // (fps * 3600), (f // (fps * 60)) % 60, (f // fps) % 60, f % fps
                )
                lines.append("{:03d}  AX       A     C        {} {} {} {}".format(
                    idx, tc, tc, tc, tc
                ))
                lines.append("* FROM CLIP NAME: {}".format(item["label"]))
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        else:
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump({"fps": fps, "events": added}, fh, indent=2)
    return {"count": len(added), "out_path": out_path, "events": added}


def rack_focus(target_a, target_b, f1=1, f2=36, fstop=2.0, camera=None):
    """Smoothly pull camera DOF focus distance from target_a at f1 to target_b at f2."""
    cam = _cin_resolve_camera(camera)
    ob_a = _cin_resolve_obj(target_a)
    ob_b = _cin_resolve_obj(target_b)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = None
    cam.data.dof.aperture_fstop = max(0.7, float(fstop))

    bpy.context.scene.frame_set(int(f1))
    d_a = max(0.05, (ob_a.matrix_world.translation - cam.matrix_world.translation).length)
    cam.data.dof.focus_distance = d_a
    cam.data.dof.keyframe_insert(data_path="focus_distance", frame=int(f1))

    bpy.context.scene.frame_set(int(f2))
    d_b = max(0.05, (ob_b.matrix_world.translation - cam.matrix_world.translation).length)
    cam.data.dof.focus_distance = d_b
    cam.data.dof.keyframe_insert(data_path="focus_distance", frame=int(f2))
    return {"camera": cam.name, "dist_a": round(d_a, 3), "dist_b": round(d_b, 3), "fstop": float(fstop)}


def vertigo_zoom(target, f1=1, f2=48, start_lens=28.0, end_lens=85.0, camera=None):
    """Classic Hitchcock dolly-zoom keeping subject apparent size constant while changing lens."""
    cam = _cin_resolve_camera(camera)
    tgt = _cin_resolve_obj(target)
    t_pos = tgt.matrix_world.translation.copy()
    c_pos = cam.matrix_world.translation.copy()
    axis = c_pos - t_pos
    d0 = max(0.5, axis.length)
    direction = axis.normalized() if axis.length > 1e-4 else Vector((0.0, -1.0, 0.0))

    l0 = max(10.0, float(start_lens))
    l1 = max(10.0, float(end_lens))
    d1 = d0 * (l1 / l0)

    cam.location = t_pos + direction * d0
    cam.keyframe_insert(data_path="location", frame=int(f1))
    cam.data.lens = l0
    cam.data.keyframe_insert(data_path="lens", frame=int(f1))

    cam.location = t_pos + direction * d1
    cam.keyframe_insert(data_path="location", frame=int(f2))
    cam.data.lens = l1
    cam.data.keyframe_insert(data_path="lens", frame=int(f2))
    return {"camera": cam.name, "d_start": round(d0, 3), "d_end": round(d1, 3), "lens": [l0, l1]}


def camera_rig_car(vehicle, mode="chase", distance=5.5, height=1.8, name=None):
    """Create a vehicle-mounted or chase camera rig (chase, hood, wheel, drone)."""
    offsets = {
        "chase": (0.0, -float(distance), float(height)),
        "hood": (0.0, 0.6, float(height) * 0.65),
        "wheel": (1.4, -1.2, 0.45),
        "drone": (float(distance) * 0.7, -float(distance) * 0.9, float(height) * 2.5),
    }
    if mode not in offsets:
        raise ValueError("camera_rig_car: unknown mode {!r} (use {})".format(
            mode, ", ".join(sorted(offsets))
        ))
    veh = _cin_resolve_obj(vehicle)
    cam_name = name or ("CarCam_" + mode)
    cdata = bpy.data.cameras.new(cam_name + "_data")
    cdata.lens = 24.0 if mode in ("hood", "wheel") else 35.0
    cam = bpy.data.objects.new(cam_name, cdata)
    cam.parent = veh
    cam.location = offsets[mode]
    bpy.context.collection.objects.link(cam)

    con = cam.constraints.new("TRACK_TO")
    con.target = veh
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    bpy.context.scene.camera = cam
    return cam


def anamorphic(ratio=2.39, flare_tint="#4cc9f0", camera=None):
    """Configure anamorphic widescreen aspect ratio, oval bokeh, and optional horizontal glare."""
    sc = bpy.context.scene
    cam = _cin_resolve_camera(camera)
    sc.render.resolution_y = max(64, int(round(sc.render.resolution_x / max(1.0, float(ratio)))))
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_ratio = 2.0

    glare_added = False
    if hasattr(sc, "use_nodes"):
        sc.use_nodes = True
        nt = getattr(sc, "node_tree", None)
        if nt is not None:
            rl = next((n for n in nt.nodes if n.type == "R_LAYERS"), None)
            comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None)
            if rl is not None and comp is not None:
                glare = nt.nodes.new("CompositorNodeGlare")
                if hasattr(glare, "glare_type"):
                    glare.glare_type = "STREAKS"
                if hasattr(glare, "streaks"):
                    glare.streaks = 2
                nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
                nt.links.new(glare.outputs["Image"], comp.inputs["Image"])
                glare_added = True
    return {
        "resolution": [sc.render.resolution_x, sc.render.resolution_y],
        "aperture_ratio": cam.data.dof.aperture_ratio,
        "flare_tint": _cin_hex_to_rgb(flare_tint),
        "glare_node": glare_added,
    }


def animatic(shots):
    """Configure fast Workbench pre-vis timeline markers and burn-in director notes."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.use_stamp = True
    sc.render.use_stamp_frame = True
    sc.render.use_stamp_marker = True
    sc.render.use_stamp_note = True

    cursor = 1
    notes = []
    for idx, shot in enumerate(shots):
        name = str(shot.get("name", "Shot_{:02d}".format(idx + 1)))
        dur = max(1, int(shot.get("frames", 24)))
        note = str(shot.get("note", ""))
        sc.timeline_markers.new(name, frame=cursor)
        notes.append("{}: {}".format(name, note) if note else name)
        cursor += dur
    sc.frame_start = 1
    sc.frame_end = max(1, cursor - 1)
    sc.render.stamp_note_text = " | ".join(notes)[:120]
    return {"engine": sc.render.engine, "shots": len(shots), "frame_end": sc.frame_end}


def match_cut(shot_a_obj, shot_b_obj, camera_a, camera_b):
    """Position camera_b so shot_b_obj matches shot_a_obj's apparent screen height in camera_a."""
    ob_a = _cin_resolve_obj(shot_a_obj)
    ob_b = _cin_resolve_obj(shot_b_obj)
    cam_a = _cin_resolve_camera(camera_a)
    cam_b = _cin_resolve_camera(camera_b)

    size_a = max(0.05, max(ob_a.dimensions))
    size_b = max(0.05, max(ob_b.dimensions))
    dist_a = max(0.2, (ob_a.matrix_world.translation - cam_a.matrix_world.translation).length)
    ratio_a = size_a / (dist_a / max(1.0, cam_a.data.lens))
    cam_b.data.lens = cam_a.data.lens
    dist_b = max(0.2, (size_b * cam_b.data.lens) / max(1e-4, ratio_a))

    axis_b = cam_b.matrix_world.translation - ob_b.matrix_world.translation
    dir_b = axis_b.normalized() if axis_b.length > 1e-4 else Vector((0.0, -1.0, 0.0))
    cam_b.location = ob_b.matrix_world.translation + dir_b * dist_b
    return {
        "camera_b": cam_b.name,
        "lens": cam_b.data.lens,
        "distance_a": round(dist_a, 3),
        "distance_b": round(dist_b, 3),
    }
