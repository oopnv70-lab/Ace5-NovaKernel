# vendor-crc 基线（cfg80211.ko / mac80211.ko 的导出符号 CRC）

## 这是什么

本机 `/vendor_dlkm/lib/modules/{cfg80211,mac80211}.ko` 里，**导出**符号的 CRC 值（`__kcrctab` 段里 `__crc_<sym>` 的内容）。

- `cfg80211.ko.crc.tsv` — 147 条
- `mac80211.ko.crc.tsv` — 132 条

提取环境：PKG110 / ColorOS 16.0.9.400(CN01) / `6.1.141-android14-11-o-g984c12362a16`。
提取命令：`python3 tools/crc_dump.py cfg80211.ko mac80211.ko`（纯 readelf + struct 解析，不依赖 pyelftools）。

## 为什么要留这份基线

mt76 只能编成模块（`=m`），运行时靠系统已加载的 **vendor** cfg80211/mac80211 提供符号。
我们的 mt76.ko 里 `.versions` 段记录的就是「它期望这两个模块导出的 CRC」，
内核 `kernel/module/version.c` 的 `check_version()` 会逐符号比对：

- CRC 一致 → 放行；
- CRC 不一致 → `disagrees about version of symbol xxx` + `Unknown symbol (err -22)`，拒绝加载；
- 模块**没有** `.versions` 段 → 走 `if (versindex == 0) return try_to_force_load(mod, symname) == 0;`，
  默认配置下同样是拒绝。**所以剥段不能当兜底，只能让值真的一致。**

如果我们自编译出来的 cfg80211/mac80211 算出的 CRC 与这份基线不同（说明编译配置和厂商侧有差异），
就按本文件里的真值把 mt76 的 `.versions` 对齐 —— 只改我们自己的模块文件，不动内核源码。

## 注意

系统升级（换 vendor_dlkm）后这两个模块会重新编译，CRC 可能变化，
需要在新系统上重新提取一次基线，否则对齐会失效。
