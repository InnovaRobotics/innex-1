"""Check the Bash entry points without a Jetson or a network connection."""

import os
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENV = 'scripts/env.sh'
DEPLOY = 'scripts/deploy_jetson.sh'
START_ROVER = 'scripts/start_rover.sh'
START_OPERATOR = 'scripts/start_operator.sh'
CONFLICTS = ('ROS_LOCALHOST_ONLY', 'ROS_DISCOVERY_SERVER', 'FASTDDS_DEFAULT_PROFILES_FILE')


@pytest.mark.parametrize('script', [ENV, DEPLOY, START_ROVER, START_OPERATOR])
def test_shell(script):
    subprocess.run(['bash', '-n', script], cwd=ROOT, check=True)
    if shutil.which('shellcheck'):
        subprocess.run(['shellcheck', script], cwd=ROOT, check=True)


def environment(role, **overrides):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('ROS_', 'INNEX_'))}
    env.update(dict.fromkeys(
        CONFLICTS + ('ROS_STATIC_PEERS', 'FASTRTPS_DEFAULT_PROFILES_FILE'), 'stale'))
    env.update(overrides)
    result = subprocess.run(
        ['bash', '-euc', 'source scripts/env.sh "$1" >&2; [[ $- == *u* ]]; env', '_', role],
        env=env, cwd=ROOT, text=True, capture_output=True, check=True)
    assert 'ros2 daemon stop' in result.stderr
    return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)


@pytest.mark.parametrize(('role', 'peer'), [
    ('laptop', '192.168.8.10'), ('jetson', '192.168.8.20'), ('local', None)])
def test_discovery(role, peer):
    env = environment(role)
    assert env['RMW_IMPLEMENTATION'] == 'rmw_fastrtps_cpp'
    assert env['ROS_AUTOMATIC_DISCOVERY_RANGE'] == 'LOCALHOST'
    assert env.get('ROS_STATIC_PEERS') == peer
    assert env['ROS_DOMAIN_ID'] == '42'
    assert not set(CONFLICTS).intersection(env)
    # Without this profile, a third of the LiDAR scans vanish between processes.
    profile = ROOT / 'config' / 'fastdds_large_clouds.xml'
    assert env['FASTRTPS_DEFAULT_PROFILES_FILE'] == str(profile)
    segment = ET.parse(profile).find('.//{*}segment_size')
    assert int(segment.text) >= 32 * 1024 * 1024


def test_overrides():
    env = environment('laptop', INNEX_JETSON_IP='rover', ROS_DOMAIN_ID='8',
                      INNEX_DOMAIN_ID='9', INNEX_FASTRTPS_PROFILE='/tmp/test profile.xml')
    assert env['ROS_STATIC_PEERS'] == 'rover'
    assert env['ROS_DOMAIN_ID'] == '8'
    assert env['FASTRTPS_DEFAULT_PROFILES_FILE'] == '/tmp/test profile.xml'
    assert 'FASTDDS_DEFAULT_PROFILES_FILE' not in env
    env = environment('jetson', INNEX_LAPTOP_IP='operator', INNEX_DOMAIN_ID='9')
    assert env['ROS_STATIC_PEERS'] == 'operator'
    assert env['ROS_DOMAIN_ID'] == '9'


def test_entry_points():
    result = subprocess.run([ENV, 'local'], cwd=ROOT, capture_output=True)
    assert result.returncode != 0 and b'source scripts/env.sh' in result.stderr
    subprocess.run([DEPLOY, '--help'], cwd=ROOT, check=True)
    result = subprocess.run([DEPLOY, 'HEAD', '--host', 'innex-1'], cwd=ROOT, capture_output=True)
    assert result.returncode != 0 and b'--allow-tailscale' in result.stderr


