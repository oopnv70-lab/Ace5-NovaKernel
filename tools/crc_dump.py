#!/usr/bin/env python3
"""Dump exported symbol CRCs (__kcrctab -> __crc_*) from a .ko / vmlinux.
Usage: crcdump.py file1 [file2 ...]   -> writes <basename>.crc.tsv next to the file
"""
import re
import struct
import subprocess
import sys


def sections(path):
    out = subprocess.check_output(["readelf", "-SW", path], text=True)
    secs = {}
    for line in out.splitlines():
        m = re.match(r"^\s*\[\s*(\d+)\]\s+(\S+)\s+(\S+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)", line)
        if m:
            secs[int(m.group(1))] = (m.group(2), int(m.group(5), 16), int(m.group(6), 16))
    return secs


def crcs(path):
    secs = sections(path)
    data = open(path, "rb").read()
    out = subprocess.check_output(["readelf", "-sW", path], text=True)
    res = {}
    for line in out.splitlines():
        m = re.match(r"^\s*\d+:\s+([0-9a-fA-F]+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\S+)", line)
        if not m:
            continue
        val = int(m.group(1), 16)
        shndx = int(m.group(6))
        name = m.group(7)
        if not name.startswith("__crc_"):
            continue
        if shndx in secs:
            sname, off, size = secs[shndx]
            if sname.startswith("__kcrctab") and val + 4 <= size:
                res[name[6:]] = struct.unpack("<I", data[off + val:off + val + 4])[0]
    return res


def main():
    for path in sys.argv[1:]:
        r = crcs(path)
        print("%s: %d exported CRCs" % (path, len(r)))
        for k, v in list(r.items())[:5]:
            print("   %s 0x%08x" % (k, v))
        out = path.rsplit("/", 1)[-1] + ".crc.tsv"
        with open(out, "w") as f:
            for k, v in sorted(r.items()):
                f.write("%s\t0x%08x\n" % (k, v))
        print("   ->", out)


if __name__ == "__main__":
    main()
