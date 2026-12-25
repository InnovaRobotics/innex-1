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
- The Jetson connects to the saved Wi-Fi network with the highest priority that is in range. `rover-24`, the rover router's 2.4 GHz profile, has priority 20. `rover-5`, for 5 GHz, has priority 10. Other saved networks have priority 0, as fallbacks. A Jetson that is already connected stays where it is.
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

To open the admin page, go to `http://192.168.8.1` on a laptop wired to the router. Without a cable, make an SSH tunnel through the Jetson:

```bash
ssh -N -L 8088:192.168.8.1:80 innex-1-usb
```

Then open `http://localhost:8088`. The tunnel stops when the Jetson's Wi-Fi changes band or switches off, so use the cable at the comm check. Ask a lead for the admin password. Do not write it in this repository, in Discord or in prompts.

Before the competition:

1. At check-in, set the SSID that the organisers assign ([Comm check](#comm-check)). The rules require that SSID, and it must be visible.
2. Keep the 2.4 GHz width at 20 MHz.
3. Change the Wi-Fi password and the admin password. Use one Wi-Fi password for both bands, and set it in both Jetson profiles with `sudo nmtui`.
4. Check that you can turn off the 2.4 GHz band. The comm check tests this. See [Rules](rules.md).

If the Jetson is on the router's Ethernet port and on its Wi-Fi at the same time, pings and routing can fail. Use one link at a time.

In the GL-A1300 admin page, reserve `192.168.8.20` for the MAC address of the laptop's Ethernet adaptor. Renew the laptop's DHCP lease. Check the address with `ip -4 addr`. Use the same adaptor at inspection.

The Jetson has one profile for each band of the rover router, both with the address `192.168.8.10`. `rover-24` is for runs, and uses channel 1 only. `rover-5` is for the pits, and is the backup during a run. See [Which band we use](system/comms.md#which-band-we-use).

Set up the profiles once, over USB SSH. Run `nmcli connection show`, and replace `PROFILE` with the saved rover connection name. [NetworkManager's band setting](https://networkmanager.dev/docs/api/1.46.0/settings-802-11-wireless.html) locks each profile to one band if the driver supports it. The [clone](https://networkmanager.dev/docs/api/1.46.0/nmcli.html) keeps the saved Wi-Fi password. Reconnecting interrupts Wi-Fi.

```bash
sudo nmcli connection modify "PROFILE" connection.id rover-5 802-11-wireless.band a \
  connection.autoconnect-priority 10 ipv4.method manual ipv4.addresses 192.168.8.10/24
sudo nmcli connection clone rover-5 rover-24
sudo nmcli connection modify rover-24 802-11-wireless.band bg 802-11-wireless.channel 1 \
  connection.autoconnect-priority 20
sudo nmcli connection up rover-5
```

Rehearse the [comm check](#comm-check) on channel 1 before you travel. In the RoboPits, 2.4 GHz needs permission and [only channel 11 is allowed](rules.md#robopits-comms). If the network disappears from scans in a busy venue, run `sudo wpa_cli set bss_max_count 500` on the Jetson. This increases the scan buffer ([R39.2.1 release notes, issue 5426982](https://docs.nvidia.com/jetson/archives/r39.2.1/ReleaseNotes/Jetson_Linux_Release_Notes_r39.2.1.pdf)).

## Select the ROS 2 role

From the repository root, source `scripts/env.sh` in each Bash terminal before you start ROS 2. It loads the Jazzy and workspace setup files if present. Use one command per terminal.

| Command | Discovery peer |
|---|---|
| `source scripts/env.sh laptop` | Jetson Wi-Fi, `192.168.8.10` |
| `source scripts/env.sh jetson` | Laptop Ethernet, `192.168.8.20` |
| `source scripts/env.sh local` | None, for single-computer tests |

`config/network.env` holds the addresses, SSH aliases, Jetson user (`innex-1`), workspace (`~/innex-1`) and domain (`42`). Export overrides before you source the script. For example, set `INNEX_LAPTOP_IP` for a different bench address. `ROS_DOMAIN_ID` takes precedence over `INNEX_DOMAIN_ID`. Use the same domain on both computers.

The script clears old discovery settings. It also loads `config/fastdds_large_clouds.xml`, which gives each ROS 2 process 32 MB of shared memory. Without it, Fast DDS loses LiDAR clouds between processes without an error. The process that sends the clouds is the one that needs it, so start the Ouster driver, the simulator and `ros2 bag play` from a terminal that has sourced this script. Set `INNEX_FASTRTPS_PROFILE` only for a deliberate profile override. If you change roles or peers, run `ros2 daemon stop`. Restart the affected nodes. For one-command bringup, `./scripts/start_rover.sh` sources the `jetson` role and launches `rover_bringup.launch.xml`, while `./scripts/start_operator.sh` (or `./scripts/start_operator.sh local`) sources the `laptop` (or `local`) role and launches `operator.launch.xml`. On the Jetson, the [rover service](#start-the-rover-at-boot) already runs `start_rover.sh`, so stop the service before you run it by hand.

Except in `local` mode, both scripts wait until the computer has its address from `config/network.env`, because a ROS 2 program that starts before the network is ready never finds the other computer. If a script keeps printing `Waiting for address`, check the router and the reserved addresses. To use another address on the bench, set it on both computers. For example, over the USB-C cable run `INNEX_JETSON_IP=192.168.55.1 INNEX_LAPTOP_IP=192.168.55.100` in front of each command. See [Wireless discovery](system/comms.md#wireless-discovery).

Except in `local` mode, `start_operator.sh` also stops the laptop from going to sleep, even with the lid closed, until you press Ctrl-C. It holds a [systemd lock](https://www.freedesktop.org/software/systemd/man/255/systemd-inhibit.html), which Ubuntu gives only to a person logged in at the laptop. Over SSH, the script prints a warning and drives without the lock. The lock [does not stop the screen from turning off](https://systemd.io/INHIBITOR_LOCKS/). On the operator laptop, [set **Screen Blank** to **Never**](https://help.ubuntu.com/stable/ubuntu-help/display-blank.html) under **Settings** > **Power**.

## Start the rover at boot

The `innex-rover` service runs `./scripts/start_rover.sh` when the Jetson boots, and runs it again whenever it stops. If the Jetson reboots during a run, the programs come back without an SSH session.

Nothing moves by itself. After the programs start, nothing moves until the operator lets go of every stick, trigger and button. After a power cut or an E-stop, the operator must also press Start.

Two files set this up:

- [`config/innex-rover.service`](../config/innex-rover.service) is the [systemd service](https://www.freedesktop.org/software/systemd/man/255/systemd.service.html).
- [`config/60-innex-teensy.rules`](../config/60-innex-teensy.rules) is the [udev rule](https://www.freedesktop.org/software/systemd/man/255/udev.html). It names the Teensy's port `/dev/innex_teensy` and stops ModemManager from probing it.

A person installs them once, on the Jetson, after a deployment:

1. Run `id innex-1`. If the list does not show `dialout`, run `sudo usermod -aG dialout innex-1`.
2. Install the udev rule:
   ```bash
   cd ~/innex-1
   sudo cp config/60-innex-teensy.rules /etc/udev/rules.d/
   sudo udevadm control --reload
   sudo udevadm trigger --subsystem-match=tty
   ```
3. Run `sudo loginctl enable-linger innex-1`. Without it, Ubuntu can delete the shared memory that the rover's programs use when the last SSH session of `innex-1` ends, although the programs still run ([`RemoveIPC`](https://www.freedesktop.org/software/systemd/man/255/logind.conf.html#RemoveIPC=)).
4. Install and start the service:
   ```bash
   sudo cp config/innex-rover.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now innex-rover
   ```

The installed files are copies. If a deployment changes either file, repeat its step, then run `sudo systemctl restart innex-rover`.

Use these commands on the Jetson:

| To | Run |
|---|---|
| Check that the service runs | `systemctl status innex-rover` |
| Read the log since boot | `sudo journalctl -u innex-rover -b` (add `-f` to follow it) |
| Restart the programs | `sudo systemctl restart innex-rover` |
| Stop the programs until the next boot | `sudo systemctl stop innex-rover` |
| Start them again | `sudo systemctl start innex-rover` |
| Switch the service off, across reboots too | `sudo systemctl disable --now innex-rover` |
| Switch it on again | `sudo systemctl enable --now innex-rover` |

Stop the service before you start the drive bridge, the cameras or `start_rover.sh` by hand. Two drive bridges would share the Teensy's port and spoil each other's messages.

When the service stops, the log can show `exit code -2` for `link_meter` and `foxglove_bridge`. The stop signal causes this, and nothing is wrong.

Never open `/dev/innex_teensy` at 134 baud. The Teensy takes that as the [request to start its bootloader](https://github.com/PaulStoffregen/cores/blob/1.59/teensy4/usb.c#L811) and stops running the firmware.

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

Stop the rover's programs before deployment, and keep them stopped until the script finishes. Stop also any ROS 2 program that you started by hand. From the laptop, give the script a local commit, tag or branch. For example, to deploy the last local commit over the rover router, run the following commands.

```bash
ssh -t innex-1-lan 'sudo systemctl stop innex-rover'
./scripts/deploy_jetson.sh HEAD
ssh -t innex-1-lan 'sudo systemctl start innex-rover'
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

The judges run the [15-minute comm check](rules.md#comm-check) on 2.4 GHz channel 1. You drive on 2.4 GHz, move the Jetson to 5 GHz, turn 2.4 GHz off and drive again. You need a laptop wired to the router, a USB-C cable to the Jetson and a person for the E-stop.

Run `nmcli` and `systemctl` commands on the Jetson. "Over USB" means in an `ssh innex-1-usb` terminal. Run the other commands on the laptop, from the repository root. Replace `ASSIGNED_NAME` with the SSID that the organisers give you.

The wheels turn only if the deployed drive bridge has `dry_run: false` ([Drive bridge launch](../src/innex_drive_bridge/README.md#launch)). The default is a dry run. Deploy that setting before you travel.

At check-in, when the team gets the network name:

1. On the router page `http://192.168.8.1`, give both bands the assigned name and WPA2, with the name shown. Set 2.4 GHz to channel 1 and 20 MHz, but leave it off. If the page will not edit 2.4 GHz while it is off, leave it off and set it in step 7.
2. On the Jetson over USB, set the name in both profiles:
   ```bash
   for p in rover-5 rover-24; do sudo nmcli connection modify $p 802-11-wireless.ssid "ASSIGNED_NAME"; done
   ```
3. On the Jetson over USB, run `sudo nmcli connection up rover-5`. On the laptop, run the check, and fix any failure:
   ```bash
   INNEX_SSID="ASSIGNED_NAME" ./scripts/deploy_jetson.sh --comm-check --band 5
   ```

Before you join the queue, switch off every radio. The rules keep them off [until your slot starts](rules.md#comm-check):

4. On the Jetson over USB, stop the reconnect timer. Then turn Wi-Fi off:
   ```bash
   sudo systemctl stop wifi-reconnect.timer
   sudo nmcli radio wifi off
   ```
5. Turn off Wi-Fi and Bluetooth on the laptop. Unplug the router's power.

When the slot starts:

6. Plug in the router. Wait until its page opens on the wired laptop.
7. On the router page, turn on 2.4 GHz. Check that it uses the assigned name, WPA2, channel 1 and 20 MHz, then click **Apply**.
8. On the Jetson over USB, run `sudo nmcli radio wifi on`. Then run `sudo nmcli connection up rover-24`. If the second command fails, wait a few seconds and run it again.
9. Run the check. It must pass, and show `freq: 2412.0` and the assigned name.
   ```bash
   INNEX_SSID="ASSIGNED_NAME" ./scripts/deploy_jetson.sh --comm-check --band 2.4
   ```
10. Unplug the USB cable. Restart the rover's programs, then start the operator program:
    ```bash
    ssh -t innex-1-lan 'sudo systemctl restart innex-rover'
    ./scripts/start_operator.sh
    ```
    Open the video feed. Show the judges every wireless part on the rover.
11. [Make the rover safe to move](safety.md#before-you-command-a-motor). Put one person at the E-stop. Hold LB with both sticks centred. Move each stick briefly, then let go of LB.
12. When the judges ask you to turn off 2.4 GHz, centre the sticks and let go of LB. Move the Jetson to 5 GHz first:
    ```bash
    ssh -t innex-1-lan 'sudo systemd-run --on-active=2 --timer-property=AccuracySec=100ms nmcli connection up rover-5'
    ```
    The two-second delay lets SSH finish before the link drops. Without `AccuracySec`, systemd can [run the command up to a minute late](https://www.freedesktop.org/software/systemd/man/255/systemd.timer.html).
13. Wait ten seconds, then run the check:
    ```bash
    INNEX_SSID="ASSIGNED_NAME" ./scripts/deploy_jetson.sh --comm-check --band 5
    ```
    Only when it passes, turn off 2.4 GHz on the router page and click **Apply**. Show the page to the judges.
14. Hold LB with both sticks centred. Move each stick briefly, then let go of LB. If the rover does not respond, stop the operator program with Ctrl-C and do step 10 again.
15. Start the reconnect timer on the Jetson again. Leave 2.4 GHz off until your run.
    ```bash
    ssh -t innex-1-lan 'sudo systemctl start wifi-reconnect.timer'
    ```

If the Jetson does not reach 5 GHz, plug in USB and run `sudo nmcli connection up rover-5`.

The check compares the deployed commit with local `HEAD` unless you give a reference. It is read-only. It does not transfer or build, step the clock or write to `~/innex-deploy.log`, and it fails if the clocks differ by more than 1 second. `--band 5` is the default, and `--band 2.4` accepts only channel 1. If Foxglove Bridge runs, the check also confirms that port `8765` is listening.

### Set the band for a run

We run on 2.4 GHz channel 1. Do this at the arena, during set-up, then do the checks in [Before each run](#before-each-run). Keep 2.4 GHz off in the pits.

1. On the router page, turn on 2.4 GHz. Check that it uses channel 1 and 20 MHz, then click **Apply**. Leave 5 GHz on.
2. Move the Jetson to 2.4 GHz:
   ```bash
   ssh -t innex-1-lan 'sudo systemd-run --on-active=2 --timer-property=AccuracySec=100ms nmcli connection up rover-24'
   ```
3. Wait ten seconds, then run the check:
   ```bash
   INNEX_SSID="ASSIGNED_NAME" ./scripts/deploy_jetson.sh --comm-check --band 2.4
   ```

If 2.4 GHz fails during a run, turn it off on the router page. The rover stops, and the Jetson moves to 5 GHz by itself. This took about 20 seconds in a simulation of both bands on Ubuntu 24.04. When the video returns, centre the sticks and hold LB again. The Jetson then stays on 5 GHz.

After the run, turn 2.4 GHz off before you return to the pits.

### Before each run

Put one person at the E-stop and do the checks in [Before you command a motor](safety.md#before-you-command-a-motor). Then, from the laptop:

1. Check that the last [comm check command](#set-the-band-for-a-run) passed with the assigned network name.
2. Run `ping -c 20 192.168.8.10`. Every time must be under 5 ms. The drive bridge takes the quickest delay so far as normal, so on a link that is slow from the start it cannot tell that commands are late.
3. Run `./scripts/start_operator.sh`. In Foxglove, connect to `ws://192.168.8.10:8765`. The first time, and after the file changes, load `config/foxglove_operator.json` with **Import from file...** in the layout menu. Close the left sidebar to make the pictures larger.
4. Restart the rover's programs. The average data rate then starts from zero with the video already open:
   ```bash
   ssh -t innex-1-lan 'sudo systemctl restart innex-rover'
   ```
5. Wait for the pictures to return. The `drive_bridge` line, in the **Rover detail** panel under the cameras, says `Press Start with LB up and everything let go`, and nothing else. If it says `Ready`, the Teensy kept its power through the restart: press the E-stop and release it. If it starts with `Dry run, no Teensy:`, the deployed drive bridge still has `dry_run: true`.
6. While the rover waits for Start, a teammate waves a hand in front of each camera. Both pictures move, and both picture panels say `Picture live`. Then everyone leaves the test area.
7. After 30 seconds of video, the average in the data rate panel, at the bottom right, is under 3,000 kbps. The limit is 4,000.
8. Press Start with LB up and everything let go. The wide panel at the top turns green and says `Ready`.
9. Hold LB and give each [gamepad control](../src/innex_teleop/README.md) one short nudge.

### Warnings during a run

| Warning | What the driver does |
|---|---|
| The gamepad rumbles | Let go of LB. Nothing has arrived from the rover for 1 s, so do not trust any panel. Check the Wi-Fi. When both picture panels say `Picture live`, let go of everything and hold LB again. |
| `Picture late` | Drive in short nudges. The picture is between 0.4 s and 1 s old. |
| `Picture old: stop` | Let go of LB. The picture is over 1 s old, or none has arrived. If only one camera is old, see [Troubleshooting](#troubleshooting). |
| `Age wrong: check clocks` | Do not trust the age. The laptop's clock is behind the Jetson's. After the run, [check the clocks](#synchronise-the-clocks-offline). |
| `Read the line under the cameras` | Read the full sentence in the **Rover detail** panel. If it says `Commands arrive ... ms late`, let go of everything and check the Wi-Fi. |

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
| A camera picture is missing | The camera's program tries again every 5 seconds, and the log says why it stopped. Check the camera's USB cable, and its device ID in [`camera_ids.yaml`](../src/innex_video/config/camera_ids.yaml). The rear camera never starts without its ID. |
| The log says `Waiting for address` | The Jetson does not have `192.168.8.10`. Check the router and the Jetson's Wi-Fi. The programs start when the address appears. |
| `Picture old: stop` shows beside a moving picture | During a run, believe it: on a slow link, the picture moves but shows the past. Before a run, wave a hand in front of the camera. If the picture keeps up with the hand, the laptop's clock is ahead of the Jetson's. [Check the clocks](#synchronise-the-clocks-offline). |
| The pictures freeze and the other panels stop changing | The link is down. The panels keep their last message, so do not trust them. Check the Wi-Fi. |
| Tailscale shows the Jetson as offline | If the Jetson is on the rover router, this is normal. Connect with `innex-1-lan` or `innex-1-usb`. Otherwise, connect over USB-C and check the Wi-Fi with `nmcli device status`. |