def test_offline_deploy(tmp_path, monkeypatch):
    """Run both halves of a real bundle transfer with a local stand-in for SSH."""
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.startswith('INNEX_'):
            monkeypatch.delenv(key)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('PATH', f'{tmp_path}:{os.environ["PATH"]}')
    monkeypatch.setenv('INNEX_CPU_LIMIT', str(tmp_path / 'limit'))
    (tmp_path / 'limit').write_text('1344000')
    shutil.copytree(ROOT / 'config', 'config')
    shutil.copytree(ROOT / 'scripts', 'scripts')
    ssh = tmp_path / 'ssh'
    ssh.write_text(r'''#!/usr/bin/env bash
sudo() {
  case $2 in
    nvpmodel) echo "NV Power Mode: ${MODE:-25W}" ;;
    awk) return "${NODE:-0}" ;;
    chronyc) return 1 ;;
    date) touch "$HOME/stepped" ;;
    *) touch "$HOME/stepped"; exit 1 ;;
  esac
}
systemctl() { return "${SERVICE:-0}"; }
iw() { printf 'Interface wlan0\nSSID: test\nfreq: %s\nPower save: off\n' "${FREQ:-5180}"; }
rfkill() { echo "bluetooth ${BT:-blocked} unblocked"; }
ip() { echo "${ADDRESSES:-}"; }
pgrep() { return "${ROS_IDLE:-1}"; }
ss() { if [[ -z ${NO_SOCKET:-} ]]; then echo 'LISTEN :8765'; fi; }
date() {
  if [[ $* == '-u +%s' && ! -f $HOME/stepped ]]; then echo $(($(command date -u +%s) + ${SKEW:-0}))
  else command date "$@"; fi
}
export -f sudo systemctl iw rfkill ip pgrep ss date
bash -c "${!#}"
''')
    ssh.chmod(0o755)

    def git(*args):
        return subprocess.check_output(['git', *args], text=True).strip()

    git('init', '-q')
    for name in ('base', 'target'):
        git('-c', 'user.name=Test', '-c', 'user.email=test@example.org',
            'commit', '--allow-empty', '-qm', name)
        if name == 'base':
            git('clone', '-q', '.', 'innex-1')
    sha = git('rev-parse', 'HEAD')

    def deploy(*args, **variables):
        return subprocess.run([DEPLOY, *args], text=True, capture_output=True,
                              env={**os.environ, **variables})

    assert deploy('--comm-check').returncode != 0
    # R39.2.1 cold-boot race leaves CPU limit at 1,728,000 kHz; preflight must fail.
    (tmp_path / 'limit').write_text('1728000')
    bad_limit = deploy(sha, '--no-build')
    assert bad_limit.returncode != 0 and '25 W' in bad_limit.stderr
    (tmp_path / 'limit').write_text('1344000')

    for fault in (
        {'MODE': 'MAXN_SUPER'}, {'SERVICE': '1'}, {'BT': 'unblocked'},
        {'SKEW': '5', 'ROS_IDLE': '0'}, {'SKEW': '-5', 'NODE': '2'},
        {'ADDRESSES': '2: wlan0 inet 192.168.8.10/24\n3: eth0 inet 192.168.8.11/24'},
    ):
        assert deploy(sha, '--no-build', **fault).returncode != 0
    assert not (tmp_path / 'stepped').exists()
    assert git('-C', 'innex-1', 'rev-parse', 'HEAD') != sha
    result = deploy(sha, '--no-build', SKEW='5')
    assert result.returncode == 0, result.stderr
    assert (tmp_path / 'stepped').exists()
    assert git('-C', 'innex-1', 'rev-parse', 'HEAD') == sha
    assert git('-C', 'innex-1', 'rev-parse', '--abbrev-ref', 'HEAD') == 'HEAD'
    log_after_deploy = (tmp_path / 'innex-deploy.log').read_text()
    assert f'| {sha} | {sha} | 25W |' in log_after_deploy

    # --comm-check must be strictly read-only: fail on clock skew without stepping or logging.
    (tmp_path / 'stepped').unlink()
    skewed_check = deploy('--comm-check', INNEX_SSID='test', SKEW='5')
    assert skewed_check.returncode != 0
    assert not (tmp_path / 'stepped').exists()
    assert (tmp_path / 'innex-deploy.log').read_text() == log_after_deploy

    assert deploy('--comm-check', FREQ='2412').returncode != 0
    assert deploy('--comm-check', NO_SOCKET='1', ROS_IDLE='0').returncode != 0
    assert deploy('--comm-check', INNEX_SSID='other').returncode != 0
    ok_check = deploy('--comm-check', INNEX_SSID='test')
    assert ok_check.returncode == 0, ok_check.stderr
    assert '15 minutes' in ok_check.stdout
    assert (tmp_path / 'innex-deploy.log').read_text() == log_after_deploy
    (tmp_path / 'innex-1' / 'local-edit').touch()
    assert deploy(sha, '--no-build').returncode != 0


