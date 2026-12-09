import ctypes, sys, os, gc, functools, builtins
print = functools.partial(builtins.print, flush=True)
import numpy as np
def rss():
    with open("/proc/self/statm") as fh:
        return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1048576
print("python", sys.version, "numpy", np.__version__)
libc = ctypes.CDLL(None)
print("mallopt ->", libc.mallopt(-3, 4 * 1024 * 1024))
with open("/proc/self/maps") as fh:
    libs = sorted({l.split()[-1] for l in fh if ".so" in l})
print("\n".join(l for l in libs if any(k in l.lower() for k in ("malloc", "tbb", "numpy", "python"))))
try:
    print("numpy hugepage", np._core.multiarray._get_madvise_hugepage())
except Exception as ex:
    print("hugepage?", ex)
for label in ("ones", "empty", "zeros"):
    before = rss()
    big = getattr(np, label)(300 * 1024 * 1024 // 8)
    if label == "empty":
        big[:] = 1
    during = rss()
    del big
    gc.collect()
    after = rss()
    print(label, before, during, after)
before = rss()
buf = bytearray(300 * 1024 * 1024)
during = rss(); del buf; after = rss()
print("bytearray", before, during, after)
libc.malloc.restype = ctypes.c_void_p
libc.free.argtypes = [ctypes.c_void_p]
p = libc.malloc(300 * 1024 * 1024); ctypes.memset(p, 1, 300 * 1024 * 1024)
during = rss(); libc.free(p); print("libc malloc", during, rss())
libc.malloc_trim(0); print("after malloc_trim", rss())

# As the server: mallopt first, then numpy inside exec in a fresh namespace
ns = {}
exec("import numpy as _np\n_big = _np.ones(300 * 1024 * 1024 // 8)", ns)
during = rss(); exec("del _big", ns); print("exec ns", during, rss())
print("mallinfo2/ stats:"); libc.malloc_stats()
