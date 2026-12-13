# Jetson

The Jetson is the rover's computer. It is a Jetson Orin Nano Super Developer Kit running JetPack 7.2.1, which includes Jetson Linux (L4T) R39.2.1 and Ubuntu 24.04. You must use it over SSH.

## Before you touch the Jetson

- Deploy a known commit to the Jetson; never edit code or install packages directly on it.
- Keep the Jetson in 25 W mode (`sudo nvpmodel -q`); never select MAXN SUPER (`nvpmodel -m 2`).
- Never upgrade or unhold `nvidia-l4t-*` packages or install firmware capsules.

## Get access

You need an SSH key on GitHub (see [Onboarding](../ONBOARDING.md#build-the-workspace-and-run-the-simulation)) and a Tailscale account.

1. Send your GitHub username and Tailscale email address to a lead so they can add your key and share the Jetson.
2. Add all three routes to `~/.ssh/config`:
   ```
   Host innex-1
     HostName innex-1
     User innex-1

   Host innex-1-usb
     HostName 192.168.55.1
     User innex-1

   Host innex-1-lan
     HostName 192.168.8.10
     User innex-1
   ```
3. Connect:
   ```bash
   ssh innex-1
   ```

The Jetson accepts SSH keys only. It does not accept passwords.

## Check the power mode

Run `sudo nvpmodel -q` on the Jetson. The default mode is 25 W, per [NVIDIA's BSP setup guide](https://docs.nvidia.com/jetson/orin-nano-devkit/user-guide/setup_bsp.html). If the output does not show 25 W, or shows MAXN SUPER, tell a lead.

## Add or remove a key

A lead adds a GitHub key with this command:

```bash
curl -fsSL https://github.com/USERNAME.keys | ssh innex-1 'cat >> ~/.ssh/authorized_keys'
```

To remove a key, delete its line from `~/.ssh/authorized_keys` on the Jetson.

## Networking

Use the first route that works. The first two routes need no internet and no account.

| Host | Route | Use it |
|---|---|---|
| `innex-1-usb` | USB-C cable to the Jetson (192.168.55.1) | At the bench, or when the Jetson has no network |
| `innex-1-lan` | The rover router's network (192.168.8.10) | At the competition, and when your laptop is on the rover router |
| `innex-1` | Tailscale | From anywhere, when the Jetson has internet |

- Do not make scripts or launch files depend on Tailscale. The competition has no internet, so Tailscale is offline there.
- The rover router has no internet. When the Jetson is on the router's Wi-Fi, Tailscale shows it as offline. This is normal. Use `innex-1-usb` or `innex-1-lan`.
- The Jetson connects to the saved Wi-Fi network with the highest priority that is in range. The rover router has priority 10. Other saved networks have priority 0, as fallbacks.
- To add a network, run `sudo nmtui` on the Jetson.
- Wi-Fi power saving is off.
- The `wifi-reconnect.timer` service checks the Wi-Fi every minute. If the Wi-Fi has disconnected, the service connects to a saved network.
- To turn off Wi-Fi, stop the timer first: `sudo systemctl stop wifi-reconnect.timer`.
- On eduroam, Tailscale sends traffic through a relay. The relay is fast enough for SSH, but too slow for video.

## Bluetooth

Bluetooth is off. The `bluetooth` service is disabled, and `rfkill` blocks the radio. The rules allow only Class 2 and Class 3 Bluetooth, so ask a lead before you use it.

To turn Bluetooth on:

```bash
sudo rfkill unblock bluetooth
sudo systemctl enable --now bluetooth
```

## Rover router

The competition router is a GL.iNet GL-A1300 at `192.168.8.1`. At competition it sits in the arena corner wired to mission control while the Jetson connects over Wi-Fi; the reserved Ethernet IP (`192.168.8.11`) is for lab bench work only.

| Setting | Value |
|---|---|
| 5 GHz | Channel 36, 40 MHz, WPA2-PSK |
| 2.4 GHz | Channel 1, 20 MHz, WPA2-PSK |
| Guest networks | Off |
| LAN | 192.168.8.1/24. DHCP from 192.168.8.100 to 192.168.8.249. |
| Jetson, Wi-Fi | 192.168.8.10 (reserved) |
| Jetson, Ethernet | 192.168.8.11 (reserved) |

The router has no internet connection.

To open the admin page from your laptop, make an SSH tunnel through the Jetson:

```bash
ssh -N -L 8088:192.168.8.1:80 innex-1-usb
```

Then open `http://localhost:8088`. Ask a lead for the admin password. Do not write it in this repository, in Discord or in prompts.

Before the competition:

1. Change the SSID to the one the organisers assign. The rules require that SSID, and it must be visible.
2. Keep the 2.4 GHz width at 20 MHz.
3. Change the Wi-Fi password and the admin password.
4. Check that you can turn off the 2.4 GHz band. The comm check tests this. See [Rules](rules.md).

If the Jetson is on the router's Ethernet port and on its Wi-Fi at the same time, pings and routing can fail. Use one link at a time.

## Shut down

1. Run `ssh innex-1 sudo poweroff` (use `innex-1-lan` on the competition router or `innex-1-usb` over USB-C when Tailscale is offline).
2. Wait 20 seconds.
3. Unplug the power.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ssh innex-1-usb` times out while a UTM VM runs | UTM has taken the USB device. In the VM's USB menu, clear **Linux for Tegra**. Or run `utmctl usb disconnect 0955:7020`. |
| SSH warns that the host key changed | Check the new key with a lead. Then run `ssh-keygen -R innex-1`. |
| Tailscale shows the Jetson as offline | If the Jetson is on the rover router, this is normal. Connect with `innex-1-lan` or `innex-1-usb`. Otherwise, connect over USB-C and check the Wi-Fi with `nmcli device status`. |
