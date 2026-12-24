"""真实硬件上的界面自动化冒烟测试（会短暂修改并恢复显示器参数）。

覆盖：滑块点击提交、预设切换、RGB 增益自动进入自定义、场景应用/保存/删除、
OSD 语言切换、取消输入源切换、重新扫描，以及弹窗截图。运行：
    python tools/ui_interaction_test.py [截图输出目录]
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["P2425D_NO_TRAY"] = "1"

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from p2425d.app import _enable_dpi_awareness, _install_excepthook
from p2425d.capabilities import VCP_BRIGHTNESS, VCP_CONTRAST, VCP_SHARPNESS
from p2425d.controller import WriteResult
from p2425d.store import AppStore
from p2425d.ui import icons, theme
from p2425d.ui.dialogs import ConfirmDialog, SaveSceneDialog
from p2425d.ui.main_window import ErrorView, MainWindow
from p2425d.ui.pages import base as base_mod
from p2425d.ui.pages import scenes as scenes_mod
from p2425d.ui.widgets import SceneCard

_enable_dpi_awareness()
_install_excepthook()
QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
app = QApplication(sys.argv)
app.setApplicationName("P2425D 控制中心")
app.setStyle("Fusion")
theme.apply_app_theme(app)
app.setWindowIcon(icons.app_icon())

outdir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "screenshots"
outdir.mkdir(parents=True, exist_ok=True)

store_path = Path(os.environ.get("TEMP", str(ROOT))) / "p2425d-ui-interaction-settings.json"
for suffix in ("",):
    if store_path.exists():
        try:
            store_path.unlink()
        except OSError:
            pass
store = AppStore(store_path)
win = MainWindow(store=store, no_tray=True)
win.resize(1220, 840)
win.show()

results: list[WriteResult] = []
connected_count = {"n": 0}
failures: list[str] = []


def check(cond: bool, label: str) -> None:
    if cond:
        print("  PASS", label)
    else:
        print("  FAIL", label)
        failures.append(label)


def wait_until(pred, timeout: float = 10.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if pred():
            return True
        QTest.qWait(20)
    return False


def wait_new_result(before: int, timeout: float = 12.0) -> WriteResult | None:
    if not wait_until(lambda: len(results) > before, timeout):
        return None
    app.processEvents()
    return results[-1]


def set_value(code: int, value: int) -> WriteResult | None:
    before = len(results)
    win.controller.set_value(code, value)
    return wait_new_result(before)


def set_preset(preset_id: str) -> WriteResult | None:
    before = len(results)
    win.controller.set_preset(preset_id)
    return wait_new_result(before)


def set_language(value: int) -> WriteResult | None:
    before = len(results)
    win.controller.set_language(value)
    return wait_new_result(before)


def wait_state(**kwargs) -> bool:
    def pred():
        st = win._state
        if st is None:
            return False
        return all(getattr(st, k) == v for k, v in kwargs.items())

    return wait_until(pred, 6.0)


def click_slider_ratio(slider, ratio: float) -> int:
    margin = 10.0
    usable = max(1.0, slider.width() - 2 * margin)
    x = int(round(margin + ratio * usable))
    pos = QPoint(max(0, min(slider.width() - 1, x)), slider.height() // 2)
    QTest.mousePress(slider, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    QTest.mouseRelease(slider, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    app.processEvents()
    return slider.value()


def find_button(parent, text: str) -> QPushButton | None:
    for btn in parent.findChildren(QPushButton):
        if btn.text().strip() == text:
            return btn
    return None


class FakeConfirmAccepted:
    def __init__(self, *args, **kwargs):
        pass

    def exec(self):
        return QDialog.DialogCode.Accepted


class FakeConfirmRejected:
    def __init__(self, *args, **kwargs):
        pass

    def exec(self):
        return QDialog.DialogCode.Rejected


class FakeSaveDialog:
    def __init__(self, *args, **kwargs):
        pass

    def exec(self):
        return QDialog.DialogCode.Accepted

    def name(self):
        return "写代码"


def run_tests() -> None:
    QTest.qWait(300)
    initial = win._state
    print("INITIAL", initial.brightness, initial.contrast, initial.sharpness, initial.gain_red, initial.gain_green, initial.gain_blue, initial.preset_id, initial.input_code, initial.language)
    orig = dict(
        brightness=initial.brightness,
        contrast=initial.contrast,
        sharpness=initial.sharpness,
        gain_red=initial.gain_red,
        gain_green=initial.gain_green,
        gain_blue=initial.gain_blue,
        preset=initial.preset_id,
        language=initial.language,
    )

    # ---------------- 1. 画面页：鼠标点击滑块直接提交并回读
    print("TEST picture sliders")
    win.navigate("picture")
    QTest.qWait(250)
    page = win._pages["picture"]
    before = len(results)
    target = click_slider_ratio(page._sliders[VCP_BRIGHTNESS].slider, 0.62)
    res = wait_new_result(before)
    check(res is not None and res.ok and res.actual == target, f"brightness click commits {target} (result={res})")
    check(wait_state(brightness=target), "state brightness updated")
    check(page._sliders[VCP_BRIGHTNESS].value == target, "slider shows readback")
    check(page._bars[VCP_BRIGHTNESS].value == target, "range bar updates")
    res = set_value(VCP_BRIGHTNESS, orig["brightness"])
    check(res is not None and res.ok and res.actual == orig["brightness"], "brightness restore")

    before = len(results)
    target = click_slider_ratio(page._sliders[VCP_SHARPNESS].slider, 0.56)
    res = wait_new_result(before)
    check(target == 60 and res is not None and res.ok and res.actual == 60, f"sharpness click snaps to 60 (target={target})")
    res = set_value(VCP_SHARPNESS, orig["sharpness"])
    check(res is not None and res.ok and res.actual == orig["sharpness"], "sharpness restore")

    before = len(results)
    target = click_slider_ratio(page._sliders[VCP_CONTRAST].slider, 0.0)
    res = wait_new_result(before)
    check(target == 25 and res is not None and res.ok and res.actual == 25, f"contrast click clamps at 25 (target={target})")
    res = set_value(VCP_CONTRAST, orig["contrast"])
    check(res is not None and res.ok and res.actual == orig["contrast"], "contrast restore")

    # 让 Toast 出现并截图：发送一个会被吸附的非法请求 55 -> 60（控制器先吸附为 60，不触发 warning）
    win.navigate("overview")
    QTest.qWait(250)

    # ---------------- 2. 色彩页：预设点击、RGB 增益
    print("TEST color preset + RGB gain")
    win.navigate("color")
    QTest.qWait(250)
    color_page = win._pages["color"]
    color_page._select_preset("warm")
    check(wait_until(lambda: win._state.preset_id == "warm", 6.0), "preset warm selected")
    QTest.qWait(200)
    check(color_page._cards["warm"].is_selected(), "warm card selected")
    check("暖色" in color_page._active_chip.text(), "active chip shows 暖色")
    win.grab().save(str(outdir / "ui_color_warm_toast.png"))

    color_page._select_preset("standard")
    check(wait_until(lambda: win._state.preset_id == "standard" and color_page._pending_preset is None, 6.0), "preset standard restored via UI")

    ch = color_page._channels[0x16]
    before = len(results)
    target = click_slider_ratio(ch.slider, 0.5)
    res = wait_new_result(before)
    check(res is not None and res.ok and res.actual == target, f"red gain click commits {target}")
    check(wait_state(gain_red=target, preset_id="custom"), "gain change auto-switches preset to custom")
    QTest.qWait(250)
    check(color_page._cards["custom"].is_selected(), "custom card selected after gain change")
    check(color_page._pending_preset is None, "no pending preset blocks further clicks")
    win.grab().save(str(outdir / "ui_color_custom.png"))
    res = set_value(0x16, orig["gain_red"])
    check(res is not None and res.ok and res.actual == orig["gain_red"], "red gain restore")
    res = set_preset("standard")
    check(res is not None and res.ok, "preset back to standard")

    # ---------------- 3. 场景页：应用内置场景、保存/删除自定义场景
    print("TEST scenes")
    win.navigate("scenes")
    QTest.qWait(250)
    scenes_page = win._pages["scenes"]
    office_card = scenes_page._builtin_cards["office"]
    apply_btn = find_button(office_card, "应用")
    check(apply_btn is not None, "office apply button exists")
    before = len(results)
    QTest.mouseClick(apply_btn, Qt.MouseButton.LeftButton)
    res = wait_new_result(before, 16.0)
    check(res is not None and res.kind == "scene" and res.ok, f"office scene applied (res={res})")
    check(wait_state(brightness=59, contrast=59, sharpness=50, preset_id="standard"), "state matches office scene")
    QTest.qWait(250)
    check(bool(office_card.property("matched")), "office card marked as matched")
    check(not scenes_page._applying and office_card.isEnabled(), "scene cards re-enabled")

    # 恢复初始画面参数
    check((set_value(VCP_BRIGHTNESS, orig["brightness"]) or WriteResult("x", False)).ok, "restore brightness after scene")
    check((set_value(VCP_CONTRAST, orig["contrast"]) or WriteResult("x", False)).ok, "restore contrast after scene")
    check((set_value(VCP_SHARPNESS, orig["sharpness"]) or WriteResult("x", False)).ok, "restore sharpness after scene")

    # 保存自定义场景（替换弹窗，避免阻塞）
    original_save_dialog = scenes_mod.SaveSceneDialog
    scenes_mod.SaveSceneDialog = FakeSaveDialog
    try:
        QTest.mouseClick(scenes_page._save_btn, Qt.MouseButton.LeftButton)
        app.processEvents()
        QTest.qWait(250)
        check(len(scenes_page._custom) == 1 and scenes_page._custom[0].name == "写代码", "custom scene saved")
        stored = store.get("custom_scenes", [])
        check(isinstance(stored, list) and len(stored) == 1 and stored[0]["name"] == "写代码", "custom scene persisted to store")
        win.grab().save(str(outdir / "ui_scenes_custom.png"))

        custom_card = next((c for c in scenes_page._cards if isinstance(c, SceneCard) and not c.scene.builtin), None)
        check(custom_card is not None, "custom scene card rendered")
        original_confirm = base_mod.ConfirmDialog
        base_mod.ConfirmDialog = FakeConfirmAccepted
        try:
            delete_btn = find_button(custom_card, "删除")
            check(delete_btn is not None, "custom scene delete button exists")
            QTest.mouseClick(delete_btn, Qt.MouseButton.LeftButton)
            app.processEvents()
            QTest.qWait(250)
        finally:
            base_mod.ConfirmDialog = original_confirm
        check(len(scenes_page._custom) == 0, "custom scene deleted")
        check(store.get("custom_scenes", []) == [], "custom scene removed from store")
    finally:
        scenes_mod.SaveSceneDialog = original_save_dialog

    # ---------------- 4. 输入与系统页：OSD 语言、取消输入切换
    print("TEST system page")
    win.navigate("system")
    QTest.qWait(250)
    sys_page = win._pages["system"]
    before = len(results)
    sys_page._language_select._choose(0x02)
    res = wait_new_result(before)
    check(res is not None and res.ok and res.kind == "language", "language switch result ok")
    check(wait_state(language=0x02), "state language English")
    QTest.qWait(200)
    check(sys_page._language_select.text() == "English", "select shows English")
    win.grab().save(str(outdir / "ui_system_toast.png"))
    before = len(results)
    sys_page._language_select._choose(0x0D)
    res = wait_new_result(before)
    check(res is not None and res.ok and res.kind == "language", "language restore result ok")
    check(wait_state(language=0x0D), "state language Chinese")
    check(sys_page._language_select.text() == "简体中文", "select shows 简体中文")

    # 点击当前输入：只提示，不写入
    before = len(results)
    QTest.mouseClick(sys_page._tiles[0x11], Qt.MouseButton.LeftButton)
    QTest.qWait(300)
    check(len(results) == before, "clicking active input does not write")

    # 点击非当前输入但取消确认：不写入
    original_confirm = base_mod.ConfirmDialog
    base_mod.ConfirmDialog = FakeConfirmRejected
    try:
        QTest.mouseClick(sys_page._tiles[0x0F], Qt.MouseButton.LeftButton)
        QTest.qWait(300)
    finally:
        base_mod.ConfirmDialog = original_confirm
    check(len(results) == before, "cancelled input switch does not write")

    # ---------------- 5. 重新扫描（F5）
    print("TEST rescan")
    old_pages = win._pages
    before_connected = connected_count["n"]
    win._rescan()
    check(wait_until(lambda: connected_count["n"] > before_connected, 10.0), "rescan reconnects")
    QTest.qWait(300)
    check(win._pages is not old_pages and "overview" in win._pages, "pages rebuilt after rescan")
    check(wait_state(brightness=orig["brightness"], contrast=orig["contrast"], sharpness=orig["sharpness"], preset_id="standard", language=0x0D), "state restored after rescan")
    win.grab().save(str(outdir / "ui_overview_after_rescan.png"))

    # ---------------- 6. 弹窗与错误页截图
    print("TEST dialogs + error view")
    dlg = ConfirmDialog(
        win,
        "切换输入源",
        "确定要把显示器切换到 DisplayPort 吗？",
        "切换后，画面会改由目标接口输出。如果该接口没有信号，屏幕可能黑屏，需要使用显示器背后的摇杆把 Input Source 切回当前接口。",
        "切换到 DisplayPort",
        "取消",
        icon_name="input",
        accent="#F4B65E",
    )
    dlg.show()
    QTest.qWait(200)
    dlg.grab().save(str(outdir / "ui_dialog_confirm.png"))
    dlg.reject()
    QTest.qWait(100)

    save_dlg = SaveSceneDialog(win, "自定义场景 1", {"brightness": 59, "contrast": 59, "sharpness": 50}, win._info, "standard")
    save_dlg.show()
    QTest.qWait(200)
    save_dlg.grab().save(str(outdir / "ui_dialog_save_scene.png"))
    save_dlg.reject()
    QTest.qWait(100)

    error_view = ErrorView()
    error_view.resize(1000, 760)
    error_view.set_message("显示器未返回可用的 DDC/CI 能力信息。请确认 OSD → 其他 → DDC/CI 处于开启状态，然后重试；如果经过扩展坞或转接器，请尝试直连。")
    error_view.show()
    QTest.qWait(250)
    error_view.grab().save(str(outdir / "ui_error_view.png"))
    error_view.close()

    # ---------------- 收尾：确保回到初始状态
    print("RESTORE final state")
    final = win._state
    if final.gain_red != orig["gain_red"]:
        set_value(0x16, orig["gain_red"])
    if final.gain_green != orig["gain_green"]:
        set_value(0x18, orig["gain_green"])
    if final.gain_blue != orig["gain_blue"]:
        set_value(0x1A, orig["gain_blue"])
    if final.brightness != orig["brightness"]:
        set_value(VCP_BRIGHTNESS, orig["brightness"])
    if final.contrast != orig["contrast"]:
        set_value(VCP_CONTRAST, orig["contrast"])
    if final.sharpness != orig["sharpness"]:
        set_value(VCP_SHARPNESS, orig["sharpness"])
    if final.preset_id != orig["preset"]:
        set_preset(orig["preset"])
    if final.language != orig["language"]:
        set_language(orig["language"])
    QTest.qWait(300)
    final = win._state
    print("FINAL", final.brightness, final.contrast, final.sharpness, final.gain_red, final.gain_green, final.gain_blue, final.preset_id, final.input_code, final.language)
    restored = (
        final.brightness == orig["brightness"]
        and final.contrast == orig["contrast"]
        and final.sharpness == orig["sharpness"]
        and final.gain_red == orig["gain_red"]
        and final.gain_green == orig["gain_green"]
        and final.gain_blue == orig["gain_blue"]
        and final.preset_id == orig["preset"]
        and final.language == orig["language"]
        and final.input_code == initial.input_code
    )
    check(restored, "monitor state restored to original")
    print("RESULT", "ALL PASS" if not failures else f"FAILURES: {failures}")
    win._allow_close = True
    win.close()
    app.quit()


win.controller.write_finished.connect(lambda r: results.append(r))
win.controller.connected.connect(lambda info, state: (connected_count.__setitem__("n", connected_count["n"] + 1), QTimer.singleShot(500, run_tests) if connected_count["n"] == 1 else None))
QTimer.singleShot(120000, lambda: (print("TIMEOUT"), failures.append("global timeout"), win._allow_close, win.close(), app.quit()))
app.exec()
sys.exit(0 if not failures else 1)
