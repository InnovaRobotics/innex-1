# Rover router

The competition router is a GL.iNet GL-A1300 at `192.168.8.1`. It has no internet connection. During competition it sits in the arena corner wired to mission control while the Jetson connects over Wi-Fi; the reserved Ethernet IP (`192.168.8.11`) is for lab bench work only. For SSH access, power mode, deployment and the boot service, see [Jetson](jetson.md). For why we choose each band and how we share the 4,000 kbps budget, see [Comms and mission control](system/comms.md).

## Settings

| Setting | Value |
|---|---|
| 5 GHz | Channel 36, 40 MHz, WPA2-PSK |
| 2.4 GHz | Channel 1, 20 MHz, WPA2-PSK |
| Guest networks | Off |
| LAN | 192.168.8.1/24. DHCP from 192.168.8.100 to 192.168.8.249. |
| Jetson, Wi-Fi | 192.168.8.10 (reserved) |
| Jetson, Ethernet | 192.168.8.11 (reserved) |
| Mission control laptop, Ethernet | 192.168.8.20 (reserve for the wired adaptor) |

To open the admin page, go to `http://192.168.8.1` on a laptop wired to the router. Without a cable, make an SSH tunnel through the Jetson:

```bash
ssh -N -L 8088:192.168.8.1:80 innex-1-usb
```

Then open `http://localhost:8088`. The tunnel stops when the Jetson's Wi-Fi changes band or switches off, so use the cable at the comm check. Ask a lead for the admin password. Do not write it in this repository, in Discord or in prompts.

## Prepare for competition

1. At check-in, set the SSID that the organisers assign ([Comm check](#comm-check)). The rules require that SSID, and it must be visible.
2. Keep the 2.4 GHz width at 20 MHz.
3. Change the Wi-Fi password and the admin password. Use one Wi-Fi password for both bands, and set it in both Jetson profiles with `sudo nmtui`.
4. Check that you can turn off the 2.4 GHz band. The comm check tests this. See [Rules](rules.md).

If the Jetson is on the router's Ethernet port and on its Wi-Fi at the same time, pings and routing can fail. Use one link at a time.

In the GL-A1300 admin page, reserve `192.168.8.20` for the MAC address of the laptop's Ethernet adaptor. Renew the laptop's DHCP lease. Check the address with `ip -4 addr`. Use the same adaptor at inspection.

## Jetson Wi-Fi profiles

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

## Comm check

The judges run the [15-minute comm check](rules.md#comm-check) on 2.4 GHz channel 1. You drive on 2.4 GHz, move the Jetson to 5 GHz, turn 2.4 GHz off and drive again. You need a laptop wired to the router, a USB-C cable to the Jetson and a person for the E-stop.

Run `nmcli` and `systemctl` commands on the Jetson. "Over USB" means in an `ssh innex-1-usb` terminal. Run the other commands on the laptop, from the repository root. Replace `ASSIGNED_NAME` with the SSID that the organisers give you.

The wheels turn only if the deployed drive bridge has `dry_run: false` ([Drive bridge launch](../src/innex_drive_bridge/README.md#launch)). The default is a dry run. Deploy that setting before you travel.

At check-in, when the team gets the network name:

1. On the router page `http://192.168.8.1`, give both bands the assigned name and WPA2, with the name shown. Set 2.4 GHz to channel 1 and 20 MHz, but leave it off. If the page won't edit 2.4 GHz while it's off, leave it off and set it in step 7.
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
14. Hold LB with both sticks centred. Move each stick briefly, then let go of LB. If the rover doesn't respond, stop the operator program with Ctrl-C and do step 10 again.
15. Start the reconnect timer on the Jetson again. Leave 2.4 GHz off until your run.
    ```bash
    ssh -t innex-1-lan 'sudo systemctl start wifi-reconnect.timer'
    ```

If the Jetson doesn't reach 5 GHz, plug in USB and run `sudo nmcli connection up rover-5`.

The check compares the deployed commit with local `HEAD` unless you give a reference. It's read-only. It doesn't transfer or build, step the clock or write to `~/innex-deploy.log`, and it fails if the clocks differ by more than 1 second. `--band 5` is the default, and `--band 2.4` accepts only channel 1. If Foxglove Bridge runs, the check also confirms that port `8765` is listening.

## Set the band for a run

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

## Before each run

Put one person at the E-stop and do the checks in [Before you command a motor](safety.md#before-you-command-a-motor). Then, from the laptop:

1. Check that the last [comm check command](#set-the-band-for-a-run) passed with the assigned network name.
2. Run `ping -c 20 192.168.8.10`. Every time must be under 5 ms. The drive bridge takes the quickest delay so far as normal, so on a link that is slow from the start it can't tell that commands are late.
3. Run `./scripts/start_operator.sh`. In Foxglove, connect to `ws://192.168.8.10:8765`. The first time, and after the file changes, load `config/foxglove_operator.json` with **Import from file...** in the layout menu. Close the left sidebar to make the pictures larger.
4. Restart the rover's programs. The average data rate then starts from zero with the video already open:
   ```bash
   ssh -t innex-1-lan 'sudo systemctl restart innex-rover'
   ```
5. Wait for the pictures to return. The `drive_bridge` line, in the **Rover detail** panel under the cameras, says `Press Start with LB up and everything let go`, and nothing else. If it says `Ready`, the Teensy kept its power through the restart: press the E-stop and release it. If it starts with `Dry run, no Teensy:`, the deployed drive bridge still has `dry_run: true`.
6. While the rover waits for Start, a teammate waves a hand in front of each camera. Both pictures keep up with the hand, and both picture panels say `Live`. Then everyone leaves the test area.
7. After 30 seconds of video, the **Data rate** panel says `Good`, which means an average under 3,000 kbps. It says `High` from there to the limit of 4,000.
8. Press Start with LB up and everything let go. The **Rover** panel at the top turns green and says `Ready`.
9. Hold LB and give each [gamepad control](../src/innex_teleop/README.md) except the gate one short nudge.
10. Hold LB and X for 5 s, then LB and B for 5 s. The **Gate** panel ends on `Closed`. After a restart it says `Unknown: hold X` until the gate has moved from one end to the other.

## Warnings during a run

| Warning | What the driver does |
|---|---|
| Both pictures freeze | Let go of LB. The Wi-Fi has dropped and the rover has stopped. No panel changes until it returns, not even a green one. When both picture panels say `Live`, let go of everything and hold LB again. |
| `Late` | Drive in short nudges. The picture is between 0.4 s and 1 s behind. |
| `Old: stop` | Let go of LB. The picture is over 1 s behind, even if it still moves, or none has arrived. If only one camera is old, see [Troubleshooting](jetson.md#troubleshooting). |
| `Read Rover detail below` | Read the full sentence in the **Rover detail** panel. If it says `Commands arrive ... ms late`, let go of everything and check the Wi-Fi. |
