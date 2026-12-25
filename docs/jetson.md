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

On JetPack 7.2.1 (R39.2.1), [a reported cold-boot fault](https://forums.developer.nvidia.com/t/orin-nano-jetpack-7-2-1-l4t-r39-2-1-race-condition/388123) can leave the CPU limit at 1,728,000 kHz even when the query reports `25W`. This can happen if `nvidia-cdi-refresh.service` opens the GPU before `nvpmodel.service` applies the limits.

After a cold boot, check the deployment output. `deploy_jetson.sh` checks that `nvpmodel.service` is active and fails preflight if the CPU limit exceeds `1,350,000 kHz` (expected `1,344,000 kHz` on this board). If either check fails, stop. Give a lead the output of `journalctl -b -u nvpmodel.service -u nvidia-cdi-refresh.service`.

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
| Mission control laptop, Ethernet | 192.168.8.20 (reserve for the wired adaptor) |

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

In the GL-A1300 admin page, reserve `192.168.8.20` for the MAC address of the laptop's Ethernet adaptor. Renew the laptop's DHCP lease. Check the address with `ip -4 addr`. Use the same adaptor at inspection.

From USB SSH, run `nmcli connection show` on the Jetson. Replace `PROFILE` with the saved rover connection name. [NetworkManager's band setting](https://networkmanager.dev/docs/api/1.46.0/settings-802-11-wireless.html) pins the connection to 5 GHz if the driver supports it. Reconnecting interrupts Wi-Fi.

```bash
sudo nmcli connection modify "PROFILE" 802-11-wireless.band a
sudo nmcli connection up "PROFILE"
```

Rehearse the shut-off test. Check that the Jetson stays connected on 5 GHz when you switch off 2.4 GHz. If the network disappears from scans in a busy venue, run `sudo wpa_cli set bss_max_count 500` on the Jetson. This increases the scan buffer ([R39.2.1 release notes, issue 5426982](https://docs.nvidia.com/jetson/archives/r39.2.1/ReleaseNotes/Jetson_Linux_Release_Notes_r39.2.1.pdf)).

## Select the ROS 2 role

From the repository root, source `scripts/env.sh` in each Bash terminal before you start ROS 2. It loads the Jazzy and workspace setup files if present. Use one command per terminal.

| Command | Discovery peer |
|---|---|
| `source scripts/env.sh laptop` | Jetson Wi-Fi, `192.168.8.10` |
| `source scripts/env.sh jetson` | Laptop Ethernet, `192.168.8.20` |
| `source scripts/env.sh local` | None, for single-computer tests |

`config/network.env` holds the addresses, SSH aliases, Jetson user (`innex-1`), workspace (`~/innex-1`) and domain (`42`). Export overrides before you source the script. For example, set `INNEX_LAPTOP_IP` for a different bench address. `ROS_DOMAIN_ID` takes precedence over `INNEX_DOMAIN_ID`. Use the same domain on both computers.

The script clears old discovery settings. It also loads `config/fastdds_large_clouds.xml`, which gives each ROS 2 process 32 MB of shared memory. Without it, Fast DDS loses LiDAR clouds between processes without an error. The process that sends the clouds is the one that needs it, so start the Ouster driver, the simulator and `ros2 bag play` from a terminal that has sourced this script. Set `INNEX_FASTRTPS_PROFILE` only for a deliberate profile override. If you change roles or peers, run `ros2 daemon stop`. Restart the affected nodes. For one-command bringup, `./scripts/start_rover.sh` sources the `jetson` role and launches `rover_bringup.launch.xml`, while `./scripts/start_operator.sh` (or `./scripts/start_operator.sh local`) sources the `laptop` (or `local`) role and launches `operator.launch.xml`.

Except in `local` mode, both scripts wait until the computer has its address from `config/network.env`, because a ROS 2 program that starts before the network is ready never finds the other computer. If a script keeps printing `Waiting for address`, check the router and the reserved addresses. To use another address on the bench, set it on both computers. For example, over the USB-C cable run `INNEX_JETSON_IP=192.168.55.1 INNEX_LAPTOP_IP=192.168.55.100` in front of each command. See [Wireless discovery](system/comms.md#wireless-discovery).

Except in `local` mode, `start_operator.sh` also stops the laptop from going to sleep, even with the lid closed, until you press Ctrl-C. It holds a [systemd lock](https://www.freedesktop.org/software/systemd/man/255/systemd-inhibit.html), which Ubuntu gives only to a person logged in at the laptop. Over SSH, the script prints a warning and drives without the lock. The lock [does not stop the screen from turning off](https://systemd.io/INHIBITOR_LOCKS/). On the operator laptop, [set **Screen Blank** to **Never**](https://help.ubuntu.com/stable/ubuntu-help/display-blank.html) under **Settings** > **Power**.

## Keep the video live

Linux can hold up to 4 MB of unsent video for each viewer, which is many seconds of old pictures on a slow link. A lead sets a [64 KB limit](https://www.kernel.org/doc/html/latest/networking/ip-sysctl.html) once on the Jetson:

```bash
echo 'net.ipv4.tcp_wmem = 4096 16384 65536' | sudo tee /etc/sysctl.d/60-innex-video.conf
sudo sysctl --system
```

Check it with `sysctl net.ipv4.tcp_wmem`, then reconnect Foxglove. The setting survives a reboot. Set it again after you flash the Jetson.

## Synchronise the clocks offline

Check the laptop's UTC time before you leave the internet connection. The laptop supplies time to the Jetson on the isolated network. These [chrony configuration](https://manpages.ubuntu.com/manpages/noble/en/man5/chrony.conf.5.html) templates are for the lead preparing the Ubuntu images under INX-202. Use the reserved addresses from `config/network.env`.

On the laptop, allow the Jetson to request time even when the laptop loses its upstream source.

```text
local stratum 10
allow 192.168.8.10
```

On the Jetson, use the laptop as the offline time source.

```text
server 192.168.8.20 iburst
```

Check `chronyc sources -v` on the Jetson. Look for `^*` beside the laptop. An optional non-rechargeable backup cell on [J3](https://forums.developer.nvidia.com/t/how-to-add-rtc-battery-in-jetson-orin-nano/255792) keeps the real-time clock running without main power. Ask Electrical to check the connector and board revision first.

## Deploy a commit

Stop ROS 2 before deployment. Keep it stopped until the script finishes. From the laptop, give the script a local commit, tag or branch. For example, to deploy the last local commit over the rover router, run the following command.

```bash
./scripts/deploy_jetson.sh HEAD
```

The default SSH route is `innex-1-lan`. For USB, add `--host innex-1-usb`. Tailscale requires both `--host innex-1` and `--allow-tailscale`. Never rely on Tailscale at competition.

The script checks the checkout, power mode, Wi-Fi power saving, Bluetooth block and router addresses. If the clocks differ by more than 1 second, it checks for ROS processes before it attempts one correction. It uses [`chronyc makestep`](https://manpages.ubuntu.com/manpages/noble/en/man1/chronyc.1.html) or sets the Jetson clock from the laptop's UTC time. If the check fails, stop. Ask a lead to check the clocks and non-interactive `sudo` access.

If the commits differ, the script sends a [Git bundle](https://git-scm.com/docs/git-bundle) over SSH. It checks out the requested commit with a detached HEAD. It runs `colcon build --base-paths src` unless you pass `--no-build`. After a skipped build, the installed binaries can still belong to the previous commit. The Jetson records successful checks and deployments in `~/innex-deploy.log`.

### Install the LiDAR matcher

A deployment carries only our own code. LiDAR odometry also needs `small_gicp`, a Python package that neither `apt` nor `rosdep` has. The deployment script warns you if it is missing. A lead installs it once, and again if the version in `src/innex_localisation/requirements.txt` changes. The Jetson does not need the internet.

1. On a laptop with internet, [download the Jetson's version](https://pip.pypa.io/en/stable/cli/pip_download/) from the repository root:
   ```bash
   python3 -m pip download --only-binary=:all: --platform manylinux_2_28_aarch64 --python-version 3.12 -d /tmp/wheels -r src/innex_localisation/requirements.txt
   ```
2. Copy it to the Jetson and install it there:
   ```bash
   scp /tmp/wheels/small_gicp-*.whl innex-1-usb:
   ssh innex-1-usb 'python3 -m pip install --user --break-system-packages --no-index small_gicp-*.whl'
   ```

### Comm check

For the [15-minute comm check](rules.md#comm-check), replace `ASSIGNED_NAME` with the visible SSID that the organisers give you.

```bash
INNEX_SSID="ASSIGNED_NAME" ./scripts/deploy_jetson.sh --comm-check
```

This compares the deployed commit with local `HEAD` unless you give a reference. It is strictly read-only: it skips transfer and build, fails if clock drift is outside `[-1, 1] s` without stepping the clock, and does not write to `~/innex-deploy.log`. It checks the 5 GHz link and reports the SSID. Without `INNEX_SSID`, compare the name yourself. If Foxglove Bridge runs, check that port `8765` is listening. Open the video feed and complete the three inspection steps.

## Shut down

1. Run `ssh innex-1 sudo poweroff` (use `innex-1-lan` on the competition router or `innex-1-usb` over USB-C when Tailscale is offline).
2. Wait 20 seconds.
3. Unplug the power.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ssh innex-1-usb` times out while a UTM VM runs | UTM has taken the USB device. In the VM's USB menu, clear **Linux for Tegra**. Or run `utmctl usb disconnect 0955:7020`. |
| `/link/kbps` shows nothing in Foxglove | Run `iw dev` on the Jetson. If the interface is not `wlP1p1s0`, change `DEFAULT_INTERFACE` in `src/innex_linkmeter/innex_linkmeter/meter.py` and deploy again. |
| SSH warns that the host key changed | Check the new key with a lead. Then run `ssh-keygen -R innex-1`. |
| Tailscale shows the Jetson as offline | If the Jetson is on the rover router, this is normal. Connect with `innex-1-lan` or `innex-1-usb`. Otherwise, connect over USB-C and check the Wi-Fi with `nmcli device status`. |
