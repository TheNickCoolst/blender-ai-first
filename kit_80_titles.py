"""kit_80_titles.py (kit part, loaded with the other kit_*.py parts).

Titles, draw, charts, GIF/video helpers, node problems, API examples of nodes.
"""

# -----------------------------------------------------------------------------
# Wave 37, text, 2D and output: titles over the film (a card, subtitles, a lower third,
# credits) that video sets as text strips, Grease Pencil lines, charts of a CSV file,
# what Blender marks red in node trees, GIF and WebM, a sheet of a video.

# Text over the film as a title program puts it: a title card, subtitles, a lower third,
# rolling credits. Kept in the scene (scene["aif_titles"], saved with the .blend); `video` sets
# them over the frames as text strips of the sequencer, the frames stay as rendered.
_TITLE_KINDS = ("card", "subtitle", "lower", "credits")


def _title_list(scene):
    """The titles of the scene as plain dicts."""
    return [item.to_dict() if hasattr(item, "to_dict") else dict(item)
            for item in scene.get("aif_titles", [])]


def _title_time(value, fps, what, seconds=False):
    """Frames from the start of the film of a time: frames (48), seconds ("2 s", 2.5),
    "1:02.5" or "00:01:02,500" (as in a .srt file); seconds: a bare number is seconds."""
    if seconds and not isinstance(value, bool) and re.fullmatch(
            r"\s*\d+(?:\.\d+)?\s*", str(value)):
        return round(float(value) * fps)
    if isinstance(value, str):
        found = re.fullmatch(r"\s*(?:(\d+):)?(\d+):(\d+(?:[.,]\d+)?)\s*", value)
        if found:
            hours, minutes, seconds = found.groups()
            total = int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds.replace(",", "."))
            return round(total * fps)
    try:
        return _shot_frames(value, fps)
    except ValueError:
        raise ValueError("{:s}: a time is frames (48), seconds (\"2 s\", 2.5) or \"1:02.5\", "
                         "not {!r}".format(what, value)) from None


def _title_add(entry, same=None):
    """Put a title into the scene, in place of those same(entry) says are the same."""
    scene = bpy.context.scene
    have = [item for item in _title_list(scene) if not (same and same(item))]
    have.append(entry)
    scene["aif_titles"] = have
    return have


def title_card(text, start=1, length="3 s", sub=None, color="#101010", text_color="#f2f2f2",
               fade=0.5):
    """A card over the whole picture, text in its middle (sub: a smaller line under it), from
    frame start for length (frames or "3 s"), fading in and out over fade seconds. `video`
    puts it over the frames. Again at the same start: replaced. Returns the titles."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    frames = _title_time(length, fps, "title_card length")
    col(color), col(text_color)
    return _title_add({"kind": "card", "start": int(start), "frames": frames, "text": str(text),
                       "sub": str(sub) if sub else "", "color": color,
                       "text_color": text_color, "fade": round(float(fade) * fps)},
                      lambda item: item["kind"] == "card" and item["start"] == int(start))


def _srt_lines(path):
    """[(from, to, text)] of a .srt file."""
    with open(path, encoding="utf-8-sig") as fh:
        blocks = re.split(r"\n\s*\n", fh.read().replace("\r\n", "\n").strip())
    lines = []
    for block in blocks:
        rows = block.strip().split("\n")
        when = next((i for i, row in enumerate(rows) if "-->" in row), None)
        if when is None:
            continue
        begin, end = (part.strip() for part in rows[when].split("-->"))
        lines.append((begin, end.split()[0], "\n".join(rows[when + 1:]).strip()))
    if not lines:
        raise ValueError("subtitles: no subtitle in {:s}: blocks of a number, 00:00:01,000 --> "
                         "00:00:03,000 and the text".format(path))
    return lines


def subtitles(lines, size=0.05, color="#ffffff", clear=True):
    """Subtitles at the bottom, centered, on a dark band: lines [(from, to, text)], times in
    seconds (1.5), frames ("36 f") or "0:01.5", or a .srt file; size: of the letters, a share
    of the picture's height. clear: the old ones go first. Returns the titles."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    if isinstance(lines, str):
        if not os.path.isfile(lines):
            raise ValueError("subtitles: no file {:s}; or give [(from, to, text), ...]".format(
                os.path.abspath(lines)))
        lines = _srt_lines(lines)
    col(color)
    entries = []
    for number, row in enumerate(lines):
        if len(row) != 3:
            raise ValueError("subtitles[{:d}]: (from, to, text), not {!r}".format(number, row))
        begin = _title_time(row[0], fps, "subtitles[{:d}]".format(number), seconds=True)
        end = _title_time(row[1], fps, "subtitles[{:d}]".format(number), seconds=True)
        if end <= begin:
            raise ValueError("subtitles[{:d}]: it ends at {!r}, not after it starts at "
                             "{!r}".format(number, row[1], row[0]))
        entries.append({"kind": "subtitle", "start": scene.frame_start + begin,
                        "frames": end - begin, "text": str(row[2]), "size": float(size),
                        "text_color": color})
    # All read before the old ones go: a wrong line leaves them.
    if clear:
        scene["aif_titles"] = [item for item in _title_list(scene) if item["kind"] != "subtitle"]
    for entry in entries:
        _title_add(entry)
    return _title_list(scene)


