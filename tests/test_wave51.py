"""Headless tests for Wave 51 rig_anim extension pack (Ideas 281-290).

    python3 tests/test_wave51.py /path/to/blender       # or a Python with the bpy module
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "packs", "rig_anim")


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


def test_wave51_in_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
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
arm = bpy.data.armatures.new('HeroRig_data')
rig = bpy.data.objects.new('HeroRig', arm)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for bname, head, tail in (
    ('spine', (0, 0, 0.8), (0, 0, 1.3)),
    ('head', (0, 0, 1.3), (0, 0, 1.6)),
    ('eye.L', (-0.05, -0.1, 1.5), (-0.05, -0.15, 1.5)),
    ('index.L', (-0.4, 0, 1.0), (-0.5, 0, 1.0)),
    ('thumb.L', (-0.4, -0.05, 1.0), (-0.45, -0.1, 1.0)),
    ('tail_1', (0, 0.1, 0.8), (0, 0.3, 0.8)),
    ('tail_2', (0, 0.3, 0.8), (0, 0.5, 0.8)),
    ('foot.L', (-0.15, 0, 0.1), (-0.15, -0.2, 0.0)),
):
    eb = arm.edit_bones.new(bname)
    eb.head = head
    eb.tail = tail
bpy.ops.object.mode_set(mode='OBJECT')

for cname, loc in (('TargetCube', (2.0, -2.0, 1.5)), ('PropCube', (0.0, 0.0, 0.5)), ('AgentSrc', (0.0, 0.0, 0.0))):
    m = bpy.data.meshes.new(cname + '_mesh')
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=0.4)
    bm.to_mesh(m)
    bm.free()
    o = bpy.data.objects.new(cname, m)
    o.location = loc
    bpy.context.collection.objects.link(o)

tgt = bpy.data.objects['TargetCube']
tgt.location = (0.0, 0.0, 1.0)
tgt.keyframe_insert(data_path='location', frame=1)
tgt.location = (3.0, 0.0, 1.0)
tgt.keyframe_insert(data_path='location', frame=24)

r_idle = idle_motion('HeroRig', style='breathing', frames=24)
r_look = look_at_natural('HeroRig', 'TargetCube', start=1, duration=12)
r_hand = hand_pose('HeroRig', side='L', preset='fist', frame=1)
r_rag = ragdoll('PropCube', trigger_frame=10, mass=2.0)
r_sec = secondary_motion('HeroRig', ['tail_1', 'tail_2'], start=1, end=12)
r_foot = foot_lock('HeroRig', 'foot.L', start=1, end=10, floor_z=0.0)
r_spr = spring_bone('PropCube', 'TargetCube', start=1, end=20, freq=2.5, damp=0.4)

result = {
    'idle_bones': r_idle['bones'],
    'look_cons': len(r_look['constraints']),
    'hand_posed': len(r_hand['bones_posed']),
    'rag_bodies': len(r_rag['bodies']),
    'sec_bones': len(r_sec['bones']),
    'foot_frames': r_foot['frames'],
    'spring_frames': r_spr['frames'],
}
"""
            code, out, err = client("run", "-c", setup_code, extensions=[PACK], directory=directory)
            ok_core = False
            if code == 0:
                d = json.loads(out)
                ok_core = (
                    d.get("idle_bones", 0) >= 2 and
                    d.get("look_cons", 0) >= 2 and
                    d.get("hand_posed", 0) >= 2 and
                    d.get("rag_bodies") == 1 and
                    d.get("sec_bones") == 2 and
                    d.get("foot_frames") == 10 and
                    d.get("spring_frames") == 20
                )
            check("idle, look_at, hand_pose, ragdoll, secondary, foot_lock, spring_bone work",
                  ok_core, out + err)

            code, out, err = client("pose-lib", "HeroRig", "save", "--name", "fist_pose",
                                    extensions=[PACK], directory=directory)
            ok_save = code == 0 and json.loads(out).get("action") == "save"
            code2, out2, err2 = client("pose-lib", "HeroRig", "list",
                                       extensions=[PACK], directory=directory)
            ok_list = code2 == 0 and "fist_pose" in json.loads(out2)
            check("pose-lib CLI saves and lists named poses", ok_save and ok_list, out + err + out2 + err2)

            code, out, err = client("motion-trail", "TargetCube", "--start", "1", "--end", "24",
                                    extensions=[PACK], directory=directory)
            check("motion-trail CLI creates 3D arc curve",
                  code == 0 and "Trail_TargetCube" in out, out + err)

            code, out, err = client("crowd-gen", "AgentSrc", "--count", "4", "--frames", "24",
                                    extensions=[PACK], directory=directory)
            ok_crowd = code == 0 and json.loads(out).get("count") == 4
            check("crowd-gen CLI creates 4 instanced crowd agents", ok_crowd, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_wave51_in_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
