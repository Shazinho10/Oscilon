import pytest

from shared.config import Settings


def test_settings_select_renderer_image_by_profile() -> None:
    settings = Settings(
        manim_image="core-image",
        renderer_math_image="math-image",
        renderer_physics_image="physics-image",
        renderer_chemistry_image="chemistry-image",
        renderer_data_image="data-image",
        renderer_motion_image="motion-image",
    )

    assert settings.renderer_image("core") == "core-image"
    assert settings.renderer_image("math") == "math-image"
    assert settings.renderer_image("physics") == "physics-image"
    assert settings.renderer_image("chemistry") == "chemistry-image"
    assert settings.renderer_image("data") == "data-image"
    assert settings.renderer_image("motion") == "motion-image"


def test_settings_reject_unknown_renderer_profile() -> None:
    with pytest.raises(ValueError, match="Unknown renderer profile"):
        Settings().renderer_image("unknown")
