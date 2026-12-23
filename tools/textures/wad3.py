"""WAD3 (GoldSrc miptex) writer + reader. numpy only.

Lump layout (type 0x43):
  char name[16]; u32 width, height; u32 offsets[4]   (40-byte header)
  mip0 (w*h) mip1 (w/2*h/2) mip2 (/4) mip3 (/8) 8-bit indices
  u16 256; 768-byte palette; 2 pad bytes
WAD: "WAD3", i32 numlumps, i32 diroffset; lumps; directory of 32-byte entries
  (i32 filepos, i32 disksize, i32 size, i8 type, i8 compression, i16 pad, char name[16]).
"""
import struct


def miptex_lump(name, width, height, mips, palette):
    """mips: list of 4 bytes objects; palette: 768 bytes."""
    assert len(name) <= 15, name
    assert width % 16 == 0 and height % 16 == 0, (name, width, height)
    assert len(palette) == 768
    for lvl, m in enumerate(mips):
        assert len(m) == (width >> lvl) * (height >> lvl), (name, lvl)
    offs, o = [], 40
    for m in mips:
        offs.append(o)
        o += len(m)
    head = struct.pack("<16sII4I", name.encode("ascii"), width, height, *offs)
    return head + b"".join(mips) + struct.pack("<H", 256) + palette + b"\0\0"


def write_wad(path, lumps):
    """lumps: list of (name, lump_bytes)."""
    names = [n.lower() for n, _ in lumps]
    assert len(set(names)) == len(names), "duplicate texture names"
    data, dirs, off = bytearray(), bytearray(), 12
    for name, body in lumps:
        pad = (-len(body)) % 4
        body = body + b"\0" * pad
        dirs += struct.pack("<iiibbh16s", off, len(body), len(body), 0x43, 0, 0, name.encode("ascii"))
        data += body
        off += len(body)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sii", b"WAD3", len(lumps), off))
        f.write(data)
        f.write(dirs)
    return off + len(dirs)


def read_wad(path):
    """Return list of dicts {name, width, height, mips[4] (bytes), palette (768 bytes)}. Validates structure."""
    buf = open(path, "rb").read()
    magic, n, diro = struct.unpack_from("<4sii", buf, 0)
    assert magic == b"WAD3", magic
    out = []
    for i in range(n):
        filepos, disk, size, typ, comp, _pad, rawname = struct.unpack_from("<iiibbh16s", buf, diro + 32 * i)
        dname = rawname.split(b"\0")[0].decode("ascii")
        assert typ == 0x43 and comp == 0, (dname, typ, comp)
        mname, w, h, o0, o1, o2, o3 = struct.unpack_from("<16sII4I", buf, filepos)
        mname = mname.split(b"\0")[0].decode("ascii")
        assert mname.lower() == dname.lower(), (mname, dname)
        mips = []
        for lvl, o in enumerate((o0, o1, o2, o3)):
            ln = (w >> lvl) * (h >> lvl)
            mips.append(buf[filepos + o: filepos + o + ln])
        pal_off = filepos + o3 + (w >> 3) * (h >> 3)
        ncol, = struct.unpack_from("<H", buf, pal_off)
        assert ncol == 256, (dname, ncol)
        pal = buf[pal_off + 2: pal_off + 2 + 768]
        assert pal_off + 2 + 768 <= filepos + disk, dname
        out.append(dict(name=dname, width=w, height=h, mips=mips, palette=pal, size=disk))
    return out
