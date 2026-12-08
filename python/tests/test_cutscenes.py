"""Cutscenes: original gags, played after intermission levels."""

import pytest

from glomph.cutscenes import SCENES, STAGE_ROWS, scene_for_level


@pytest.mark.parametrize("scene", SCENES, ids=lambda s: s.title)
@pytest.mark.parametrize("width", [20, 40, 60])
def test_every_frame_draws_on_the_stage(scene, width) -> None:
    seen_hero = False
    for frame in range(scene.frames):
        for sprite in scene.draw(frame, width):
            assert 0 <= sprite.row < STAGE_ROWS
            assert 0 <= sprite.color < 16
            assert sprite.text
            seen_hero = seen_hero or sprite.text in "<>"
    assert seen_hero


@pytest.mark.parametrize("scene", SCENES, ids=lambda s: s.title)
def test_each_scene_ends_on_a_punchline(scene) -> None:
    last = scene.draw(scene.frames - 1, 50)
    assert any(len(s.text) > 3 for s in last), "a closing line is on screen"


def test_scenes_follow_myman_intermission_levels_in_turn() -> None:
    titles = [scene_for_level(level).title for level in (2, 5, 9, 13, 17)]
    assert titles == ["BOO!", "CONGA", "DOT THIEF", "BOO!", "CONGA"]
