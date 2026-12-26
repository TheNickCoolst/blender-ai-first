"""Headless tests for Wave 50 cinema extension pack (Ideas 271-280).

    python3 tests/test_wave50.py /path/to/blender       # or a Python with the bpy module
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "packs", "cinema")


def client(*argv, extensions=None, directory=None):
    env = dict(os.environ)
    env.pop("BLENDER_AI_FIRST_EXTENSIONS", None)
    if extensions:
        env["BLENDER_AI_FIRST_EXTENSIONS"] = os.pathsep.join(extensions)
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def _write_test_wav(path, seconds=0.5, rate=8000):
    n = int(seconds * rate)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = [int(16000 * math.sin(2.0 * math.pi * 220.0 * i / rate)) for i in range(n)]
        wf.writeframes(struct.pack("<{}h".format(n), *frames))


def test_wave50_in_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        wav_path = os.path.join(directory, "tone.wav")
        edl_path = os.path.join(directory, "foley.edl")
        _write_test_wav(wav_path)

        environ = dict(os.environ)
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
        try:
            process, _session = start(blender, directory)
        finally:
            os.environ.clear()
            os.environ.update(environ)
        try:
            setup_code = """
import bmesh
for name, loc, sz in (('NearObj', (0, 0, 0), 1.0), ('FarObj', (0, 6, 0), 2.0), ('CarObj', (0, 0, 0), 1.5)):
    m = bpy.data.meshes.new(name + '_m')
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=sz)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(name, m)
    o.location = loc
    bpy.context.collection.objects.link(o)

cam_a_d = bpy.data.cameras.new('CamA_d')
cam_a = bpy.data.objects.new('CamA', cam_a_d)
cam_a.location = (0, -4, 1)
bpy.context.collection.objects.link(cam_a)
bpy.context.scene.camera = cam_a

cam_b_d = bpy.data.cameras.new('CamB_d')
cam_b = bpy.data.objects.new('CamB', cam_b_d)
cam_b.location = (0, 2, 1)
bpy.context.collection.objects.link(cam_b)

r_vse = vse_assemble([{'name': 'S1', 'frames': 20}, {'name': 'S2', 'frames': 20}], transitions='crossfade', fade_frames=4)
r_mix = audio_mix(music={wav!r}, voice={wav!r}, ducking=True)
r_ar = audio_reactive('NearObj', 'scale', {wav!r}, band='bass', start=1, end=12, scale=0.5)
r_fol = foley_markers([{'frame': 5, 'label': 'step_L'}, {'frame': 12, 'label': 'door_slam'}], out_path={edl!r})
r_car = camera_rig_car('CarObj', mode='chase', distance=5.0, height=1.6)
r_ani = animatic([{'name': 'Intro', 'frames': 15, 'note': 'Wide shot'}, {'name': 'Hero', 'frames': 15}])
r_mc = match_cut('NearObj', 'FarObj', 'CamA', 'CamB')

bpy.context.scene.camera = cam_a
result = {
    'vse_strips': len(r_vse['strips']),
    'mix_ducked': r_mix['ducked'],
    'ar_frames': r_ar['frames'],
    'foley_count': r_fol['count'],
    'car_cam': r_car.name,
    'animatic_engine': r_ani['engine'],
    'match_dist_b': r_mc['distance_b'],
}
""".format(wav=wav_path, edl=edl_path)

            code, out, err = client("run", "-c", setup_code, extensions=[PACK], directory=directory)
            ok_core = False
            if code == 0:
                d = json.loads(out)
                ok_core = (
                    d.get("vse_strips") == 2 and
                    d.get("mix_ducked") is True and
                    d.get("ar_frames") == 12 and
                    d.get("foley_count") == 2 and
                    os.path.isfile(edl_path) and
                    d.get("car_cam") == "CarCam_chase" and
                    d.get("animatic_engine") == "BLENDER_WORKBENCH" and
                    d.get("match_dist_b", 0) > 0
                )
            check("vse_assemble, audio_mix, audio_reactive, foley_markers, car_rig, animatic, match_cut work",
                  ok_core, out + err)

            code, out, err = client("rack-focus", "NearObj", "FarObj", "--f1", "1", "--f2", "24",
                                    extensions=[PACK], directory=directory)
            ok_rf = code == 0 and json.loads(out).get("dist_b", 0) > json.loads(out).get("dist_a", 0)
            check("rack-focus CLI pulls focus from NearObj to FarObj", ok_rf, out + err)

            code, out, err = client("vertigo-zoom", "NearObj", "--start-lens", "28", "--end-lens", "84",
                                    extensions=[PACK], directory=directory)
            ok_vz = code == 0 and json.loads(out).get("d_end", 0) > json.loads(out).get("d_start", 0)
            check("vertigo-zoom CLI couples dolly distance to focal length", ok_vz, out + err)

            code, out, err = client("anamorphic", "--ratio", "2.39",
                                    extensions=[PACK], directory=directory)
            ok_ana = code == 0 and json.loads(out).get("aperture_ratio") == 2.0
            check("anamorphic CLI sets widescreen resolution and oval bokeh", ok_ana, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_wave50_in_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
