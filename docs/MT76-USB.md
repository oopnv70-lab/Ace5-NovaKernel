# mt76 外接 USB 无线网卡：为什么需要「版本门禁修正」

## 结论

15 个 mt76 模块在本机（PKG110 / 6.1.141-android14-11 / ColorOS 16.0.9.400）上**全部加载成功**，
不使用、不修改任何 vendor 模块，内置 WiFi（`qca_cld3_kiwi_v2`）不受影响。

唯一需要动的，是我们自己编的 `mt76.ko` / `mt7601u.ko` 里各 **1 个 8 字节值**：
`__versions` 段中 `ieee80211_alloc_hw_nm` 的 CRC，从 `0x73502186` 改为 vendor 的实际值 `0xc1e8db04`。

## 这不是「绕过签名」，是门禁值误报

原状态：不修的话，`insmod mt76.ko` 直接被内核拒：

```
mt76: disagrees about version of symbol ieee80211_alloc_hw_nm
mt76: Unknown symbol ieee80211_alloc_hw_nm (err -22)
```

判断「是不是真 ABI 差异」，用的全是本机实测数据，不是推测：

| 证据 | 结果 |
|---|---|
| 导出符号集合（vendor vs 本树） | mac80211 各 132 个、cfg80211 各 147 个，**完全相同** |
| 逐符号 CRC 比对 | 两个模块**各只有 1 个**不同（mac80211：`ieee80211_alloc_hw_nm`；cfg80211：`wiphy_new_nm`） |
| `ieee80211_alloc_hw_nm` 逐指令比对 | 395 / 395 条，**每条字段位移一字不差** |
| `ieee80211_register_hw` 逐指令比对 | 758 / 758 条，位移全同 |
| `ieee80211_free_hw` | 66 / 66 条，位移全同 |
| `wiphy_register` | 593 / 593 条，位移全同 |
| `wiphy_unregister` | 233 / 233 条，位移全同 |
| 改后 `insmod`（15 个） | **全部 ok**，`qca_cld3_kiwi_v2` 仍挂在 `cfg80211` 上 |

→ `struct ieee80211_ops` / `ieee80211_hw` / `wiphy` / `cfg80211_ops` 布局完全一致。
CRC 差异来自 genksyms 对类型拼写（如 `u32` 与 `unsigned int`）的编码不同，不涉及 ABI。

## 工具

```sh
# 列出某个 .ko 的 __versions 全部记录
python3 tools/versions_override.py <ko> --list

# 改写某个符号的门禁值
python3 tools/versions_override.py <ko> --set ieee80211_alloc_hw_nm 0xc1e8db04

# 改完必须复核，直到 mismatch 归零
python3 tools/mt76_versions_check.py <ko...>
```

`tools/vendor-crc/*.crc.tsv` 是从本机 `/vendor_dlkm/lib/modules/` 提取的基线；
系统升级（`vendor_dlkm` 变化）后必须重新提取，否则基线过期。

## 交付形态

KSU 模块包 `PKG110-mt76-ksu-27-legacy.zip`：装一次、重启、插上 OTG 即出 `wlan1`，零命令。
固件放 `<模块目录>/firmware/`，由 `post-fs-data.sh` 把 `firmware_class/parameters/path` 指过去。

## 遗留

- 模块签名失效（`sig_ok=0`）。本机未开 `MODULE_SIG_FORCE`，不影响加载。
- 仅验证「模块能加载、系统不崩」。真实网卡的数据面（扫描 / 关联 / 加密 / 速率）尚未验证。
- CI 尚未自动执行该修正；当前包是本地用 run 27 产物改写后重打的。
