# Set up the project

This page sets up your computer, builds our code and starts the simulated rover. It's stage 2 of the [learning roadmap](docs/roadmap.md). You need [access to our GitHub organisation](docs/roadmap.md#1-get-access) first, and you don't need any hardware.

## Set up your computer

Follow the guide for your computer:

- Mac: [Set up a Mac](docs/setup-mac.md)
- Windows: [Set up Windows with WSL](docs/setup-windows.md)
- Ubuntu 24.04: [Install ROS 2 on Ubuntu](docs/setup-ubuntu.md)

On a Mac or a Windows PC, install Ubuntu first. Then continue with the Ubuntu guide inside the virtual machine or WSL.

## Check your setup

The Ubuntu guide includes three checks:

- The listener prints the talker's messages.
- Gazebo shows shapes.
- The `/chatter` topic appears in Foxglove.

If a check fails, use the troubleshooting table in the guide. If the table doesn't solve the problem, [ask for help](#get-help).

## Build the workspace and run the simulation

Run these steps in your Ubuntu environment. On a Mac, use an SSH session to the virtual machine. On Windows, use an Ubuntu terminal.

1. Create an SSH key inside Ubuntu (if you don't have one yet) and add `~/.ssh/id_ed25519.pub` in GitHub under **Settings** > **SSH and GPG keys** (see GitHub's [SSH key guide](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/adding-a-new-ssh-key-to-your-github-account)):
   ```bash
   ssh-keygen -t ed25519
   cat ~/.ssh/id_ed25519.pub
   ```

2. Set up rosdep. Do this once for each computer.
   ```bash
   sudo rosdep init
   rosdep update
   ```
   If `rosdep init` reports that the sources file already exists, go to the next step.

3. Create the workspace and clone the repo.
   ```bash
   mkdir -p ~/innex_ws/src
   cd ~/innex_ws/src
   git clone git@github.com:InnovaRobotics/innex-1.git
   ```
   If you haven't used Git on this computer, set the name and email that go on your commits. Commits here are public, so you can use the [private address GitHub gives you](https://docs.github.com/en/account-and-profile/setting-up-and-managing-your-personal-account-on-github/managing-email-preferences/setting-your-commit-email-address).
   ```bash
   git config --global user.name "YOUR NAME"
   git config --global user.email "YOUR EMAIL"
   ```

4. Install the dependencies from the workspace root. The last command adds the LiDAR matcher, which `rosdep` doesn't have.
   ```bash
   cd ~/innex_ws
   rosdep install --from-paths src --ignore-src -y
   sudo apt install -y python3-pip
   python3 -m pip install --user --break-system-packages -r src/innex-1/src/innex_localisation/requirements.txt
   ```

5. Build the workspace and load it.
   ```bash
   colcon build --symlink-install
   source install/setup.bash
   ```
   Add the workspace to your start-up file, so every new terminal loads it:
   ```bash
   echo "source ~/innex_ws/install/setup.bash" >> ~/.bashrc
   ```
   Run `colcon build` from `~/innex_ws` each time you change code. Don't run it from inside `src`.

6. Download the recorded sensor data that some tests use, then run the tests.
   ```bash
   ./src/innex-1/scripts/fetch_fixtures.sh
   colcon test
   colcon test-result --verbose
   ```
   The summary line must show 0 errors and 0 failures.

7. Start the simulation. On a Mac, run this command in a terminal on the VM desktop, which is the UTM window. On Windows, run it in an Ubuntu terminal.
   ```bash
   ros2 launch innex_sim moon_yard.launch.xml
   ```
   Gazebo opens with the arena. The rover is in the start zone.

   From an SSH session, add `gui:=false`. An SSH session has no display. In a second terminal, run `ros2 topic list`. If the list shows only `/parameter_events` and `/rosout`, wait a few seconds and run the command again.

Your computer is ready. Next, write a script that [drives the simulated rover one metre](docs/drive-one-metre.md). If you plan to use a coding agent with this repository, read [AI coding agents](docs/ai/overview.md).

## Stream the simulated cameras

This step is optional. It shows the simulated camera video in Foxglove.

1. Stop the simulation with Ctrl+C, then start it again with `video:=true`. On a Mac VM without GPU raycasting, `lidar:=false` keeps the frame rate smooth.
   ```bash
   ros2 launch innex_sim moon_yard.launch.xml video:=true lidar:=false
   ```
2. Connect Foxglove to `ws://localhost:8765` (or `ws://IP_ADDRESS:8765` from macOS) to view `/oak_front/video` and `/oak_rear/video`.
3. To drive with a wired game controller, plug it in and run `ros2 launch innex_teleop joy.launch.xml` in a second terminal. Hold LB/L1 to drive (see [`innex_teleop`](src/innex_teleop/README.md)).

## Get help

Ask in the team Discord. Say which command you ran and what you tried. Paste the exact error.
