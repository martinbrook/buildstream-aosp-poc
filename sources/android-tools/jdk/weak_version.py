"""Let a 64-bit library load although libc.so.6 does not have a version that it asks for: weak_version.py FILE VERSION"""

import struct
import sys

SHT_GNU_VERNEED = 0x6FFFFFFE
VER_FLG_WEAK = 2

path, version = sys.argv[1], sys.argv[2].encode()
with open(path, "rb") as f:
    data = bytearray(f.read())

section_offset, = struct.unpack_from("<Q", data, 0x28)
size, count = struct.unpack_from("<HH", data, 0x3A)
sections = [struct.unpack_from("<IIQQQQIIQQ", data, section_offset + i * size) for i in range(count)]
needed = next(s for s in sections if s[1] == SHT_GNU_VERNEED)
strings = sections[needed[6]][4]

found = False
entry = needed[4]
while True:
    _, versions, _, first, following = struct.unpack_from("<HHIII", data, entry)
    item = entry + first
    for _ in range(versions):
        _, flags, _, name, next_item = struct.unpack_from("<IHHII", data, item)
        if data[strings + name:data.index(0, strings + name)] == version:
            struct.pack_into("<H", data, item + 4, flags | VER_FLG_WEAK)
            found = True
        item += next_item
    if not following:
        break
    entry += following

if not found:
    sys.exit(f"{path} does not ask for {sys.argv[2]}")
with open(path, "wb") as f:
    f.write(data)
