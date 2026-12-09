# The Blender side of the example extension: runs after kit.py and qc.py, in their namespace
# (bpy, math, Vector and every helper are there). Its public functions are helpers in `run`.


def hello_text(who="you"):
    """The greeting of the command hello."""
    if not who.strip():
        raise ValueError("hello_text: whom to greet?")
    return "hello {:s}, from Blender {:s}".format(who, bpy.app.version_string)
