from ....compiler.compiler import StateCompiler
from ....compiler.state import LightState
from ....generic.command import *
from ....generic.effect import Effect
from ..ks03_new.constants import *
from ..ks03_new.platform_commands import *


effect_to_scene_mapping = {
    Effect.JUMP_7: KS03NewScene.JUMP_7,
    Effect.JUMP_3: KS03NewScene.JUMP_3,
    Effect.FADE_7: KS03NewScene.FADE_7,
    Effect.FADE_3: KS03NewScene.FADE_3,
    Effect.FLASH: KS03NewScene.FLASH,
    Effect.AUTO: KS03NewScene.AUTO,
}

effect_to_music_model_mapping = {
    Effect.FADE_7_FAST_ON_NOISE: KS03NewMusicModel.FADE_7_FAST_ON_NOISE,
    Effect.TWO_FADE_FAST_ON_NOISE: KS03NewMusicModel.TWO_FADE_FAST_ON_NOISE,
    Effect.JUMP_ON_NOISE_PAUSE_QUIET: KS03NewMusicModel.JUMP_ON_NOISE_PAUSE_QUIET,
    Effect.JUMP_ON_NOISE_OFF_QUIET: KS03NewMusicModel.JUMP_ON_NOISE_OFF_QUIET,
}


class KS05Compiler(StateCompiler):
    """Compiler for the dual-zone KS05 protocol.

    Captured from the Keepsmile app (KS05, 2026-12-26):
    - RGB top zone:  5A 00 01 RR GG BB 00 BBright 00 A5  (RGB 0-255, brightness 0-100)
    - White top zone: 5A 00 02 00 00 00 WW BBright 00 A5 (WW ~230 warm .. ~38 cold)
    - Zone switch:   5B F0/0F <zone> B5  (zone 1 = top, zone 2 = bottom)
    """

    def compile(self, state: LightState):
        platform_commands: list[PlatformCommand] = []

        if cmd := state.state.get('SwitchCommand'):
            platform_commands.append(KS03NewSwitchCommand(cmd.on, zone=1))

        brightness = 100
        if cmd := state.state.get('BrightnessCommand'):
            brightness = max(1, int(cmd.brightness * 100 / 255))

        speed = 0
        if speed_cmd := state.state.get('SpeedCommand'):
            speed = speed_cmd.speed

        if cmd := state.state.get('EffectCommand'):
            if cmd.effect != Effect.NONE:
                music_model = effect_to_music_model_mapping.get(cmd.effect)
                scene = effect_to_scene_mapping.get(cmd.effect)
                if music_model:
                    platform_commands.append(
                        KS03NewMusicModelCommand(music_model, speed)
                    )
                if scene:
                    platform_commands.append(
                        KS03NewSceneCommand(scene, speed, brightness)
                    )
                return platform_commands

        if white_cmd := state.state.get('WhiteCommand'):
            platform_commands.append(
                KS03NewRGBWBrightnessSpeedCommand(
                    red=0, green=0, blue=0,
                    white=white_cmd.white,
                    brightness=brightness, speed=speed,
                    is_rgb=False,
                )
            )
            return platform_commands

        r = g = b = 255
        if rgb_cmd := state.state.get('RGBCommand'):
            r, g, b = rgb_cmd.red, rgb_cmd.green, rgb_cmd.blue

        platform_commands.append(
            KS03NewRGBWBrightnessSpeedCommand(
                red=r, green=g, blue=b, white=0,
                brightness=brightness, speed=speed,
                is_rgb=True,
            )
        )
        return platform_commands