def lower_third(title, sub=None, start=1, length="4 s", color="#1d3557", text_color="#ffffff"):
    """A name (title) and a line under it (sub, a role) at the bottom left on a band of color,
    sliding in at frame start and out after length. Again at the same start: replaced.
    Returns the titles."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    col(color), col(text_color)
    return _title_add({"kind": "lower", "start": int(start),
                       "frames": _title_time(length, fps, "lower_third length"),
                       "text": str(title), "sub": str(sub) if sub else "", "color": color,
                       "text_color": text_color},
                      lambda item: item["kind"] == "lower" and item["start"] == int(start))


def credits(lines, start=None, length="6 s", color="#000000", text_color="#ffffff"):
    """Rolling credits: lines (a list or text with line breaks) move up over a card from frame
    start (None: they end with the film) for length. Again: replaced. Returns the titles."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    frames = _title_time(length, fps, "credits length")
    text = "\n".join(lines) if isinstance(lines, (list, tuple)) else str(lines)
    first = scene.frame_end - frames + 1 if start is None else int(start)
    col(color), col(text_color)
    return _title_add({"kind": "credits", "start": first, "frames": frames, "text": text,
                       "color": color, "text_color": text_color},
                      lambda item: item["kind"] == "credits")


def _watermark_into(strips, item, edit, channel):
    """The watermark as a strip over the whole film of the edit scene."""
    width, height = edit.render.resolution_x, edit.render.resolution_y
    across, up = _CORNERS[item["corner"]]
    length = edit.frame_end
    if item["text"]:
        mark = _strip_new(strips, "Watermark", 'TEXT', channel, 1, length)
        _strip_text(mark, item["text"], height * item["size"], "#ffffff",
                    (0.03 if across == "LEFT" else 0.97, 0.04 if up == "BOTTOM" else 0.96),
                    (across, up))
    else:
        mark = strips.new_image("Watermark", item["image"], channel, 1, fit_method='ORIGINAL')
        # .duration from Blender 5.1, frame_final_duration before.
        setattr(mark, "duration" if hasattr(mark, "duration") else "frame_final_duration", length)
        picture = bpy.data.images.load(item["image"], check_existing=False)
        try:
            wide, tall = picture.size
        finally:
            bpy.data.images.remove(picture)
        # Its pixels as they are, scaled to its share of the height, moved from the middle.
        scale = height * item["size"] / tall
        mark.transform.scale_x = mark.transform.scale_y = scale
        margin = 0.03 * height
        half_w, half_h = wide * scale / 2, tall * scale / 2
        mark.transform.offset_x = (width / 2 - margin - half_w) * (1 if across == "RIGHT" else -1)
        mark.transform.offset_y = (height / 2 - margin - half_h) * (1 if up == "TOP" else -1)
        mark.blend_type = 'ALPHA_OVER'
    mark.blend_alpha = item["opacity"]


def titles(clear=False):
    """The titles of the scene, a line each (kind, frames, text); clear=True: none left."""
    scene = bpy.context.scene
    if clear:
        scene["aif_titles"] = []
    return ["watermark, all frames: {:s}".format(item["text"] or os.path.basename(
        item["image"])) if item["kind"] == "watermark" else "{:s} {:d}-{:d}: {:s}".format(
            item["kind"], item["start"], item["start"] + item["frames"] - 1,
            item["text"].replace("\n", " / ")[:60])
            for item in sorted(_title_list(scene), key=lambda item: item["start"])]


def _strip_new(strips, name, kind, channel, start, frames):
    """An effect strip (TEXT, COLOR) over frames: frame_end before Blender 4.4, length after."""
    try:
        return strips.new_effect(name, type=kind, channel=channel, frame_start=start,
                                 length=frames)
    except TypeError:
        return strips.new_effect(name, type=kind, channel=channel, frame_start=start,
                                 frame_end=start + frames)


def _strip_color(color):
    """A color as the strips of the sequencer take it: sRGB, not linear as col() gives."""
    return _srgb_tuple(col(color))


