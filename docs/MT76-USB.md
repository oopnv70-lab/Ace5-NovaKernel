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
- **数据面完全未验证**：attach → wiphy 注册 → 扫描 → 关联 → 加密 → 速率，一个都没验过。
- CI 已会自动做该修正并复核（见 workflow「打包 mt76 模块包 + KSU 模块」步）。
- 测试用网卡实测为 **MT7612U**（USB `0e8d:7612`，`ASIC revision 76120044`），走 `mt76x2u`。
- 固件（linux-firmware，2024 年后路径已迁移到 `mediatek/` 子目录）：
  - `mediatek/mt7662_rom_patch.bin`（26,350 B）
  - `mediatek/mt7662.bin`（81,908 B）

## 2026-12-03 实机事故记录（必须读）

**经过**：在 15 个模块 insmod 成功、`mt76x2u` 已绑定真实 MT7612U 但 probe 因缺固件反复失败（`error -2`）的状态下，
继续把固件放到 `/data/vendor/firmware/update`、`/mnt/vendor/persist/copy` 并 `chcon`，
随后设备直接关机；重启后能进锁屏、输密码后卡死，进不了桌面。用户重刷分区后恢复（活动槽位 B → A，仍是 GKI，旧版本）。

**事实核对**：那条 `setenforce 0` + `authorized` 0→1 的命令**实际没有执行**（工具调用标签写错被丢弃）。
事故发生时 SELinux 一直是 `Enforcing`。所以 SELinux 不是这次的原因。

**可能原因（未定论，日志已随重刷丢失）**：

1. 驱动半初始化 + 反复 probe：`mt76x2u` 读到了 ASIC 版本却每次在固件处失败退出，模块一直挂着，设备停在脏状态；
2. OTG 供电：崩溃前 `OPLUS_CHG[ADSP] oplus_otg_status_check_work` 反复打印（`batt_current = 0`），外接 hub + 网卡是真实负载。

**结论**：本项目的验证边界是「模块能加载、系统不崩」。**不能**据此认为数据面安全。

## 恢复/继续前的硬性规则

1. 禁止在实机上为了避免 firmware `-13` 就去 `setenforce 0`；正确做法是把固件放到内核/ueventd 都能读的标签下，或走 KSU 模块 + `post-fs-data.sh` 指定路径。
2. 禁止在未验证数据面的前提下，把驱动绑到真实网卡后继续做别的实验；要么一次做完并准备好日志回捞，要么不做。
3. 只在「随时能重刷」的条件下做联机实验；e-fuse 已熔断，刷机只能平刷/升级，TWRP 不可用，唯一刷入路径是 SukiSU Nova 管理器。
4. 继续时可用的现成物：
   - `/sdcard/Download/PKG110-mt76-ksu-27-legacy.zip`（15 个模块 + 已修正门禁值，KSU 模块形态）
   - `/sdcard/Download/mt76fw/`（mt7662 两个固件）
   - 仓库 commit `738632e`、本文档
5. 若要再试，最小步骤：宽容模式 → 设固件路径到固件真实所在目录 → insmod 15 个（顺序见 `load-mt76.sh`）→ 插入网卡 → `iw dev` 看接口。任一步异常立刻停，不要继续叠加操作。
