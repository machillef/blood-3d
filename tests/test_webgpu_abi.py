"""Compares app/src/webgpu.blood with the C headers of wgpu-native, since the Blood compiler never sees them."""
from pathlib import Path
import os
import platform
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent


def wgpu_archive():
    """Return Blood's cached native archive directory for wgpu-native on this host."""
    target = {"x86_64": "linux-x64", "aarch64": "linux-arm64"}.get(platform.machine())
    if not target:
        raise RuntimeError(f"wgpu-native: unsupported machine {platform.machine()}")
    manifest = (ROOT / "app/package.blood").read_text()
    match = re.search(rf'target:\s*"{target}"[^}}]*?sha256:\s*"([0-9a-f]{{64}})"', manifest)
    if not match:
        raise RuntimeError(f"wgpu-native: missing sha256 for {target} in app/package.blood")
    cache = Path(os.environ.get("BLOOD_PKG_CACHE") or (Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "blood/v1/pkgs"))
    archive = cache / "native" / match.group(1)
    if not archive.is_dir():
        subprocess.run(["blood", "pkg", "fetch"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    if not archive.is_dir():
        raise RuntimeError(f"wgpu-native: missing {archive}")
    return archive


SIZES = {"u16": 2, "u32": 4, "i32": 4, "f32": 4, "u64": 8, "f64": 8}
C_TYPES = {"u16": "uint16_t", "u32": "uint32_t", "i32": "int32_t", "f32": "float", "u64": "uint64_t", "f64": "double"}
FLOATS = {"f32", "f64"}


def split(text):
    """Splits at commas outside brackets."""
    return [part.strip() for part in re.split(r",(?![^\[<{]*[\]>}])", text) if part.strip()]


def checks(source, headers):
    """C code that only compiles when `source` agrees with the headers, and how many things it compares."""
    headers = re.sub(r"/\*.*?\*/|//[^\n]*", "", headers, flags=re.S)
    lines, seen = ['#include "webgpu/wgpu.h"', "#include <stddef.h>"], [0, 0, 0]
    structs = re.findall(r"/// (WGPU[^\n]*)\n@repr\(C\)[^\n]*\npriv struct (\w+) \{ (.*) \}", source)
    real_names = {name: names.split() for names, name, _ in structs}
    for names, name, body in structs:
        fields = [re.match(r"(\w+): (\w+)", f).groups() for f in split(body)]
        lines.append(f"typedef struct {{ {' '.join(f'{C_TYPES.get(t, t)} {f};' for f, t in fields)} }} {name};")
        for real in names.split():
            c_body = re.search(rf"typedef struct {real} \{{(.*?)\n\}}", headers, re.S)[1]
            c_fields = [re.search(r"(\w+)$", f.strip())[1] for f in c_body.split(";") if f.strip()]
            if len(c_fields) != len(fields):
                raise AssertionError(f"{name} has {len(fields)} fields, {real} has {len(c_fields)}")
            lines.append(f'_Static_assert(sizeof({name}) == sizeof({real}), "{name}: size of {real}");')
            for (field, kind), c_field in zip(fields, c_fields):
                a, b = f"(({name}*)0)->{field}", f"(({real}*)0)->{c_field}"
                same = f"offsetof({name}, {field}) == offsetof({real}, {c_field}) && sizeof({a}) == sizeof({b})"
                if kind in SIZES:
                    same += f" && {int(kind in FLOATS)} == _Generic({b}, float: 1, double: 1, default: 0)"
                lines.append(f'_Static_assert({same}, "{name}.{field}: {real}.{c_field}");')
                seen[0] += 1
    for name, value, real in re.findall(r"priv const (\w+): \w+ = (\w+) // (\w+)", source):
        lines.append(f'_Static_assert({real} == {value}{"ull" if len(value) > 10 else ""}, "{name}: {real}");')
        seen[1] += 1
    service = re.search(r"extern service Native \{\n(.*?)\n\}", source, re.S)[1]
    functions = {name: (re.sub("WGPU_EXPORT|WGPU_NULLABLE", "", result).strip(), params) for result, name, params in
                 re.findall(r"^ *([\w *]+?)\b(wgpu[A-Z]\w*)\(([^;()]*)\)[^;()]*;", headers, re.M)}
    for args, back, symbol in re.findall(r"fn \w+\((.*)\)(?: -> (\w+))? = \"(\w+)\"", service):
        # What each argument looks like to C: a size, and whether it is a pointer that Blood made.
        given, owners = [], {}
        for arg in split(args):
            kind = arg.split(": ", 1)[1]
            struct = re.search(r"[A-Z]\w+(?=\W*$)", kind)
            if struct and struct[0] in real_names:
                owners[len(given)] = real_names[struct[0]]
            if "[" in kind:
                given += ["pointer"] + ([] if arg.startswith("@ptr") else [8])
            elif kind in SIZES and not arg.startswith("mut "):
                given.append(SIZES[kind])
            else:
                given.append(f"sizeof({kind})" if arg.startswith("move ") else "pointer")
        result, params = functions[symbol]
        wanted = split(params)
        if len(wanted) != len(given):
            raise AssertionError(f"{symbol} takes {len(wanted)} arguments, not {len(given)}")
        for i, (size, param) in enumerate(zip(given, wanted)):
            kind = re.sub(r"WGPU_NULLABLE|\w+$", "", param).strip()
            size = 8 if size == "pointer" else size
            if given[i] == "pointer" and "*" not in kind:
                raise AssertionError(f"{symbol}: argument {i} is no pointer in C")
            if i in owners and re.search(r"WGPU\w+", kind)[0] not in owners[i]:
                raise AssertionError(f"{symbol}: argument {i} is {kind} in C")
            lines.append(f'_Static_assert(sizeof({kind}) == {size}, "{symbol}: argument {i}");')
        if (result == "void") != (not back):
            raise AssertionError(f"{symbol} returns {result}")
        if back:
            lines.append(f'_Static_assert(sizeof({result}) == {SIZES[back]}, "{symbol}: result");')
        seen[2] += 1
    return "\n".join(lines) + "\n", seen


class WebgpuAbi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = wgpu_archive()
        cls.source = (ROOT / "app/src/webgpu.blood").read_text()
        cls.headers = "".join((cls.archive / "include/webgpu" / name).read_text() for name in ("webgpu.h", "wgpu.h"))

    def compile(self, source):
        code, seen = checks(source, self.headers)
        run = subprocess.run(["clang", "-std=c11", "-fsyntax-only", f"-I{self.archive / 'include'}", "-xc", "-"], cwd=ROOT, input=code,
                             text=True, capture_output=True)
        return run.returncode == 0, run.stderr, seen

    def test_every_declaration_matches_the_headers(self):
        same, errors, seen = self.compile(self.source)
        self.assertTrue(same, errors)
        # Nothing slipped past the patterns above.
        self.assertEqual(self.source.count("@repr(C)"), len(re.findall(r"/// WGPU", self.source)))
        self.assertEqual(seen[1], self.source.count("priv const "))
        self.assertEqual(seen[2], self.source.count('= "wgpu'))
        self.assertGreater(seen[0], 200)

    def test_a_wrong_declaration_is_found(self):
        for right, wrong in [("offset: u64 = 0, row: u32", "offset: u32 = 0, row: u32"),
                             ("minify: u32 = 0, between: u32 = 0, least_level: f32", "minify: u32 = 0, between: f32 = 0.0, least_level: f32"),
                             ("LOAD_CLEAR: u32 = 0x2", "LOAD_CLEAR: u32 = 0x1"),
                             ("fn set_stencil(pass: u64, value: u32)", "fn set_stencil(pass: u64, value: u64)")]:
            self.assertIn(right, self.source)
            self.assertFalse(self.compile(self.source.replace(right, wrong))[0], wrong)
        with self.assertRaisesRegex(AssertionError, "wgpuDeviceCreateBuffer: argument 1"):
            self.compile(self.source.replace("desc: BufferDesc)", "desc: TextureDesc)"))


if __name__ == "__main__":
    unittest.main()
