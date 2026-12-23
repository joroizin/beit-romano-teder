"""Minimal glTF 2.0 binary (.glb) writer (numpy for the buffers)."""
import json
import struct

import numpy as np

FLOAT, UINT16, UINT32 = 5126, 5123, 5125
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963


class GLB:
    def __init__(self, asset):
        self.bin = bytearray()
        self.j = {"asset": asset, "scenes": [], "nodes": [], "meshes": [], "materials": [], "textures": [],
                  "images": [], "samplers": [], "accessors": [], "bufferViews": [], "buffers": []}
        self.ext_used = set()

    # ------------------------------------------------------------------ buffers
    def view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += data
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target:
            v["target"] = target
        self.j["bufferViews"].append(v)
        return len(self.j["bufferViews"]) - 1

    def accessor(self, arr, type_, target, minmax=False):
        arr = np.ascontiguousarray(arr)
        if arr.dtype == np.float32:
            ct = FLOAT
        elif arr.dtype == np.uint16:
            ct = UINT16
        else:
            arr = arr.astype(np.uint32)
            ct = UINT32
        bv = self.view(arr.tobytes(), target)
        n = arr.shape[0]
        a = {"bufferView": bv, "componentType": ct, "count": int(n), "type": type_}
        if minmax:
            a["min"] = [float(x) for x in arr.min(axis=0)]
            a["max"] = [float(x) for x in arr.max(axis=0)]
        self.j["accessors"].append(a)
        return len(self.j["accessors"]) - 1

    # ------------------------------------------------------------------ objects
    def add(self, key, obj):
        self.j[key].append(obj)
        return len(self.j[key]) - 1

    def primitive(self, pos, nrm=None, uv=None, idx=None, material=None, uv2=None):
        attrs = {"POSITION": self.accessor(pos.astype(np.float32), "VEC3", ARRAY_BUFFER, minmax=True)}
        if nrm is not None:
            attrs["NORMAL"] = self.accessor(nrm.astype(np.float32), "VEC3", ARRAY_BUFFER)
        if uv is not None:
            attrs["TEXCOORD_0"] = self.accessor(uv.astype(np.float32), "VEC2", ARRAY_BUFFER)
        if uv2 is not None:
            attrs["TEXCOORD_1"] = self.accessor(uv2.astype(np.float32), "VEC2", ARRAY_BUFFER)
        p = {"attributes": attrs, "mode": 4}
        if idx is not None:
            idx = idx.astype(np.uint16 if pos.shape[0] < 65536 else np.uint32).reshape(-1)
            p["indices"] = self.accessor(idx, "SCALAR", ELEMENT_ARRAY_BUFFER)
        if material is not None:
            p["material"] = material
        return p

    def image(self, data, mime, name):
        bv = self.view(data)
        return self.add("images", {"bufferView": bv, "mimeType": mime, "name": name})

    # ------------------------------------------------------------------ output
    def to_json(self):
        j = {k: v for k, v in self.j.items() if v != [] or k in ("asset",)}
        j["buffers"] = [{"byteLength": len(self.bin)}]
        if self.ext_used:
            j["extensionsUsed"] = sorted(self.ext_used)
        return j

    def write(self, path):
        while len(self.bin) % 4:
            self.bin.append(0)
        js = json.dumps(self.to_json(), separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        while len(js) % 4:
            js += b" "
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(js), 0x4E4F534A))
            f.write(js)
            f.write(struct.pack("<II", len(self.bin), 0x004E4942))
            f.write(self.bin)
        return total, js
