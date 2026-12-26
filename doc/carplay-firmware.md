# CarPlay firmware

[简体中文](carplay-firmware.zh-CN.md)

[SDK integration and dependency audit](carplay-sdk-integration.md)

| Hardware target | Radio path | Firmware features |
| --- | --- | --- |
| `d213-demo128-nand-carplay-rtl8733bs` | Realtek SDIO, H:5 BR/EDR | Wired and wireless CarPlay, Ethernet sharing, A/B OTA |
| `d213-demo128-nand-carplay-aic8800d40` | AIC8800 D80-family SDIO firmware and H:4 BR/EDR | Wired and wireless CarPlay, Ethernet sharing, A/B OTA |

The operator confirmed wired and wireless CarPlay on D40 image SHA‑256 `098367850f4a45b821813bc9266b0f0b66b4b09fb65e76fe8342d411b0ee5dec` built from `c59d3cc3`. New images require separate board evidence. D40L has a separate WLAN selection and cannot select the D40 Classic host. D80 identifies the SDK's SDIO product and firmware family used by the board-tested D40 radio profile.

## Build and register hardware

Both D213 profiles also include the experimental Android Auto TCP video backend. Provision the client certificate, key and peer certificate digest as described in the [shared application guide](../application/rt-thread/rt-carplay-demo/README.md#rt-thread-android-auto-video-receiver). On an independently configured network, run `aa_video start IPV4 PORT` from MSH. Check for video on the panel, then run `aa_video stop`. Confirm the local UI returns, the next CarPlay connection works, and the receiver reports video bytes and ACKs. These are physical acceptance steps. CI checks the linked command, receiver, lwIP adapter and MPP queue entry in the target ELF. The manifest records `rt_androidauto_commit`.

Use Linux or WSL. Install the packages listed by the Firmware build workflow and the pinned Python requirements, then run `git lfs pull` and `git submodule update --init --recursive`.

```sh
python3 .ci/hardware_targets.py matrix
bash .ci/build-firmware.sh d213-demo128-nand-carplay-aic8800d40
```

The script accepts `build` and `verify` as separate phases. Results are in `output/ci/<target>/` and logs are in `output/ci-logs/<target>/`. A lock serializes builds sharing `.config` and the pack directory. Use separate checkouts for parallel local builds. GitHub Actions uses a fresh job per target and accepts an ID or `all`.

For a new target, add its BSP and boot/application defconfigs, then add an entry in `.ci/hardware-targets.json` with its platform, board, storage, radio, driver, capabilities, features, partition layout, toolchain prefix, and configuration checks. Use a distinct OTA compatibility ID and matching `RTCARPLAY_OTA_COMPAT` for each incompatible update domain. The existing CPIO writer covers the D213 OS/Rodata layout. A different layout or image format needs a corresponding implementation and verifier.

Both D213 profiles enable `RTCARPLAY_INTERNET_SHARE` with `RTCARPLAY_INTERNET_WAN="e0"` and the shared GMAC0/RTL8201F board settings. Their registry entries assert the GMAC0, PHY address/reset/RMII/clock and DHCP/DHCPD options as well as the per-radio `RT_WLAN_PROT_LWIP_PBUF_FORCE` setting (RTL8733BS on, AIC8800D40 off). Host regressions run with:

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

### Ethernet sharing and Siri board validation

On D213EC-DEMO V4.0, fit jumper J15 before powering up. It supplies the Ethernet PHY and the KEYADC pull-up (R157). The board owner confirmed that fitting J15 restored the board keys and enabled wireless CarPlay Internet sharing with AIC8800D40.

Flash the full AIC8800D40 IMG, connect Ethernet to a DHCP network with Internet access, and join the CarPlay AP from an iPhone. In MSH run:

```text
ifconfig
carplay_net status
internet_share
carplay_connection status
carplay_status
```

Expected sharing output after the probe completes (the address and counters vary):

```text
internet_share: WAN=e0 link=1 address=<wan-ip> probe=1 sharing=1
internet_share: NAT out=<n> in=<n> rejected=<n>; DNS via upstream; iPhone route NOT_VERIFIED
```

On the AP client, confirm the DHCP router and DNS options advertise the AP address and upstream resolver. With iPhone cellular data disabled, load an external HTTPS site, check `internet_share` inbound/outbound counters advance, and mirror/capture Ethernet to confirm translated traffic. Unplug and reconnect Ethernet, renew WAN DHCP, and confirm sharing closes and then reopens after a fresh probe. Check wired and wireless CarPlay/Android Auto projection, audio/video/touch and reconnect remain functional.

For the Siri/Opus and animation-stutter regression, enable `carplay_perf on`, start wireless CarPlay, play media, trigger Siri for at least 30 seconds while observing the animation, take `carplay_mic`, `carplay_audio_path` and `carplay_status` snapshots, then return to media. Expected serial output includes `[carplay-mic] started dmic0=48000/stereo target=48000 codec=2 packet=960`; `carplay_mic` reports `capture_prio=13 dsp_prio=16` with non-growing `ring_drops`, and no `[carplay-aud] gap lane=4` line with any positive delta must recur (not only `delta=480`). `overflow` and `queue_busy` must not grow and `[carplay-perf]`/`[screen-wait]` must not show sustained owner gaps of 100 ms or more or growing video queue pressure/defer drops. `[AIC_I]node is null` must not recur, `aicmac_rt_tx no enough desc for transmit` must not appear during the run, and `[AIC_I]Interrupt but no data` must not flood the console. The image keeps the vendor `CONFIG_RXTASK_INSDIO=1` SDIO IRQ-thread RX path (`sdio_rx_node_sema initial count:40`), prioritizes AIC8800 workers above audio/mic for the observed starvation, and splits the priority-13 microphone capture pump from its priority-16 DSP worker below video and receiver control. Host tests and CI verify software behavior only; record the exact image SHA-256, iPhone/iOS version and raw serial logs. If Ethernet is cabled, expect one `Port 0 link UP!` line that remains up; repeated `link DOWN!` without unplugging indicates a physical/PHY issue and should be captured together with `ifconfig` and `internet_share`. Siri/animation and performance acceptance for a new IMG remains `NOT_RUN` until that board run is recorded.

## Promote and validate

- **Development** retains verified build artifacts. `[ultra-dev]` builds never automatically publish.
- **Nightly** uses the rolling `nightly` release with both target ZIPs and target-named CPIOs. Existing RTL8733BS devices retain the `ota.cpio` URL.
- **Stable** uses a lightweight `firmware-v<version>` tag at the validated commit. Firmware version comes from the BSP image config. The manifest separately records the Luban-Lite, rt-carplay and Demo versions or identities.

Run **Promote verified firmware** with the successful all-target build run ID and evidence JSON keyed by target ID. Each entry supplies `status: PASS`, `img_sha256`, and an HTTPS `url` to the board report. An operator supplies evidence today. A future `artinchip-flash` HIL runner can use the same contract. Promotion checks hashes and target completeness and uses the original artifacts. Each target ZIP contains its IMG and matching `bootcfg.txt`.

The updater checks the CPIO compatibility ID before writing. RTL accepts the legacy `demo128-nand-carplay` ID; D40 accepts `d213-demo128-nand-carplay-aic8800d40`. The existing A/B updater rechecks the staged package, writes and reads back the inactive OS and Rodata, then requests the slot switch. Use the full IMG to install the first OTA-capable D40 build. Board acceptance covers first pairing, wired and wireless sessions, reconnect and AP restart, mutual OTA rejection, A→B and B→A updates, interrupted-write recovery, unconfirmed-boot rollback, and `/data` retention. CI records new images as `NOT_RUN` for hardware.
