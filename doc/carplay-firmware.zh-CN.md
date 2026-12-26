# CarPlay 固件

[English](carplay-firmware.md)

[SDK 集成与依赖审计](carplay-sdk-integration.zh-CN.md)

| 硬件目标 | 无线路径 | 固件功能 |
| --- | --- | --- |
| `d213-demo128-nand-carplay-rtl8733bs` | Realtek SDIO，H:5 BR/EDR | 有线和无线 CarPlay、以太网共享、A/B OTA |
| `d213-demo128-nand-carplay-aic8800d40` | AIC8800 D80 系列 SDIO 固件，H:4 BR/EDR | 有线和无线 CarPlay、以太网共享、A/B OTA |

用户确认 `c59d3cc3` 生成的 D40 镜像通过有线和无线 CarPlay，IMG SHA‑256 为 `098367850f4a45b821813bc9266b0f0b66b4b09fb65e76fe8342d411b0ee5dec`。后续镜像需要各自的上板记录。D40L 保留独立 WLAN 选项，无法选择 D40 的 Classic 主机。D80 是已上板 D40 配置使用的 SDK SDIO 产品和固件系列标识。

## 构建与新增目标

两种 D213 产品配置均包含实验性 Android Auto TCP 视频后端。按[共享应用说明](../application/rt-thread/rt-carplay-demo/README.zh-CN.md#rt-thread-android-auto-视频接收器)配置客户端证书、密钥及对端证书摘要。使用独立配置的网络，在 MSH 执行 `aa_video start IPV4 PORT`。上板检查视频画面后执行 `aa_video stop`，确认本地界面恢复、CarPlay 可重新连接，并记录视频字节数和 ACK。CI 检查目标 ELF 中的命令、接收器、lwIP 适配器和 MPP 队列入口，构建清单记录 `rt_androidauto_commit`。

在 Linux 或 WSL 安装 Firmware build 工作流列出的工具和固定 Python 依赖，运行 `git lfs pull` 和 `git submodule update --init --recursive`。

```sh
python3 .ci/hardware_targets.py matrix
bash .ci/build-firmware.sh d213-demo128-nand-carplay-aic8800d40
```

脚本支持单独运行 `build` 和 `verify`。产物在 `output/ci/<target>/`，日志在 `output/ci-logs/<target>/`。本地锁串行化共享 `.config` 和打包目录的构建。需要并行时使用不同检出目录。GitHub Actions 每个目标使用独立任务，输入可选目标 ID 或 `all`。

新增目标时提供 BSP 和 Bootloader、应用 defconfig，再向 `.ci/hardware-targets.json` 增加目标描述、无线驱动和能力、固件功能、分区布局、工具链前缀与配置断言。互不兼容的升级域使用不同的 OTA 兼容 ID，并与 `RTCARPLAY_OTA_COMPAT` 一致。现有 CPIO 实现覆盖 D213 的 OS/Rodata 布局。新布局或镜像格式需要对应实现和验证器。

两种 D213 配置均启用 `RTCARPLAY_INTERNET_SHARE`、`RTCARPLAY_INTERNET_WAN="e0"` 以及共同的 GMAC0/RTL8201F 板级设置。目标注册表同时校验 GMAC0、PHY 地址/复位/RMII/时钟、DHCP/DHCPD 选项和各无线模组的 `RT_WLAN_PROT_LWIP_PBUF_FORCE`（RTL8733BS 开启，AIC8800D40 关闭）。Host 回归命令：

```sh
cmake -S .ci/internet-share -B build/internet-share -DCMAKE_BUILD_TYPE=Debug
cmake --build build/internet-share --parallel
ctest --test-dir build/internet-share --output-on-failure
cmake -S packages/third-party/lwip-napt -B build/lwip-napt \
    -DCMAKE_BUILD_TYPE=Debug \
    -DLWIP_DIR="$PWD/kernel/rt-thread/components/net/lwip/lwip-2.1.2" \
    -DLWIP_NAPT_HOST_TESTS=ON
cmake --build build/lwip-napt --parallel
ctest --test-dir build/lwip-napt --output-on-failure
```

### 以太网共享与 Siri 上板验证

D213EC-DEMO V4.0 上电前请短接 J15。它为以太网 PHY 和 KEYADC 上拉电阻 R157 供电。此次网卡未供电的原因是 J15 未短接；短接后，用户实机确认 AIC8800D40 无线 CarPlay 网络共享可用。

烧录完整 AIC8800D40 IMG，将以太网接入可访问互联网的 DHCP 网络，并让 iPhone 连接 CarPlay AP。在 MSH 执行：

```text
ifconfig
carplay_net status
internet_share
carplay_connection status
carplay_status
```

检测完成后预期共享日志（地址和计数随实际网络变化）：

```text
internet_share: WAN=e0 link=1 address=<wan-ip> probe=1 sharing=1
internet_share: NAT out=<n> in=<n> rejected=<n>; DNS via upstream; iPhone route NOT_VERIFIED
```

在 AP 客户端确认 DHCP 路由器和 DNS 选项通告 AP 地址及上游解析器。关闭 iPhone 蜂窝后访问外部 HTTPS 站点，检查 `internet_share` 出向/入向计数增长，并通过镜像端口或抓包确认转换后的流量。拔插以太网、重新获取 WAN 地址，确认共享关闭并在新探测成功后恢复。同时确认有线和无线 CarPlay/Android Auto 投屏、音视频、触摸和重连正常。

Siri/Opus 与动画卡顿回归：先执行 `carplay_perf on`，启动无线 CarPlay 并播放媒体，触发至少 30 秒 Siri 同时观察动画，采集 `carplay_mic`、`carplay_audio_path` 和 `carplay_status` 快照后返回媒体。预期串口包含 `[carplay-mic] started dmic0=48000/stereo target=48000 codec=2 packet=960`；`carplay_mic` 显示 `capture_prio=13 dsp_prio=16` 且 `ring_drops` 不增长；不得再出现任何正向 `[carplay-aud] gap lane=4`（不仅是 `delta=480`）。`overflow` 与 `queue_busy` 不得增长，`[carplay-perf]`/`[screen-wait]` 不得出现持续 100 ms 及以上的 owner 间隔或不断增长视频队列压力/丢帧。不得再出现 `[AIC_I]node is null`，也不应出现 `aicmac_rt_tx no enough desc for transmit` 或大量 `[AIC_I]Interrupt but no data`。镜像保留厂商 `CONFIG_RXTASK_INSDIO=1` 的 SDIO IRQ 线程 RX 路径（`sdio_rx_node_sema initial count:40`），将 AIC8800 worker 优先级提高到音频/麦克风之上以消除此前日志显示的饥饿，并把优先级 13 的麦克风采集泵与位于视频/接收控制之下的优先级 16 DSP worker 拆分。Host 测试和 CI 仅验证软件行为；请记录准确镜像 SHA-256、iPhone/iOS 版本和原始串口日志。接入网线后预期出现一次 `Port 0 link UP!` 并保持；未拔线却反复 `link DOWN!` 表明物理/PHY 问题，需同时采集 `ifconfig` 和 `internet_share`。新镜像的 Siri/动画和性能验收在完成该上板记录前仍为 `NOT_RUN`。

## 发布与验收

- **Development** 保留已校验 Artifact。`[ultra-dev]` 不会自动发布。
- **Nightly** 使用滚动 `nightly` Release，提供两种目标的 ZIP 和带目标 ID 的 CPIO，保留 RTL8733BS 的 `ota.cpio` 下载入口。
- **Stable** 使用指向已验证提交的轻量标签 `firmware-v<version>`。固件版本取自 BSP 镜像配置，Manifest 单独记录 Luban-Lite、rt-carplay 和 Demo 的版本或提交。

运行 **Promote verified firmware** 时提供全目标构建的运行 ID，以及按目标 ID 索引的实机证据 JSON。每项含 `status: PASS`、`img_sha256` 和指向报告的 HTTPS `url`。现阶段由测试人员提交，后续 `artinchip-flash` HIL 可采用同一格式。发布校验哈希和目标完整性，直接使用原 Artifact。每种 ZIP 包含对应 IMG 和 `bootcfg.txt`。

升级器在写入前检查 CPIO 兼容 ID。RTL 保持旧包标识 `demo128-nand-carplay`，D40 使用 `d213-demo128-nand-carplay-aic8800d40`。现有 A/B 升级器复验暂存包，写入并回读非活动 OS、Rodata 槽位后才请求切换。首个支持 OTA 的 D40 镜像需用完整 IMG 安装。实机验收包括首次配对、有线和无线会话、重连、AP 重启、双向拒绝跨型号 OTA、A→B 与 B→A 更新、写入中断恢复、启动未确认回滚和 `/data` 保留。CI 对新镜像的硬件状态标记为 `NOT_RUN`。
