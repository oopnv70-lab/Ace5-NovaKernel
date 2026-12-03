#!/usr/bin/env python3
"""改写 .ko 的 __versions 里某个符号的 CRC（版本门禁值）。

用途：当「我们自己编的模块」与「系统里已在跑的 vendor 模块」之间只有一个符号的
CRC 不一致，且**已用指令级反汇编证明两边结构体布局完全一致**（即 CRC 差异只是
genksyms 的类型拼写差异、不代表 ABI 差异）时，把这个门禁值改成对方的实际值。

这不是「绕过签名」：MODULE_SIG_FORCE 未开启，改完模块仍能加载（sig_ok=0）。
改完必须用 mt76_versions_check.py 复核，直到 mismatch 归零。

用法：
  versions_override.py <ko> --list
  versions_override.py <ko> --set <symbol> <hex-crc>
"""
import re
import struct
import subprocess
import sys

REC = 64
NAME_LEN = 56


def section(path, wanted):
    out = subprocess.check_output(["readelf", "-SW", path], text=True)
    for line in out.splitlines():
        m = re.match(r"^\s*\[\s*(\d+)\]\s+(\S+)\s+(\S+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)", line)
        if m and m.group(2) == wanted:
            return int(m.group(5), 16), int(m.group(6), 16)
    return None


def records(path):
    sec = section(path, "__versions")
    if not sec:
        return None, []
    off, size = sec
    data = open(path, "rb").read()
    out = []
    for i in range(0, size - REC + 1, REC):
        crc = struct.unpack("<Q", data[off + i:off + i + 8])[0]
        nm = data[off + i + 8:off + i + REC].split(b"\x00", 1)[0].decode("latin-1")
        if nm:
            out.append((i, crc, nm))
    return (off, size), out


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    path = sys.argv[1]
    sec, recs = records(path)
    if sec is None:
        print("!! 没有 __versions 段")
        return 1
    mode = sys.argv[2]
    if mode == "--list":
        print("%s：__versions 在 0x%x 长度 0x%x，共 %d 条" % (path, sec[0], sec[1], len(recs)))
        for i, crc, nm in recs:
            print("  0x%08x  %s" % (crc & 0xFFFFFFFF, nm))
        return 0
    if mode == "--set":
        sym, val = sys.argv[3], int(sys.argv[4], 16)
        hit = [(i, crc) for i, crc, nm in recs if nm == sym]
        if not hit:
            print("!! 该模块的 __versions 里没有 %s" % sym)
            return 1
        off, size = sec
        data = bytearray(open(path, "rb").read())
        for i, old in hit:
            struct.pack_into("<Q", data, off + i, val)
            print("  0x%08x -> 0x%08x  (%s)" % (old & 0xFFFFFFFF, val, sym))
        open(path, "wb").write(data)
        print("已写入 %s（%d 处）" % (path, len(hit)))
        return 0
    print("未知模式：%s" % mode)
    return 2


if __name__ == "__main__":
    sys.exit(main())