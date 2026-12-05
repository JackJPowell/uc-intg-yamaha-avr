"""Regression coverage for media-player command options."""

from unittest.mock import MagicMock

from ucapi import media_player

from const import SimpleCommands, YamahaConfig
from media_player import YamahaMediaPlayer


def test_command_options_preserve_entity_options() -> None:
    """Pass a command list without overwriting the base entity's options mapping."""
    device = MagicMock()
    device.speaker_pattern_count = 2
    device.state = media_player.States.OFF
    device.source = "HDMI1"
    device.source_list = ["HDMI1"]
    device.muted = False
    device.sound_mode = "Stereo"
    device.sound_mode_list = ["Stereo"]
    device.get_display_volume.return_value = 25
    config = YamahaConfig(identifier="test-avr", name="Test AVR", address="192.0.2.1")

    entity = YamahaMediaPlayer(config, device)

    assert entity.options == {
        media_player.Options.SIMPLE_COMMANDS: [
            *[command.value for command in SimpleCommands],
            "SPEAKER_PATTERN_1",
            "SPEAKER_PATTERN_2",
        ]
    }
    device.events.on.assert_called()
