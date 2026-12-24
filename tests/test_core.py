"""无硬件依赖的核心逻辑测试。运行：python -m unittest discover -s tests -v"""
from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from p2425d.capabilities import (
    FALLBACK_P2425D_CAPS,
    VCP_BLUE_GAIN,
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_DISPLAY_MODE,
    VCP_GREEN_GAIN,
    VCP_INPUT,
    VCP_PRESET_ACTIVE,
    VCP_RED_GAIN,
    VCP_SHARPNESS,
    MonitorInfo,
    build_monitor_info,
    clamp_snap,
    decode_input,
    describe_diagnostic,
    diagnostic_codes,
    feature_range,
    parse_capabilities,
)
from p2425d.controller import MonitorState
from p2425d.scenes import BUILTIN_SCENES, make_custom_scene, scene_matches, scene_summary


def make_info(raw: str = FALLBACK_P2425D_CAPS, description: str = "DELL_P2425D(HDMI)") -> MonitorInfo:
    parsed = parse_capabilities(raw)
    return build_monitor_info(
        parsed,
        description=description,
        device_name=r"\\.\DISPLAY5",
        primary=True,
        timing=(2560, 1440, 100),
    )


class CapabilityTests(unittest.TestCase):
    def test_real_p2425d_caps_parse(self):
        info = make_info()
        self.assertEqual(info.model, "P2425D")
        self.assertTrue(info.is_p2425d)
        self.assertTrue(info.is_dell)
        self.assertEqual(info.display_name, "DELL P2425D")
        self.assertEqual(info.mccs_ver, "2.1")
        for code in (0x10, 0x12, 0x87, 0x16, 0x18, 0x1A, 0x14, 0x60, 0xE2, 0xCC, 0xD6, 0xDC, 0x04, 0x05, 0x08):
            self.assertTrue(info.has(code), hex(code))
        # 0x62 / 0x8D 在探测时会返回数值，但 P2425D 的能力字符串没有声明它们
        self.assertFalse(info.has(0x62))
        self.assertFalse(info.has(0x8D))
        self.assertEqual(info.values(0x14), (0x05, 0x08, 0x0B, 0x0C))
        self.assertEqual(info.values(0x60), (0x0F, 0x11))
        self.assertEqual(info.values(0xDC), (0x00, 0x03, 0x05))

    def test_merged_preset_order_and_mapping(self):
        info = make_info()
        self.assertEqual([p.id for p in info.presets], ["standard", "movie", "game", "warm", "cool", "custom"])
        self.assertEqual([p.label for p in info.presets], ["标准", "电影", "游戏", "暖色", "冷色", "自定义"])
        # 每个预设写自己的寄存器
        self.assertEqual((info.preset("standard").write_code, info.preset("standard").write_value), (0xDC, 0x00))
        self.assertEqual((info.preset("movie").write_code, info.preset("movie").write_value), (0xDC, 0x03))
        self.assertEqual((info.preset("game").write_code, info.preset("game").write_value), (0xDC, 0x05))
        self.assertEqual((info.preset("warm").write_code, info.preset("warm").write_value), (0x14, 0x0B))
        self.assertEqual((info.preset("cool").write_code, info.preset("cool").write_value), (0x14, 0x08))
        self.assertEqual((info.preset("custom").write_code, info.preset("custom").write_value), (0x14, 0x0C))
        # E2 读数映射
        self.assertEqual(
            {v: p.id for v, p in info.preset_by_e2.items()},
            {0x00: "standard", 0x02: "movie", 0x04: "game", 0x0E: "warm", 0x12: "cool", 0x14: "custom"},
        )

    def test_inputs_languages_power(self):
        info = make_info()
        self.assertEqual([(i.code, i.label) for i in info.inputs], [(0x0F, "DisplayPort"), (0x11, "HDMI")])
        self.assertEqual(
            [(o.value, o.label) for o in info.languages][:4],
            [(0x0D, "简体中文"), (0x02, "English"), (0x06, "日本語"), (0x03, "Français")],
        )
        self.assertEqual([o.value for o in info.languages], [0x0D, 0x02, 0x06, 0x03, 0x04, 0x0A, 0x09, 0x0E])
        self.assertEqual([(o.value, o.label) for o in info.power_modes], [(0x01, "开启"), (0x04, "待机"), (0x05, "关机")])

    def test_decode_input_word_and_byte(self):
        info = make_info()
        self.assertEqual(decode_input(0x1111, info), 0x11)  # 真机 HDMI 读数
        self.assertEqual(decode_input(0x0F0F, info), 0x0F)
        self.assertEqual(decode_input(0x11, info), 0x11)
        self.assertEqual(decode_input(0x000F, info), 0x0F)

    def test_feature_ranges_match_measured_hardware(self):
        info = make_info()
        contrast = feature_range(info, VCP_CONTRAST, 100)
        self.assertEqual((contrast.minimum, contrast.maximum, contrast.step), (25, 100, 1))
        sharp = feature_range(info, VCP_SHARPNESS, 100)
        self.assertEqual((sharp.minimum, sharp.maximum, sharp.step), (0, 100, 10))
        for code in (VCP_RED_GAIN, VCP_GREEN_GAIN, VCP_BLUE_GAIN):
            rng = feature_range(info, code, 100)
            self.assertEqual((rng.minimum, rng.maximum, rng.step), (30, 100, 1))
        bright = feature_range(info, VCP_BRIGHTNESS, 100)
        self.assertEqual((bright.minimum, bright.maximum, bright.step), (0, 100, 1))

    def test_clamp_snap(self):
        info = make_info()
        sharp = feature_range(info, VCP_SHARPNESS, 100)
        # 真机：51–54 → 50，55–59 → 60，100 保持 100
        self.assertEqual([clamp_snap(v, sharp) for v in (51, 54, 55, 59, 100, 0, 5)], [50, 50, 60, 60, 100, 0, 10])
        contrast = feature_range(info, VCP_CONTRAST, 100)
        self.assertEqual([clamp_snap(v, contrast) for v in (-5, 0, 24, 25, 26, 150)], [25, 25, 25, 25, 26, 100])
        gain = feature_range(info, VCP_RED_GAIN, 100)
        self.assertEqual([clamp_snap(v, gain) for v in (0, 29, 30, 31)], [30, 30, 30, 31])

    def test_diagnostics_use_readback_values(self):
        info = make_info()
        codes = diagnostic_codes(info)
        self.assertIn(VCP_PRESET_ACTIVE, codes)
        self.assertNotIn(0x62, codes)
        name, cur, rng, access = describe_diagnostic(info, VCP_PRESET_ACTIVE, 0x0E, 255)
        self.assertEqual(cur, "0x0E · 暖色")
        self.assertEqual(access, "只读")
        name, cur, rng, access = describe_diagnostic(info, VCP_INPUT, 0x1111, 0x1111)
        self.assertIn("HDMI", cur)
        self.assertEqual(access, "读写")
        name, cur, rng, access = describe_diagnostic(info, 0xDF, 0x0201, 0xFFFF)
        self.assertEqual(cur, "2.1")
        name, cur, rng, access = describe_diagnostic(info, 0xAC, 19928, 0xFFFF)
        self.assertEqual(cur, "199.28 kHz")
        name, cur, rng, access = describe_diagnostic(info, 0x04, None, None)
        self.assertEqual(access, "写入")

    def test_non_dell_is_read_only(self):
        info = make_info(description="ACME MONITOR(XYZ)")
        # caps 里 model 是 P2425D 时仍按 P2425D 识别，所以用另一份能力字符串验证非 Dell
        caps = (
            "(prot(monitor)type(LCD)model(OTHER)cmds(01)vcp(10 12 60(0F 11))mccs_ver(2.1))"
        )
        parsed = parse_capabilities(caps)
        other = build_monitor_info(parsed, description="ACME MONITOR", device_name="x", primary=False, timing=None)
        self.assertFalse(other.is_dell)
        self.assertFalse(other.is_writable)

    def test_other_dell_is_capability_driven(self):
        caps = (
            "(prot(monitor)type(LCD)model(U2723QE)cmds(01)vcp(10 12 60(0F 11))mccs_ver(2.1))"
        )
        info = build_monitor_info(
            parse_capabilities(caps),
            description="DELL U2723QE(DP)",
            device_name="x",
            primary=True,
            timing=None,
        )
        self.assertTrue(info.is_dell)
        self.assertFalse(info.is_p2425d)
        self.assertEqual(info.display_name, "DELL U2723QE(DP)")
        # 非 P2425D 不套用 P2425D 的收紧范围
        rng = feature_range(info, VCP_CONTRAST, 100)
        self.assertEqual((rng.minimum, rng.step), (0, 1))
        self.assertEqual(info.presets, [])


