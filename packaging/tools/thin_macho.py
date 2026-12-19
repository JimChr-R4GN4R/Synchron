"""Thin universal (fat) Mach-O files in a tree down to one architecture.

Usage: python thin_macho.py <dir> <arm64|x86_64>
Each slice inside a fat file is a complete Mach-O with its own code signature,
so copying the slice bytes out keeps that signature valid.
"""
import os, struct, sys

ROOT, ARCH = sys.argv[1], sys.argv[2]
CPU = {"arm64": 0x0100000C, "x86_64": 0x01000007}[ARCH]

def thin(path):
    with open(path, "rb") as f:
        head = f.read(8)
        if len(head) < 8:
            return False
        magic, n = struct.unpack(">II", head)
        if magic == 0xCAFEBABE:
            entsize, fmt = 20, ">iiIII"
        elif magic == 0xCAFEBABF:
            entsize, fmt = 32, ">iiQQII"
        else:
            return False
        if n > 10:  # Java class files share the CAFEBABE magic
            return False
        for _ in range(n):
            e = struct.unpack(fmt, f.read(entsize))
            cputype, off, size = e[0], e[2], e[3]
            if cputype == CPU:
                f.seek(off)
                data = f.read(size)
                break
        else:
            return False
    mode = os.stat(path).st_mode
    tmp = path + ".thin"
    with open(tmp, "wb") as o:
        o.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    return True

count = 0
for dp, _, fs in os.walk(ROOT):
    for fn in fs:
        p = os.path.join(dp, fn)
        if os.path.islink(p) or not os.path.isfile(p):
            continue
        if thin(p):
            count += 1
print(f"thinned {count} files to {ARCH}")