def _strip_text(strip, text, size, color, where, anchor=("CENTER", "CENTER"), box=None,
                wrap=0.9):
    """The settings of a text strip, by the names of this Blender (anchor_x or align_x)."""
    strip.text = text
    strip.font_size = max(8, round(size))
    strip.color = (*_strip_color(color), 1.0)
    strip.location = where
    strip.wrap_width = wrap
    for name, value in (("anchor_x", anchor[0]), ("anchor_y", anchor[1])):
        if hasattr(strip, name):
            setattr(strip, name, value)
        else:
            setattr(strip, name.replace("anchor", "align"), value)
    if hasattr(strip, "alignment_x"):
        strip.alignment_x = anchor[0]
    strip.use_shadow = box is None
    if box is not None:
        strip.use_box = True
        strip.box_color = box
        strip.box_margin = 0.012
    strip.blend_type = 'ALPHA_OVER'


def _strip_keys(strip, path, keys):
    """Keys of a strip's property: [(frame, value)]."""
    for frame, value in keys:
        setattr(strip, path, value)
        strip.keyframe_insert(path, frame=frame)


def _titles_into(edit, source, height, factor=1):
    """The titles of the source scene as strips of the edit scene, over the frames on channel 1
    (frame 1 there is the first frame of the film); factor: frames there for one of the scene
    (inbetween)."""
    strips = _strips(edit.sequence_editor)
    shift = 1 - source.frame_start
    channel = 2
    for number, item in enumerate(sorted(_title_list(source), key=lambda t: t["start"])):
        start = round((item["start"] + shift - 1) * factor) + 1
        frames = max(1, round(item["frames"] * factor))
        item = dict(item, fade=round(item.get("fade", 0) * factor))
        name = "Title {:d}".format(number + 1)
        if item["kind"] == "watermark":
            _watermark_into(strips, item, edit, channel)
            channel += 1
        elif item["kind"] == "card":
            back = _strip_new(strips, name + " card", 'COLOR', channel, start, frames)
            back.color = _strip_color(item["color"])
            words = _strip_new(strips, name, 'TEXT', channel + 1, start, frames)
            _strip_text(words, item["text"], height * 0.09, item["text_color"],
                        (0.5, 0.55 if item["sub"] else 0.5))
            made = [back, words]
            if item["sub"]:
                under = _strip_new(strips, name + " sub", 'TEXT', channel + 2, start, frames)
                _strip_text(under, item["sub"], height * 0.045, item["text_color"], (0.5, 0.42))
                made.append(under)
            fade = max(0, min(item["fade"], frames // 2))
            if fade:
                # At the start of the film it stands from the first frame, it only fades out.
                keys = ([(start, 0.0), (start + fade, 1.0)] if start > 1 else []) + [
                    (start + frames - fade, 1.0), (start + frames, 0.0)]
                for strip in made:
                    _strip_keys(strip, "blend_alpha", keys)
            channel += 3
        elif item["kind"] == "subtitle":
            words = _strip_new(strips, name, 'TEXT', channel, start, frames)
            _strip_text(words, item["text"], height * item["size"], item["text_color"],
                        (0.5, 0.06), ("CENTER", "BOTTOM"), box=(0.0, 0.0, 0.0, 0.6), wrap=0.8)
            channel += 1
        elif item["kind"] == "lower":
            band = (*_strip_color(item["color"]), 0.92)
            words = _strip_new(strips, name, 'TEXT', channel, start, frames)
            _strip_text(words, item["text"], height * 0.055, item["text_color"], (0.06, 0.17),
                        ("LEFT", "BOTTOM"), box=band, wrap=0.6)
            made = [words]
            if item["sub"]:
                under = _strip_new(strips, name + " sub", 'TEXT', channel + 1, start, frames)
                _strip_text(under, item["sub"], height * 0.035, item["text_color"],
                            (0.06, 0.1), ("LEFT", "BOTTOM"), box=band, wrap=0.6)
                made.append(under)
            slide = max(1, min(10, frames // 4))
            for strip in made:
                y = strip.location[1]
                _strip_keys(strip, "location", [(start, (-0.5, y)), (start + slide, (0.06, y)),
                                                (start + frames - slide, (0.06, y)),
                                                (start + frames, (-0.5, y))])
            channel += 2
        elif item["kind"] == "credits":
            back = _strip_new(strips, name + " card", 'COLOR', channel, start, frames)
            back.color = _strip_color(item["color"])
            words = _strip_new(strips, name, 'TEXT', channel + 1, start, frames)
            rows = item["text"].count("\n") + 1
            size = height * 0.05
            _strip_text(words, item["text"], size, item["text_color"], (0.5, 0.0),
                        ("CENTER", "TOP"))
            tall = rows * size * 1.3 / height
            _strip_keys(words, "location", [(start, (0.5, -0.02)),
                                            (start + frames, (0.5, 1.02 + tall))])
            channel += 2
    return channel - 2


def draw(name, strokes, color="#111111", thickness=0.02, loc=(0, 0, 0), rot=(90, 0, 0),
         fill=None, closed=False):
    """Lines drawn with Grease Pencil: strokes [[(x, y), ...], ...] in meters on the object's
    plane, which stands facing -Y as text does (rot=(0, 0, 0): flat on the ground); a point may
    be (x, y, z). color and thickness (m) of the lines; fill: a color inside each stroke;
    closed: each ends where it started. Grease Pencil 3 from Blender 4.3, the older one before.
    Again: replaced. Returns the object."""
    scene = bpy.context.scene
    if not strokes or any(len(stroke) < 2 for stroke in strokes):
        raise ValueError("draw: strokes are lists of 2 or more points: [[(0, 0), (1, 1)], ...]")
    rows = [[tuple(float(v) for v in point) + (0.0,) * (3 - len(point)) for point in stroke]
            for stroke in strokes]
    old = bpy.data.objects.get(name)
    if old is not None:
        data = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        for store in (getattr(bpy.data, "grease_pencils_v3", None), bpy.data.grease_pencils):
            if data is not None and data.users == 0 and store is not None and \
                    store.get(data.name) == data:
                store.remove(data)
                break
    mat = bpy.data.materials.get(name + " Ink") or bpy.data.materials.new(name + " Ink")
    if mat.grease_pencil is None:
        bpy.data.materials.create_gpencil_data(mat)
    style = mat.grease_pencil
    style.color = (*col(color), 1.0)
    if bpy.app.version < (5, 1):
        # From 5.1 a stroke is filled by its fill_id, the material only gives the color.
        style.show_stroke = True
        style.show_fill = fill is not None
    if fill is not None:
        style.fill_color = (*col(fill), 1.0)
    new = hasattr(bpy.types, "GreasePencilv3") or not hasattr(bpy.types, "GPencilStroke")
    if new:
        # Blender 4.3 to 4.5 keep Grease Pencil 3 apart; an empty store is false, so no `or`.
        store = getattr(bpy.data, "grease_pencils_v3", None)
        if store is None:
            store = bpy.data.grease_pencils
        data = store.new(name)
        data.materials.append(mat)
        layer = data.layers.new("Lines")
        drawing = layer.frames.new(scene.frame_start).drawing
        drawing.add_strokes([len(stroke) for stroke in rows])
        for number, (stroke, points) in enumerate(zip(drawing.strokes, rows)):
            stroke.cyclic = bool(closed)
            stroke.material_index = 0
            if fill is not None and hasattr(stroke, "fill_id"):
                stroke.fill_id = number + 1
            for point, place in zip(stroke.points, points):
                point.position = place
                point.radius = float(thickness) / 2
    else:
        data = bpy.data.grease_pencils.new(name)
        data.materials.append(mat)
        layer = data.layers.new("Lines")
        frame = layer.frames.new(scene.frame_start)
        for points in rows:
            stroke = frame.strokes.new()
            stroke.display_mode = '3DSPACE'
            stroke.line_width = max(1, round(float(thickness) * 1000))
            stroke.use_cyclic = bool(closed)
            stroke.material_index = 0
            stroke.points.add(len(points))
            for point, place in zip(stroke.points, points):
                point.co = place
                point.pressure = 1.0
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = tuple(math.radians(a) for a in rot)
    return ob


def _chart_rows(data, x, y):
    """(labels, {series: values}) of a CSV file, or of rows [(label, value), ...] or
    [{column: value}, ...]."""
    import csv
    if isinstance(data, str):
        if not os.path.isfile(data):
            raise ValueError("chart: no file {:s}".format(os.path.abspath(data)))
        with open(data, newline="", encoding="utf-8-sig") as fh:
            sample = fh.read(4096)
            fh.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample.strip() else \
                csv.excel
            rows = list(csv.DictReader(fh, dialect=dialect))
    elif data and isinstance(data[0], dict):
        rows = [dict(row) for row in data]
    else:
        rows = [{"label": row[0], "value": row[1]} for row in data]
    if not rows:
        raise ValueError("chart: no rows")
    columns = list(rows[0])

    def number(value):
        try:
            return float(str(value).replace(",", ".") if str(value).count(",") == 1 and
                         "." not in str(value) else value)
        except (TypeError, ValueError):
            return None
    numeric = [c for c in columns if all(number(row[c]) is not None for row in rows)]
    x = x or next((c for c in columns if c not in numeric), columns[0])
    wanted = [y] if isinstance(y, str) else list(y) if y else [c for c in numeric if c != x][:1]
    missing = [c for c in [x] + wanted if c not in columns]
    if missing or not wanted:
        raise ValueError("chart: no column {:s}; there are: {:s}".format(
            ", ".join(missing) or "of numbers", ", ".join(columns)))
    bad = [c for c in wanted if c not in numeric]
    if bad:
        raise ValueError("chart: column {:s} holds more than numbers".format(bad[0]))
    return [str(row[x]) for row in rows], {c: [number(row[c]) for row in rows] for c in wanted}


# Colors of the series of a chart, one after the other.
_CHART_COLORS = ("#2a9d8f", "#e76f51", "#264653", "#e9c46a", "#8ab17d", "#9b5de5")


def chart(data, kind="bar", x=None, y=None, size=(6.0, 3.0), colors=None, name="Chart",
          loc=(0, 0, 0), grow=None, labels=True):
    """A bar or line chart standing on the ground, facing -Y: data a .csv file (the first row
    names the columns) or rows [(label, value)] or [{column: value}]; x: the column of the
    labels (the first that is not numbers), y: a column of values or a list of them, side by
    side, a color each; size (width, height) in meters, the largest value as high; grow
    (start, end): the bars rise, the line draws itself, keyed; labels: names under, values over.
    Again: replaced. Returns the empty that holds it."""
    names, series = _chart_rows(data, x, y)
    if kind not in ("bar", "line"):
        raise ValueError("chart: kind is bar or line, not {!r}".format(kind))
    for old in [o for o in bpy.data.objects if o.get("aif_chart") == name]:
        bpy.data.objects.remove(old, do_unlink=True)
    scene = bpy.context.scene
    holder = bpy.data.objects.new(name, None)
    scene.collection.objects.link(holder)
    holder["aif_chart"] = name
    holder.location = loc
    width, height = float(size[0]), float(size[1])
    values = [v for column in series.values() for v in column]
    top = max(max(values), 0.0)
    low = min(min(values), 0.0)
    scale = height / ((top - low) or 1.0)
    slot = width / len(names)
    palette = list(colors or _CHART_COLORS)
    made = []

    def keep(ob):
        ob.parent = holder
        ob["aif_chart"] = name
        made.append(ob)
        return ob
    ink = flat(name + " Ink", "#333333")
    base = keep(add("cube", ink, name + " Axis", loc=(0, 0, -low * scale), size=1,
                    scale=(width + slot * 0.3, 0.02, 0.01)))
    base.location.x = 0.0
    count = len(series)
    for index, (column, numbers) in enumerate(series.items()):
        mat = pbr("{:s} {:s}".format(name, column), palette[index % len(palette)],
                  roughness=0.5)
        if kind == "bar":
            each = slot * 0.75 / count
            for i, value in enumerate(numbers):
                tall = max(abs(value) * scale, 1e-4)
                cx = -width / 2 + slot * (i + 0.5) - slot * 0.375 + each * (index + 0.5)
                bar = keep(add("cube", mat, "{:s} {:s} {:d}".format(name, column, i + 1),
                               size=1, loc=(cx, 0, -low * scale)))
                bar.data.transform(Matrix.Translation((0, 0, 0.5 if value >= 0 else -0.5)))
                bar.scale = (each * 0.9, each * 0.9, tall)
                if grow:
                    first, last = grow
                    bar.scale.z = 1e-4
                    bar.keyframe_insert("scale", index=2, frame=first)
                    bar.scale.z = tall
                    bar.keyframe_insert("scale", index=2, frame=last)
                if labels:
                    words = keep(text("{:g}".format(value), ink, "{:s} {:s} {:d} value".format(
                        name, column, i + 1), size=min(0.25, slot * 0.3), extrude=0.0,
                        loc=(cx, -each, -low * scale + (tall if value >= 0 else -tall) +
                             (0.06 if value >= 0 else -0.3))))
                    words.parent = holder
        else:
            points = [(-width / 2 + slot * (i + 0.5), 0.0, (value - low) * scale)
                      for i, value in enumerate(numbers)]
            line = keep(tube("{:s} {:s} line".format(name, column), points, 0.03, mat,
                             smooth=False))
            for i, place in enumerate(points):
                keep(add("sphere", mat, "{:s} {:s} {:d}".format(name, column, i + 1),
                         loc=place, radius=0.07))
            if grow:
                first, last = grow
                cut = line.modifiers.new("Grow", 'BUILD')
                cut.frame_start = first
                cut.frame_duration = max(1, last - first)
    if labels:
        for i, label in enumerate(names):
            keep(text(label, ink, "{:s} label {:d}".format(name, i + 1),
                      size=min(0.25, slot * 0.3), extrude=0.0,
                      loc=(-width / 2 + slot * (i + 0.5), -0.05, -low * scale - 0.32)))
        if count > 1:
            for index, column in enumerate(series):
                keep(text(column, pbr("{:s} {:s}".format(name, column),
                                      palette[index % len(palette)]),
                          "{:s} key {:d}".format(name, index + 1), size=0.22, extrude=0.0,
                          loc=(width / 2 + 0.3, -0.05, height - 0.35 * index), align="LEFT"))
    holder.location = loc
    return holder


def _node_problems(tree):
    """What Blender marks red in a node tree, and what leaves it without effect: a line each."""
    found = []
    for link in tree.links:
        if not link.is_valid:
            found.append("{:s}.{:s} -> {:s}.{:s} does not fit ({:s} into {:s})".format(
                link.from_node.name, link.from_socket.name, link.to_node.name,
                link.to_socket.name, link.from_socket.type.lower(),
                link.to_socket.type.lower()))
    for node in tree.nodes:
        if node.mute:
            continue
        if node.bl_idname.endswith("NodeGroup") and node.node_tree is None:
            found.append("{:s}: a group node without a group".format(node.name))
        if node.bl_idname in ("ShaderNodeTexImage", "ShaderNodeTexEnvironment",
                              "CompositorNodeImage"):
            image = node.image
            if image is None:
                found.append("{:s}: no image (renders pink)".format(node.name))
    # A Material Output without input: check says it as E material-output.
    outputs = [n for n in tree.nodes if n.bl_idname in ("ShaderNodeOutputWorld",
                                                        "NodeGroupOutput")]
    if tree.bl_idname == "GeometryNodeTree" and not outputs:
        found.append("no Group Output: the modifier gives nothing")
    for node in outputs:
        if not getattr(node, "is_active_output", True):
            continue
        if node.bl_idname == "NodeGroupOutput" and tree.bl_idname == "ShaderNodeTree":
            continue
        if node.inputs and not any(s.is_linked for s in node.inputs if s.enabled):
            found.append("{:s}: nothing goes into it".format(node.name))
    return found


def aif_node_problems(objects):
    """[(owner, problem)] of the materials and Geometry Nodes of the objects and the world."""
    seen, found = set(), []
    trees = []
    world = bpy.context.scene.world
    if world is not None and world.node_tree is not None:
        trees.append(("world " + world.name, world.node_tree))
    for ob in objects:
        for slot in getattr(ob, "material_slots", ()):
            mat = slot.material
            # use_nodes: always on from Blender 5.0, and deprecated.
            if mat is not None and mat.node_tree is not None and \
                    (bpy.app.version >= (5, 0) or mat.use_nodes):
                trees.append(("material " + mat.name, mat.node_tree))
        for mod in getattr(ob, "modifiers", ()):
            if mod.type == 'NODES' and mod.node_group is not None and mod.show_render:
                trees.append(("{:s} modifier {:s}".format(ob.name, mod.name), mod.node_group))
    for owner, tree in trees:
        # The trees of materials and worlds all have the same name: told apart by where they are.
        if tree.as_pointer() in seen:
            continue
        seen.add(tree.as_pointer())
        found += [(owner, problem) for problem in _node_problems(tree)]
    return found


# video FILE.gif: Blender writes no GIF. Written here: a palette by k-means over pixels of all
# frames, each pixel its nearest color, LZW codes kept at 9 bits (a clear code every 254), so
# no dictionary is needed: larger than a packed GIF, but plain numpy and quick.
_GIF_CLEAR_EVERY = 254


def _gif_palette(frames, colors=256, rounds=8):
    """(colors, 3) uint8: k-means of pixels sampled from all frames (uint8 RGB arrays)."""
    import numpy as np
    rng = np.random.default_rng(0)
    each = max(1, 12000 // len(frames))
    pick = np.concatenate([f.reshape(-1, 3)[rng.integers(0, f.shape[0] * f.shape[1], each)]
                           for f in frames]).astype(np.float32)
    order = np.argsort(pick @ np.array([0.3, 0.59, 0.11], dtype=np.float32))
    centers = pick[order[np.linspace(0, len(pick) - 1, colors).astype(int)]].copy()
    for _ in range(rounds):
        near = np.empty(len(pick), dtype=np.int64)
        for at in range(0, len(pick), 2000):
            part = pick[at:at + 2000]
            near[at:at + 2000] = ((part[:, None, :] - centers[None]) ** 2).sum(axis=2).argmin(1)
        sums = np.zeros((colors, 3), dtype=np.float64)
        np.add.at(sums, near, pick)
        counts = np.bincount(near, minlength=colors)
        used = counts > 0
        centers[used] = (sums[used] / counts[used, None]).astype(np.float32)
    return np.clip(np.round(centers), 0, 255).astype(np.uint8)


def _gif_lookup(palette):
    """The nearest palette index of every color of 5 bits a channel: (32768,) uint8."""
    import numpy as np
    steps = np.arange(32, dtype=np.float32) * 8 + 4
    cells = np.stack(np.meshgrid(steps, steps, steps, indexing="ij"), axis=-1).reshape(-1, 3)
    table = palette.astype(np.float32)
    found = np.empty(len(cells), dtype=np.uint8)
    for at in range(0, len(cells), 4096):
        part = cells[at:at + 4096]
        found[at:at + 4096] = ((part[:, None, :] - table[None]) ** 2).sum(axis=2).argmin(1)
    return found


def _gif_data(indices):
    """The LZW image data of palette indices (uint8), code size 8, as GIF sub-blocks."""
    import numpy as np
    flat = indices.ravel().astype(np.uint16)
    clear, end = 256, 257
    blocks = np.array_split(flat, max(1, math.ceil(len(flat) / _GIF_CLEAR_EVERY)))
    codes = np.concatenate([np.concatenate(([clear], block)) for block in blocks] +
                           [np.array([end], dtype=np.uint16)]).astype(np.uint16)
    bits = ((codes[:, None] >> np.arange(9, dtype=np.uint16)) & 1).astype(np.uint8).ravel()
    bits = np.concatenate((bits, np.zeros((-len(bits)) % 8, dtype=np.uint8)))
    data = np.packbits(bits.reshape(-1, 8), axis=1, bitorder="little").ravel().tobytes()
    out = bytearray([8])
    for at in range(0, len(data), 255):
        chunk = data[at:at + 255]
        out.append(len(chunk))
        out += chunk
    out.append(0)
    return bytes(out)


def _gif_write(path, frames, fps):
    """frames: uint8 (height, width, 3) arrays, top row first; a GIF that loops."""
    import struct
    palette = _gif_palette(frames)
    lookup = _gif_lookup(palette)
    height, width = frames[0].shape[:2]
    delay = max(2, round(100.0 / fps))
    with open(path, "wb") as fh:
        fh.write(b"GIF89a" + struct.pack("<HHBBB", width, height, 0xF7, 0, 0))
        fh.write(palette.tobytes())
        fh.write(b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00")
        for frame in frames:
            small = (frame >> 3).astype(int)
            indices = lookup[(small[..., 0] << 10) | (small[..., 1] << 5) | small[..., 2]]
            fh.write(b"\x21\xf9\x04\x00" + struct.pack("<H", delay) + b"\x00\x00")
            fh.write(b"\x2c" + struct.pack("<HHHHB", 0, 0, width, height, 0))
            fh.write(_gif_data(indices))
        fh.write(b"\x3b")


# Widths of a GIF by the quality of `video`: a GIF holds every pixel of every frame.
_GIF_WIDTH = {"lossless": 960, "high": 640, "medium": 480, "low": 320}


def _ffmpeg_codecs(scene):
    """The video codecs of this Blender's FFmpeg."""
    return scene.render.ffmpeg.bl_rna.properties["codec"].enum_items


def _video_format(scene, path, rate, alpha, prores=False):
    """The output of the edit scene by the ending of path: .webm VP9 (alpha kept when the frames
    have it), .mov .mkv .mp4 H.264; prores: .mov ProRes 422 HQ, 4444 when there is alpha."""
    image = scene.render.image_settings
    if hasattr(image, "media_type"):
        image.media_type = 'VIDEO'
    image.file_format = 'FFMPEG'
    ffmpeg = scene.render.ffmpeg
    ending = os.path.splitext(path)[1].lower()
    if ending == ".webm":
        ffmpeg.format = 'WEBM'
        ffmpeg.codec = 'WEBM'
        ffmpeg.constant_rate_factor = rate
        image.color_mode = 'RGBA' if alpha else 'RGB'
        return
    if prores:
        ffmpeg.format = 'QUICKTIME'
        ffmpeg.codec = 'PRORES'
        ffmpeg.ffmpeg_prores_profile = '4444' if alpha else '422_HQ'
        image.color_mode = 'RGBA' if alpha else 'RGB'
        return
    ffmpeg.format = {".mov": 'QUICKTIME', ".mkv": 'MKV'}.get(ending, 'MPEG4')
    ffmpeg.codec = 'H264'
    ffmpeg.constant_rate_factor = rate


def _frames_alpha(path):
    """True when the picture has see-through pixels."""
    return bool(aif_pixels(path)[:, :, 3].min() < 0.999)


def _video_stills(video, frames, folder):
    """Frames of a video file (1: its first) as folder/0001.png ..., by the sequencer. Returns
    the paths, and the frames the video has."""
    clip = bpy.data.movieclips.load(os.path.abspath(video))
    try:
        width, height = clip.size
        length = clip.frame_duration
    finally:
        bpy.data.movieclips.remove(clip)
    if not length or not width:
        raise ValueError("{:s}: no frames to read".format(video))
    scene = bpy.data.scenes.new("Look")
    paths = []
    try:
        scene.render.resolution_x, scene.render.resolution_y = width, height
        scene.render.resolution_percentage = 100
        scene.view_settings.view_transform = 'Standard'
        editor = scene.sequence_editor_create()
        _strips(editor).new_movie("Film", os.path.abspath(video), 1, 1)
        image = scene.render.image_settings
        if hasattr(image, "media_type"):
            image.media_type = 'IMAGE'
        image.file_format = 'PNG'
        for frame in frames:
            # An animation of one frame: a still renders the frame of another scene.
            frame = max(1, min(length, int(frame)))
            scene.frame_start = scene.frame_end = frame
            scene.render.filepath = os.path.join(folder, "####")
            bpy.ops.render.render(animation=True, scene=scene.name)
            paths.append(os.path.join(folder, "{:04d}.png".format(frame)))
    finally:
        bpy.data.scenes.remove(scene)
    return paths, length


def aif_sheet_video(video, path, count=8, columns=4, width=320):
    """Frames of a video file from its first to its last in one small picture, as sheet makes
    of rendered frames: what the film looks like with its titles. Returns [width, height]."""
    import numpy as np
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        _paths, length = _video_stills(video, [1], folder)
        count = max(1, min(count, length))
        picks = sorted({round(1 + i * (length - 1) / max(1, count - 1)) for i in range(count)})
        paths, _length = _video_stills(video, picks, folder)
        columns = max(1, min(columns, len(paths)))
        width = min([width] + [_picture_size(p)[0] for p in paths])
        cells = [_shrink(aif_pixels(p)[:, :, :3], width) for p in paths]
    tall = max(cell.shape[0] for cell in cells)
    rows = math.ceil(len(cells) / columns)
    sheet = np.zeros((rows * tall, columns * width, 3), dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // columns) * tall, (i % columns) * width
        sheet[y:y + cell.shape[0], x:x + width] = cell
    return aif_save_image(sheet, path)


def _api_node_text(node):
    """The node as a line of nodes() and geonodes(), its inputs as a new node has them."""
    tree = node.id_data
    owner = "material" if tree.bl_idname == "ShaderNodeTree" else "group"
    parts = []
    for socket in node.inputs:
        if not socket.enabled or not hasattr(socket, "default_value"):
            continue
        key = socket.name.replace(" ", "_")
        value = socket.default_value
        if not key.isidentifier() or value is None or isinstance(value, bpy.types.ID):
            continue
        shown = _node_literal(socket.type, value)
        if shown is not None:
            parts.append("{:s}={:s}".format(key, shown))
    return "x = {:s}({:s})".format(_node_words(node, tree, owner), ", ".join(parts))


# api examples: Geometry Nodes trees as geonodes() takes them, each tested (tests/test_titles.py).
API_EXAMPLES = {
    "scatter": ("rocks at random on the faces of the object", '''\
i = Input()
p = DistributePointsOnFaces(i, Density=2, Seed=3)
rock = ObjectInfo(Object="Rock")
turn = RandomValue(data_type="FLOAT_VECTOR", Max=(0, 0, 6.28))
c = InstanceOnPoints(p, Instance=rock.Geometry, Rotation=turn)
Output(JoinGeometry(Geometry=[i, c]))'''),
    "terrain": ("a grid of 10 m, raised and lowered by noise (the object's own mesh goes)", '''\
g = MeshGrid(Size_X=10, Size_Y=10, Vertices_X=100, Vertices_Y=100)
n = Noise(Vector=InputPosition(), Scale=0.3)
up = Math(n.Fac, 2, operation="multiply")
Output(SetPosition(g, Offset=CombineXYZ(Z=up)))'''),
    "ring": ("12 copies of Post on a circle of 3 m, turned with it", '''\
c = CurvePrimitiveCircle(Resolution=64, Radius=3)
p = CurveToPoints(c, Count=12)
post = ObjectInfo(Object="Post")
Output(InstanceOnPoints(p, Instance=post.Geometry, Rotation=p.Rotation))'''),
}


def _api_examples(name):
    """(found, lines, tail) of api examples [NAME]."""
    if not name:
        return True, ["Geometry Nodes trees for geonodes(ob, text), tested: api examples NAME"] + [
            "  {:<8s} {:s}".format(key, what) for key, (what, _text) in API_EXAMPLES.items()], []
    if name not in API_EXAMPLES:
        return False, ["no example {:s}, there are: {:s}".format(name, " ".join(API_EXAMPLES))], []
    what, text = API_EXAMPLES[name]
    return True, ["# {:s}: {:s}".format(name, what), "geonodes(ob, '''"] + text.split("\n") + [
        "''')"], []


