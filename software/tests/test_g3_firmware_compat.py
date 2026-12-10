"""Regression test for G3 (1.2.0) firmware version compatibility in CanonicalSessionEngine."""

from pcg_app.canonical.session import SUPPORTED_FIRMWARE_VERSIONS


def test_supported_firmware_versions_includes_g3() -> None:
    assert (1, 0, 0) in SUPPORTED_FIRMWARE_VERSIONS
    assert (1, 1, 0) in SUPPORTED_FIRMWARE_VERSIONS
    assert (1, 2, 0) in SUPPORTED_FIRMWARE_VERSIONS
