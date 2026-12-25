# Learning roadmap

This page takes you from joining the team to working on the real rover. Do the stages in order. Each one ends with something you can check, so you know when to move on. You don't need the rover until stage 6.

| Stage | You finish when |
|---|---|
| [1. Get access](#1-get-access) | You can open GitHub, Linear and Discord, and you know who to ask for help |
| [2. Set up your computer](#2-set-up-your-computer) | The tests pass and the simulated rover appears |
| [3. Drive one metre](#3-drive-one-metre) | Your own script drives the simulated rover and stops it |
| [4. Open your first pull request](#4-open-your-first-pull-request) | Your fix to these docs is merged |
| [5. Choose a track](#5-choose-a-track) | You've done the track's exercise and have a first task |
| [6. Work on the real rover](#6-work-on-the-real-rover) | A lead has gone through the safety rules with you |

If you work on the mechanical or electrical side, do stage 1, then follow the [mechanical and electrical path](#mechanical-and-electrical-path).

## 1. Get access

Ask a lead for each of these:

- Membership of the InnovaRobotics GitHub organisation. You need it to push a branch.
- An invitation to the INNEX1 Rover team in Linear, where our tasks are.
- An invitation to the team Discord. This repo doesn't contain the invite link.
- The name of one person you can ask when you get stuck.

## 2. Set up your computer

Follow [Set up the project](../ONBOARDING.md). It installs Ubuntu, ROS 2 and the Gazebo simulator, then builds our code.

If any of the tools are new to you, learn enough to follow the steps and leave the rest until you need it.

| Tool | Start with |
|---|---|
| Git and GitHub | [GitHub's Git guide](https://docs.github.com/en/get-started/getting-started-with-git) |
| The Linux command line | [Ubuntu's command line tutorial](https://ubuntu.com/tutorials/command-line-for-beginners) |
| Python | [The Python tutorial](https://docs.python.org/3.12/tutorial/) |

## 3. Drive one metre

Read [System design](system-design.md) to see how the parts of the rover fit together. Then work through [Drive one metre](drive-one-metre.md), where you write a short script that drives the simulated rover.

The walkthrough explains each ROS 2 idea as you need it. For more detail, read the ROS 2 tutorials on [nodes](https://docs.ros.org/en/jazzy/Tutorials/Beginner-CLI-Tools/Understanding-ROS2-Nodes/Understanding-ROS2-Nodes.html), [topics](https://docs.ros.org/en/jazzy/Tutorials/Beginner-CLI-Tools/Understanding-ROS2-Topics/Understanding-ROS2-Topics.html) and [writing a publisher and subscriber in Python](https://docs.ros.org/en/jazzy/Tutorials/Beginner-Client-Libraries/Writing-A-Simple-Py-Publisher-And-Subscriber.html).

Use only ROS 2 Jazzy and Gazebo Harmonic material. Material for ROS 2 Humble or Gazebo Fortress often doesn't work with this project.

## 4. Open your first pull request

By now you've read several of our pages. Choose something that confused you, was wrong or was missing, and fix it. A single sentence is enough. The next person to join gets a better page, and you learn how a change gets reviewed and merged before you change any code.

Follow the steps in [Pull requests](../CONTRIBUTING.md#pull-requests). Ask the person who's helping you to review it.

## 5. Choose a track

Read the pages for one track in order, then do its exercise. After that, [choose a task](how-we-work.md#choose-a-task).

### Teleop and firmware

You work on the path from the gamepad to the wheels, digging belt and bed.

1. Read [Teleop and rover control](system/teleop-and-control.md), then [Control interfaces](interfaces/control.md).
2. Read the package pages for [`innex_teleop`](../src/innex_teleop/README.md) and [`teensy_drive`](../firmware/teensy_drive/README.md).
3. Exercise: run the [Teensy tests](../firmware/teensy_drive/README.md#build-and-test-on-ubuntu-2404) on your own computer. You don't need a Teensy. Then read `test_timeout_boundary_and_rearm` in [`test_drive_core`](../firmware/teensy_drive/test/test_drive_core/test_main.cpp), and explain to a teammate what happens when commands stop.

### Autonomy

You work on finding obstacles, working out where the rover is and driving without an operator.

1. Read [Sensors](system/sensors.md), [Perception](system/perception.md), [Localisation](system/localisation.md), and [Navigation and mission](system/navigation-and-mission.md).
2. Follow the ROS 2 [introduction to tf2](https://docs.ros.org/en/jazzy/Tutorials/Intermediate/Tf2/Introduction-To-Tf2.html), which covers the coordinate frames that all four pages use.
3. Exercise: [replay the recorded sensor data](../src/innex_perception/README.md#offline-mcap-replay) through the obstacle detector. In another terminal, run `ros2 topic echo --field width /perception/boulders`. Each number is how many points the detector marked as an obstacle at that moment. Explain to a teammate why the number changes as the recording plays.

### Comms and video

You work on the Wi-Fi link, the camera streams and the operator's screen.

1. Read [Comms and mission control](system/comms.md), then [Rover router](router.md).
2. Read the package pages for [`innex_video`](../src/innex_video/README.md) and [`innex_linkmeter`](../src/innex_linkmeter/README.md).
3. Exercise: [stream the simulated cameras](../ONBOARDING.md#stream-the-simulated-cameras) to Foxglove. Then use the table in [Bandwidth budget](system/comms.md#bandwidth-budget) to explain to a teammate what would happen if we added a third camera.

## 6. Work on the real rover

1. Read [Rover safety](safety.md).
2. Ask a lead to go through it with you beside the rover, including where the E-stop is and how to use it.
3. Wait until the lead says you're ready before you send a command to a motor.

If your task runs on the Jetson, the computer on the rover, also read [Jetson](jetson.md). To connect to it, you need a Tailscale account and a lead who shares the Jetson with you.

## Mechanical and electrical path

You don't need to install anything for this path. Read these pages in order:

1. [System design](system-design.md) shows the main parts of the rover and how they connect.
2. [Competition rules](rules.md) gives the size, weight and safety limits.
3. [Rover safety](safety.md) applies to everyone who works near the rover. Go through it with a lead, as in [stage 6](#6-work-on-the-real-rover).
4. [Hardware-Software ICD](hardware-software-icd.md) lists the sensor positions, wiring, pins and motor controller settings that the software depends on. If you change one of these on the rover, tell the software team before the next run.
5. For electrical work, [Teensy drive bench checks](../firmware/teensy_drive/BENCH-CHECKS.md) gives the tests to run on real hardware.

Then do [stage 4](#4-open-your-first-pull-request). For a small fix, you can [edit the file on GitHub](https://docs.github.com/en/repositories/working-with-files/managing-files/editing-files) in your browser.
