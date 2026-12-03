#!/usr/bin/env python3
"""比对 .ko 的 __versions（模块期望的符号 CRC）与 vendor 基线。

用途：mt76 系列模块运行时要用系统已加载的 vendor cfg80211/mac80211 提供的符号，
内核 check_version() 会逐符号比对 CRC；不一致就是
  "disagrees about version of symbol xxx" + "Unknown symbol (err -22)"，拒绝加载。
本脚本把差异提前算出来，而不是等设备上 dmesg 才看到。

用法：
  mt76_versions_check.py <ko1> [ko2 ...]
  （自动读取同目录/上级的 vendor-crc/*.crc.tsv 作为基线）
"""
import os
import re
import struct
import subprocess
import sys

REC = 64  # struct modversion_info: unsigned long crc(8) + char name[MODULE_NAME_LEN(56)]


def find_section(path, wanted):
    out = subprocess.check_output(["readelf", "-SW", path], text=True)
    for line in out.splitlines():
        m = re.match(
            r"^\s*\[\s*(\d+)\]\s+(\S+)\s+(\S+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)",
            line,
        )
        if m and m.group(2) == wanted:
            return int(m.group(5), 16), int(m.group(6), 16)
    return None


def read_versions(path):
    sec = find_section(path, "__versions") or find_section(path, ".versions")
    if not sec:
        return {}
    off, size = sec
    blob = open(path, "rb").read()[off : off + size]
    res = {}
    if size % REC:
        print("  !! %s: __versions 大小 %d 不是 %d 的整数倍，记录结构假设可能不成立"
              % (path, size, REC))
    for i in range(0, len(blob) - REC + 1, REC):
        crc = struct.unpack("<Q", blob[i : i + 8])[0]
        name = blob[i + 8 : i + REC].split(b"\x00", 1)[0].decode("latin-1")
        if name:
            res[name] = crc & 0xFFFFFFFF  # 内核按 u32 比较
    return res


def load_baselines(root):
    base = {}
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            if not fn.endswith(".crc.tsv"):
                continue
            for line in open(os.path.join(dirpath, fn), encoding="utf-8"):
                parts = line.split()
                if len(parts) >= 2:
                    base[parts[0]] = int(parts[1], 16)
    return base


def main():
    kos = sys.argv[1:]
    if not kos:
        print("用法: mt76_versions_check.py <ko...>")
        return 2
    here = os.path.dirname(os.path.abspath(__file__))
    base = load_baselines(os.path.join(here, "vendor-crc"))
    if not base:
        print("!! 没找到 vendor 基线（tools/vendor-crc/*.crc.tsv）")
        return 2
    print("vendor 基线符号数：%d" % len(base))
    total_cmp = total_mis = 0
    for ko in kos:
        v = read_versions(ko)
        if not v:
            print("%s: 没有 __versions（不可能，MODVERSIONS=y）" % os.path.basename(ko))
            continue
        cmp_n = 0
        mis = []
        for name, crc in v.items():
            if name in base:
                cmp_n += 1
                if base[name] != crc:
                    mis.append((name, crc, base[name]))
        total_cmp += cmp_n
        total_mis += len(mis)
        tag = "OK" if not mis else "MISMATCH %d" % len(mis)
        print("%-34s versions=%-4d 可比对=%-4d  %s" % (os.path.basename(ko), len(v), cmp_n, tag))
        for name, a, b in mis[:12]:
            print("    %-40s ours=0x%08x vendor=0x%08x" % (name, a, b))
    print("-" * 60)
    print("合计：可比对符号 %d，不一致 %d" % (total_cmp, total_mis))
    return 1 if total_mis else 0


if __name__ == "__main__":
    sys.exit(main())