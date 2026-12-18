"""Check every Mach-O in a bundle: arm64, has a code signature, and all
@rpath/@loader_path/@executable_path dependencies resolve inside the bundle."""
import os, sys
from macholib.MachO import MachO
from macholib.mach_o import LC_RPATH, LC_CODE_SIGNATURE, CPU_TYPE_NAMES

ROOT = sys.argv[1]
EXE = sys.argv[2]  # main executable path, for @executable_path
problems, n = [], 0

def is_macho(p):
    with open(p, "rb") as f:
        return f.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")

for dp, _, fs in os.walk(ROOT):
    for fn in fs:
        p = os.path.join(dp, fn)
        if os.path.islink(p) or not is_macho(p):
            continue
        n += 1
        m = MachO(p)
        if len(m.headers) != 1:
            problems.append(("fat", p)); continue
        h = m.headers[0]
        cpu = CPU_TYPE_NAMES.get(h.header.cputype)
        if cpu != "ARM64":
            problems.append(("arch " + str(cpu), p))
        cmds = [c[0].cmd for c in h.commands]
        if LC_CODE_SIGNATURE not in cmds:
            problems.append(("unsigned", p))
        rpaths = []
        for lc, cmd, data in h.commands:
            if lc.cmd == LC_RPATH:
                rpaths.append(data.split(b"\0", 1)[0].decode())
        loader = os.path.dirname(p)
        def sub(s):
            return s.replace("@loader_path", loader).replace("@executable_path", os.path.dirname(EXE))
        for _i, _kind, name in h.walkRelocatables():
            if name.startswith("/"):
                continue
            if name.startswith("@rpath/"):
                ok = any(os.path.exists(os.path.join(sub(r), name[7:])) for r in rpaths)
            else:
                ok = os.path.exists(sub(name))
            if not ok:
                problems.append(("missing " + name, p))

print("checked", n, "Mach-O files")
for kind, p in problems:
    print(kind, "->", os.path.relpath(p, ROOT))
print("problems:", len(problems))
