import os
import subprocess
import xml.etree.ElementTree as ET

from helpers import (ARENA_LENGTH, ARENA_WIDTH, circle_rect_distance,
                     CRATERS, Rect, ROCK_COUNT, rock_includes, START_ZONE,
                     WORLD)

ROCK_RADIUS = 0.2


def gz_env(models_dir):
    env = dict(os.environ)
    env['GZ_SIM_RESOURCE_PATH'] = str(models_dir)
    # gz sdf -k resolves model:// URIs through SDF_PATH, not GZ_SIM_RESOURCE_PATH.
    env['SDF_PATH'] = str(models_dir)
    return env


def test_gz_sdf_check(models_dir):
    result = subprocess.run(['gz', 'sdf', '-k', str(WORLD)],
                            env=gz_env(models_dir), capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'Valid' in result.stdout


def test_rock_layout():
    rocks = rock_includes()
    assert len(rocks) == ROCK_COUNT
    assert len({rock.name for rock in rocks}) == len(rocks)
    for rock in rocks:
        assert ROCK_RADIUS <= rock.x <= ARENA_LENGTH - ROCK_RADIUS, rock.name
        assert ROCK_RADIUS <= rock.y <= ARENA_WIDTH - ROCK_RADIUS, rock.name
        assert circle_rect_distance(rock.x, rock.y, START_ZONE) >= ROCK_RADIUS, rock.name


def test_zone_markers_are_gui_only_and_clear_of_craters():
    tree = ET.parse(WORLD)
    model = tree.find(".//model[@name='zone_markers']")
    assert model is not None
    visuals = model.findall('.//visual')
    assert visuals
    for visual in visuals:
        name = visual.attrib.get('name')
        flags = visual.find('visibility_flags')
        assert flags is not None and flags.text.strip() == '1', name
        px, py = (float(v) for v in visual.findtext('pose').split()[:2])
        sx, sy = (float(v) for v in visual.findtext('geometry/box/size').split()[:2])
        rect = Rect(px - sx / 2, px + sx / 2, py - sy / 2, py + sy / 2)
        for crater in CRATERS:
            dist = circle_rect_distance(crater.x, crater.y, rect)
            assert dist >= crater.diameter / 2, f'{name} overlaps {crater.name}'


def test_headless_smoke(models_dir):
    result = subprocess.run(
        ['gz', 'sim', '-s', '-r', '--iterations', '1000', str(WORLD)],
        env=gz_env(models_dir), capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