class SceneTests(unittest.TestCase):
    def test_builtin_scenes_are_valid_for_p2425d(self):
        info = make_info()
        self.assertEqual(len(BUILTIN_SCENES), 4)
        contrast = feature_range(info, VCP_CONTRAST, 100)
        sharp = feature_range(info, VCP_SHARPNESS, 100)
        for scene in BUILTIN_SCENES:
            self.assertIn(scene.preset_id, [p.id for p in info.presets], scene.id)
            self.assertEqual(clamp_snap(scene.contrast, contrast), scene.contrast, scene.id)
            self.assertEqual(clamp_snap(scene.sharpness, sharp), scene.sharpness, scene.id)
            self.assertTrue(0 <= scene.brightness <= 100)
            self.assertIn(scene.icon, {"sun", "book", "film", "moon"})

    def test_scene_match_and_custom(self):
        info = make_info()
        office = BUILTIN_SCENES[0]
        self.assertEqual((office.brightness, office.contrast), (59, 59))
        state = MonitorState(brightness=59, contrast=59, sharpness=50, preset_id="standard")
        self.assertTrue(scene_matches(office, state))
        state.brightness = 58
        self.assertFalse(scene_matches(office, state))

        custom = make_custom_scene("写代码", state, info, {"custom-1"})
        self.assertEqual(custom.id, "custom-2")
        self.assertFalse(custom.builtin)
        self.assertEqual((custom.brightness, custom.contrast, custom.sharpness, custom.preset_id), (58, 59, 50, "standard"))
        self.assertIn("亮度 58", scene_summary(custom, info))
        self.assertIn("标准", scene_summary(custom, info))


if __name__ == "__main__":
    unittest.main(verbosity=2)
