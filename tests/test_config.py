"""Settings file and command-line overrides."""

import pytest

from weightroom_cam.config import Config, load_config, with_overrides


def test_missing_file_means_defaults(tmp_path):
    assert load_config(tmp_path / "weightroom-cam.toml") == Config()


def test_file_settings_apply_and_flags_given_override_them(tmp_path):
    path = tmp_path / "weightroom-cam.toml"
    path.write_text("threshold = 0.9\nmm_per_px = 3.1\ncamera = 1\n")

    config = with_overrides(load_config(path), threshold=0.97, camera=None)

    assert config.threshold == 0.97  # flag wins
    assert config.mm_per_px == 3.1  # from file
    assert config.camera == 1  # flag not given


def test_a_misspelt_setting_is_reported(tmp_path):
    path = tmp_path / "weightroom-cam.toml"
    path.write_text("treshold = 0.9\n")

    with pytest.raises(ValueError, match="treshold"):
        load_config(path)
