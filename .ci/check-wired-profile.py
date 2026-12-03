#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reject a packaged GUI build with competing USB network implementations."""
from pathlib import Path
import subprocess
import sys


def check(config, elf, nm):
    values = set(Path(config).read_text().splitlines())
    required = {'CONFIG_RTCARPLAY_NATIVE_NCM=y', 'CONFIG_RTCARPLAY_WIRED_NETIF="n0"'}
    forbidden = {'CONFIG_' + name + '=y' for name in (
        'LPKG_USING_CHERRYUSB_IPHETH', 'LPKG_CHERRYUSB_HOST_NCM',
        'LPKG_CHERRYUSB_HOST_CONTROL_PROBE', 'RTCARPLAY_NCM_TRACE',
        'RTCARPLAY_WIRED_PROTOCOL_TRACE')}
    missing = required - values
    enabled = forbidden & values
    if missing or enabled:
        raise ValueError('Invalid wired configuration: missing={}, enabled={}'.format(
            sorted(missing), sorted(enabled)))
    output = subprocess.check_output([nm, '--defined-only', elf], text=True)
    symbols = {line.split()[-1] for line in output.splitlines() if line.split()}
    required = {'carplay_native_ncm_class_info', 'carplay_native_ncm_interface',
                'rtcp_lubanlite_wired_mac', 'usbh_ehci_rx_complete_probe'}
    forbidden = {'ipheth_class_info', 'usbh_ipheth_send', 'usbh_ipheth_host_ready',
                 'usbh_ipheth_session_link', 'cdc_ncm_class_info'}
    if required - symbols or forbidden & symbols:
        raise ValueError('Invalid wired ELF: missing={}, competing={}'.format(
            sorted(required - symbols), sorted(forbidden & symbols)))
    print('PASS: exclusive native NCM, n0 identity, short-IN fix; diagnostic tracing disabled')
    if 'CONFIG_PROJECTION_RTTHREAD_AA_USB=y' in values:
        required = {'androidauto_aoa_class', 'androidauto_usb_open', 'rtaa_aoa_begin', 'rtaa_aoa_bind'}
        if required - symbols:
            raise ValueError('Android Auto USB backend missing from ELF: {}'.format(sorted(required - symbols)))
        print('PASS: Android Auto CherryUSB class, route selection and AOA transport linked')
    if 'CONFIG_PROJECTION_RTTHREAD_AA_TCP=y' in values:
        required = {'__fsym_aa_video', 'rtaa_lwip_socket_adopt', 'rtaa_receiver_poll',
                    'androidauto_h264_submit', 'carplay_video_sink_frame_at'}
        if 'CONFIG_RTCARPLAY_AUDIO=y' in values:
            required.add('carplay_audio_sink_queue_pcm')
        if 'CONFIG_RTCARPLAY_MICROPHONE=y' in values:
            required.update(('carplay_pcm_mic_open', 'carplay_pcm_mic_next', 'carplay_pcm_mic_close',
                             'rtaa_receiver_microphone', 'rtcp_audio_capture_read'))
        if 'CONFIG_RTCARPLAY_DEMO_LAUNCHER=y' in values:
            required.update(('androidauto_phone_update', 'androidauto_phone_battery', 'androidauto_phone_reset'))
        if {'CONFIG_RTCARPLAY_DEMO_LAUNCHER=y', 'CONFIG_RTCARPLAY_SINGLE_SCREEN_FUSION=y',
                'CONFIG_RTCARPLAY_TOUCH_PANEL=y'} <= values:
            required.update(('androidauto_tcp_touch', 'rtaa_receiver_touch', 'rtaa_receiver_touch_cancel'))
        if required - symbols:
            raise ValueError('Android Auto TCP video backend missing from ELF: {}'.format(sorted(required - symbols)))
        print('PASS: Android Auto MSH entry, lwIP transport, receiver and shared video sink linked')
    if 'CONFIG_PROJECTION_RTTHREAD_AA_WIRELESS=y' in values:
        required = {'androidauto_wireless_open', 'rtcp_wifi_lubanlite_aa_start',
                    'rtcp_bt_lubanlite_aa_listen', 'rtaa_wireless_begin',
                    'rtaa_wireless_begin_versioned'}
        if 'CONFIG_RTCARPLAY_DEMO_LAUNCHER=y' in values:
            required.add('androidauto_projection_select')
        if required - symbols:
            raise ValueError('Android Auto wireless backend missing from ELF: {}'.format(sorted(required - symbols)))
        print('PASS: Android Auto Bluetooth, WPP and Wi-Fi backends linked')
    demo_enabled = 'CONFIG_RTCARPLAY_VEHICLE_PROTOCOL_DEMO=y' in values
    demo_symbol = 'carplay_vehicle_protocol_demo_create'
    if demo_enabled:
        required = {demo_symbol, 'carplay_vehicle_protocol_demo_tick',
                    'rtcp_vehicle_handle', 'rtcp_vehicle_notification'}
        if required - symbols:
            raise ValueError('Vehicle State bench missing from ELF: {}'.format(sorted(required - symbols)))
        print('PASS: SIMULATED engine Vehicle State bench compiled and linked')
    elif demo_symbol in symbols:
        raise ValueError('Classic artifact unexpectedly contains the Vehicle State bench')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit('Usage: check-wired-profile.py CONFIG ELF NM')
    check(*sys.argv[1:])