def test_start_scripts_role_and_launch_args(tmp_path):
    """Verify start_rover.sh and start_operator.sh select the right role and forward args."""
    shutil.copytree(ROOT / 'config', tmp_path / 'config')
    shutil.copytree(ROOT / 'scripts', tmp_path / 'scripts')
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    fake_ros2 = bin_dir / 'ros2'
    fake_ros2.write_text(
        '#!/usr/bin/env bash\n'
        'printf "PEERS=%s\\nARGS=%s\\n" "${ROS_STATIC_PEERS:-none}" "$*"\n'
    )
    fake_ros2.chmod(0o755)
    # Shadow /opt/ros/jazzy/bin after env.sh sources /opt/ros/jazzy/setup.bash.
    install_dir = tmp_path / 'install'
    install_dir.mkdir()
    (install_dir / 'setup.bash').write_text(f'export PATH="{bin_dir}:$PATH"\n')

    env = {k: v for k, v in os.environ.items() if not k.startswith(('ROS_', 'INNEX_'))}
    env['PATH'] = f'{bin_dir}:{env["PATH"]}'

    rover = subprocess.run(
        [START_ROVER, 'video:=false'], cwd=tmp_path, env=env,
        text=True, capture_output=True, check=True)
    assert 'PEERS=192.168.8.20' in rover.stdout
    assert 'ARGS=launch innex_bringup rover_bringup.launch.xml video:=false' in rover.stdout

    op_laptop = subprocess.run(
        [START_OPERATOR, 'use_sim_time:=true'], cwd=tmp_path, env=env,
        text=True, capture_output=True, check=True)
    assert 'PEERS=192.168.8.10' in op_laptop.stdout
    assert 'ARGS=launch innex_bringup operator.launch.xml use_sim_time:=true' in op_laptop.stdout

    op_local = subprocess.run(
        [START_OPERATOR, 'local', 'teleop:=false'], cwd=tmp_path, env=env,
        text=True, capture_output=True, check=True)
    assert 'PEERS=none' in op_local.stdout
    assert 'ARGS=launch innex_bringup operator.launch.xml teleop:=false' in op_local.stdout


def test_clock_sync_fallback_when_chrony_noop(tmp_path, monkeypatch):
    """Fall back to date -u -s when chronyc makestep exits 0 without moving the clock."""
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.startswith('INNEX_'):
            monkeypatch.delenv(key)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('PATH', f'{tmp_path}:{os.environ["PATH"]}')
    monkeypatch.setenv('INNEX_CPU_LIMIT', str(tmp_path / 'limit'))
    (tmp_path / 'limit').write_text('1344000')
    shutil.copytree(ROOT / 'config', 'config')
    shutil.copytree(ROOT / 'scripts', 'scripts')
    ssh = tmp_path / 'ssh'
    ssh.write_text(r'''#!/usr/bin/env bash
sudo() {
  case $2 in
    nvpmodel) echo "NV Power Mode: 25W" ;;
    awk) return "${NODE:-0}" ;;
    chronyc) touch "$HOME/chrony_called"; return 0 ;;
    date) touch "$HOME/stepped" ;;
    *) exit 1 ;;
  esac
}
systemctl() { return 0; }
iw() { printf 'Interface wlan0\nPower save: off\n'; }
rfkill() { echo 'bluetooth blocked unblocked'; }
ip() { echo ''; }
pgrep() { return "${ROS_IDLE:-1}"; }
date() {
  if [[ $* == '-u +%s' && ! -f $HOME/stepped ]]; then echo $(($(command date -u +%s) + ${SKEW:-0}))
  else command date "$@"; fi
}
export -f sudo systemctl iw rfkill ip pgrep date
bash -c "${!#}"
''')
    ssh.chmod(0o755)

    def git(*args):
        return subprocess.check_output(['git', *args], text=True).strip()

    git('init', '-q')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.org',
        'commit', '--allow-empty', '-qm', 'base')
    git('clone', '-q', '.', 'innex-1')
    sha = git('rev-parse', 'HEAD')

    def deploy(*args, **variables):
        return subprocess.run([DEPLOY, *args], text=True, capture_output=True,
                              env={**os.environ, **variables})

    for fault in ({'SKEW': '5', 'ROS_IDLE': '0'}, {'SKEW': '-5', 'NODE': '2'}):
        assert deploy(sha, '--host', 'innex-1-usb', '--no-build', **fault).returncode != 0
    assert not (tmp_path / 'chrony_called').exists()
    assert not (tmp_path / 'stepped').exists()

    result = deploy(sha, '--host', 'innex-1-usb', '--no-build', SKEW='5')
    assert result.returncode == 0, result.stderr
    assert (tmp_path / 'chrony_called').exists()
    assert (tmp_path / 'stepped').exists()
