"""桌面浮条版真实界面测试（会短暂修改并恢复显示器参数）。

覆盖：悬停停留展开/快速划过不展开/移开收起、固定与取消固定、三个滑条真实点击提交、预设与场景按钮、
展开面板与收起胶囊的显示器接口切换（确认弹窗、快捷按钮）、四个吸附边的几何定位、
拖动移动与自动吸附、设置持久化。运行：python tools/edge_interaction_test.py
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
os.environ["P2425D_NO_BRIDGE"] = "1"

from p2425d.app import _enable_dpi_awareness, _install_excepthook

_enable_dpi_awareness()
_install_excepthook()

from PySide6.QtCore import QEvent, QPoint, QPointF, QTimer, Qt
from PySide6.QtGui import QCursor, QGuiApplication, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from p2425d.capabilities import VCP_BRIGHTNESS, VCP_CONTRAST, VCP_SHARPNESS
from p2425d.color_filter import read_color_filter_state
from p2425d.controller import WriteResult
from p2425d.store import AppStore
from p2425d.ui import icons
from p2425d.ui.dialogs import ConfirmDialog
from p2425d.ui.edge_window import (
    CARD_W,
    PANEL_H,
    PILL_H,
    PILL_W,
    SHADOW_M,
    EdgeWindow,
    apply_edge_theme,
)

QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
app = QApplication(sys.argv)
app.setApplicationName("P2425D 桌面浮条测试")
app.setStyle("Fusion")
apply_edge_theme(app)
app.setWindowIcon(icons.app_icon())

store_path = Path(os.environ.get("TEMP", str(ROOT))) / "p2425d-edge-test-settings.json"
if store_path.exists():
    try:
        store_path.unlink()
    except OSError:
        pass
store = AppStore(store_path)
win = EdgeWindow(store=store, no_tray=True, auto_connect=False)
win.show()
results: list[WriteResult] = []
win.controller.write_finished.connect(results.append)
failures: list[str] = []


def check(cond: bool, label: str) -> None:
    print(("PASS " if cond else "FAIL ") + label, flush=True)
    if not cond:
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


def move_outside() -> None:
    # 把光标移到远离浮条的位置
    QCursor.setPos(40, 520)


def move_inside() -> None:
    if not win._expanded and win.pill.isVisible():
        # 收起胶囊中间区域现在是「滤镜」按钮，悬停展开要指向左侧亮度区域
        QCursor.setPos(win.pill._value.mapToGlobal(win.pill._value.rect().center()))
    else:
        QCursor.setPos(win.frameGeometry().center())


def card_rect(geom):
    """去掉窗口四周透明阴影边距后的可见卡片矩形。"""
    return geom.adjusted(SHADOW_M, SHADOW_M, -SHADOW_M, -SHADOW_M)


def click_slider_ratio(slider, ratio: float) -> int:
    margin = 10.0
    usable = max(1.0, slider.width() - 2 * margin)
    x = int(round(margin + ratio * usable))
    pos = QPoint(max(0, min(slider.width() - 1, x)), slider.height() // 2)
    QTest.mousePress(slider, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    QTest.mouseRelease(slider, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    app.processEvents()
    return slider.value()


def send_drag(widget, start_global: QPoint, end_global: QPoint, steps: int = 5) -> None:
    """向控件发送真实的鼠标按下/移动/松开事件（全局坐标）。"""
    start_local = widget.mapFromGlobal(start_global)
    press = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(start_local),
        QPointF(start_global),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(widget, press)
    app.processEvents()
    for i in range(1, steps + 1):
        g = QPoint(
            int(round(start_global.x() + (end_global.x() - start_global.x()) * i / steps)),
            int(round(start_global.y() + (end_global.y() - start_global.y()) * i / steps)),
        )
        local = widget.mapFromGlobal(g)
        move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(local),
            QPointF(g),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(widget, move)
        app.processEvents()
    local = widget.mapFromGlobal(end_global)
    release = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        QPointF(local),
        QPointF(end_global),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(widget, release)
    app.processEvents()


def run_tests() -> None:
    move_outside()
    before_connect = time.monotonic()
    win.controller.connect_monitor()
    check(wait_until(lambda: win._link_ok, 10.0), f"connected ({time.monotonic() - before_connect:.2f}s)")
    QTest.qWait(250)
    initial = win._state
    orig = dict(
        brightness=initial.brightness,
        contrast=initial.contrast,
        sharpness=initial.sharpness,
        preset=initial.preset_id,
    )
    print("INITIAL", orig, flush=True)

    screen = win._target_screen()
    avail = screen.availableGeometry()
    print("AVAIL", avail.getRect(), flush=True)

    # ---------------- 悬停展开 / 移开收起
    print("TEST hover expand + collapse")
    move_outside()
    QTest.qWait(250)
    check(not win._expanded, "starts collapsed")
    check(win.geometry().height() == PILL_H + 2 * SHADOW_M, "collapsed height")
    check(win.geometry().width() == PILL_W + 2 * SHADOW_M, "collapsed width compact")
    check(win._card.property("mode") == "pill", "collapsed capsule uses light translucent card mode")
    # 快速划过胶囊主体（约 200ms）不应展开
    move_inside()
    QTest.qWait(200)
    move_outside()
    QTest.qWait(650)
    check(not win._expanded, "quick pass-over does not expand pill")
    move_inside()
    check(wait_until(lambda: win._expanded and win._anim is None, 2.5), "hover expands")
    check(win.geometry().height() == PANEL_H + 2 * SHADOW_M, "expanded height")
    check(win.geometry().width() == CARD_W + 2 * SHADOW_M, "expanded width")
    check(win._card.property("mode") == "panel", "expanded panel uses dark card mode")
    check(abs(win.geometry().center().x() - avail.center().x()) <= 1, "top bar horizontally centered")
    check(card_rect(win.geometry()).top() == avail.top(), "top bar card flush with work-area top")
    check(win.geometry().top() == avail.top() - SHADOW_M, "shadow margin extends off-screen at top")
    QTest.qWait(2300)  # 等待之前 connect 的状态消息定时器不影响
    move_outside()
    check(wait_until(lambda: (not win._expanded) and win._anim is None, 3.0), "auto collapse after leaving")
    check(win._card.property("mode") == "pill", "auto-collapsed capsule restores light translucent card mode")

    # ---------------- 固定与取消固定
    print("TEST pin")
    move_inside()
    check(wait_until(lambda: win._expanded and win._anim is None, 2.5), "expand again for pin")
    QTest.qWait(120)
    QTest.mouseClick(win._pin_btn, Qt.MouseButton.LeftButton)
    check(win._pinned and store.get("edge_pinned") is True, "pin toggled on and persisted")
    move_outside()
    QTest.qWait(1000)
    check(win._expanded, "pinned stays expanded with cursor outside")
    move_inside()
    QTest.qWait(80)
    QTest.mouseClick(win._pin_btn, Qt.MouseButton.LeftButton)
    check(not win._pinned and store.get("edge_pinned") is False, "pin toggled off")
    move_outside()
    check(wait_until(lambda: (not win._expanded) and win._anim is None, 3.0), "collapses after unpin + leave")
    # 保持展开，方便后续点击控件（不固定，只把光标留在面板内）
    move_inside()
    check(wait_until(lambda: win._expanded and win._anim is None, 2.5), "expand for controls")
    QTest.qWait(150)

    # ---------------- 滑条
    print("TEST sliders")
    before = len(results)
    target = click_slider_ratio(win.brightness_slider.slider, 0.62)
    res = wait_new_result(before)
    check(res is not None and res.ok and res.actual == target, f"brightness click commits {target}")
    check(wait_until(lambda: win._state.brightness == target, 3.0), "state brightness updated")
    check(win.brightness_slider.value == target, "brightness slider shows readback")
    check(win.pill._value.text() == f"{target}%", f"collapsed pill follows brightness ({win.pill._value.text()!r})")
    res = set_value(VCP_BRIGHTNESS, orig["brightness"])
    check(res is not None and res.ok and res.actual == orig["brightness"], "brightness restore")

    before = len(results)
    target = click_slider_ratio(win.contrast_slider.slider, 0.0)
    res = wait_new_result(before)
    check(target == 25 and res is not None and res.ok and res.actual == 25, f"contrast click clamps at 25 (target={target})")
    res = set_value(VCP_CONTRAST, orig["contrast"])
    check(res is not None and res.ok and res.actual == orig["contrast"], "contrast restore")

    before = len(results)
    target = click_slider_ratio(win.sharpness_slider.slider, 0.56)
    res = wait_new_result(before)
    check(target == 60 and res is not None and res.ok and res.actual == 60, f"sharpness click snaps to 60 (target={target})")
    res = set_value(VCP_SHARPNESS, orig["sharpness"])
    check(res is not None and res.ok and res.actual == orig["sharpness"], "sharpness restore")
    QTest.qWait(120)

    # ---------------- 预设
    print("TEST preset chips")
    move_inside()
    QTest.qWait(80)
    QTest.mouseClick(win._preset_chips["warm"], Qt.MouseButton.LeftButton)
    check(wait_until(lambda: win._state.preset_id == "warm" and win._pending_preset is None, 6.0), "warm preset applied")
    check(win._preset_chips["warm"].is_selected() and not win._preset_chips["standard"].is_selected(), "warm chip selected")
    check(win.pill.width() == PILL_W, "pill stays narrow (98 logical px) after preset change")
    check("预设已切换为「暖色」" in win._footer.text(), f"footer shows preset message: {win._footer.text()!r}")
    QTest.mouseClick(win._preset_chips["standard"], Qt.MouseButton.LeftButton)
    check(wait_until(lambda: win._state.preset_id == "standard" and win._pending_preset is None, 6.0), "standard preset restored")
    QTest.qWait(150)

    # ---------------- 场景
    print("TEST scene chips")
    # 先把亮度和对比度改到与日间办公（59 / 59）不同的值，确认场景确实整组写入
    res = set_value(VCP_BRIGHTNESS, 70)
    check(res is not None and res.ok, "pre-scene brightness write")
    res = set_value(VCP_CONTRAST, 60)
    check(res is not None and res.ok, "pre-scene contrast write")
    QTest.qWait(120)
    move_inside()
    QTest.mouseClick(win._scene_chips["office"], Qt.MouseButton.LeftButton)
    check(wait_until(lambda: len(results) > 0 and results[-1].kind == "scene", 15.0), "office scene result")
    res = results[-1]
    check(res.ok and win._state.brightness == 59 and win._state.contrast == 59 and win._state.sharpness == 50 and win._state.preset_id == "standard", "office scene applied (59 / 59 / 50 / standard)")
    check(wait_until(lambda: win._scene_chips["office"].is_selected() and win._scene_chips["office"].isEnabled(), 3.0), "office chip marked matched and re-enabled")
    check("已应用「日间办公」" in win._footer.text(), f"footer shows scene message: {win._footer.text()!r}")
    set_value(VCP_BRIGHTNESS, orig["brightness"])
    set_value(VCP_CONTRAST, orig["contrast"])
    check(wait_until(lambda: win._state.brightness == orig["brightness"] and win._state.contrast == orig["contrast"], 3.0), "restored after scene")
    QTest.qWait(150)
    move_inside()

    # ---------------- 显示器接口切换
    print("TEST input source chips")
    move_inside()
    QTest.qWait(100)
    inputs = list(win._info.inputs)
    input_codes = [opt.code for opt in inputs]
    active_code = win._state.input_code
    inactive_code = next(c for c in input_codes if c != active_code)
    active_label = next(opt.label for opt in inputs if opt.code == active_code)
    inactive_label = next(opt.label for opt in inputs if opt.code == inactive_code)
    check(win._input_section.isVisible() and set(win._input_chips) == set(input_codes), f"input section visible with chips {sorted(win._input_chips)}")
    check(win._input_chips[active_code].is_selected() and not win._input_chips[inactive_code].is_selected(), f"current input {active_label} marked selected")
    before = len(results)
    QTest.mouseClick(win._input_chips[active_code], Qt.MouseButton.LeftButton)
    QTest.qWait(80)
    check(len(results) == before, "clicking active input does not write")
    check(win._state.input_code == active_code and win._pending_input is None, "active input click keeps state")
    check(f"当前已经使用 {active_label}" in win._footer.text(), f"footer says already using active input: {win._footer.text()!r}")

    def close_modal(accept: bool) -> None:
        dlg = QApplication.activeModalWidget()
        if isinstance(dlg, ConfirmDialog):
            if accept:
                dlg.accept()
            else:
                dlg.reject()

    # 取消切换：不写入、不改变当前接口
    QTimer.singleShot(220, lambda: close_modal(False))
    QTest.mouseClick(win._input_chips[inactive_code], Qt.MouseButton.LeftButton)
    QTest.qWait(120)
    check(len(results) == before and win._pending_input is None, "cancelled input switch does not write")
    check(not win._menu_open, "modal flag cleared after input confirm")
    check(win._input_chips[active_code].is_selected() and not win._input_chips[inactive_code].is_selected(), "selection unchanged after cancel")

    # 接受切换（用桩替换 controller.set_input，避免真机切到无信号的接口）
    calls: list[int] = []
    real_set_input = win.controller.set_input
    win.controller.set_input = lambda code: calls.append(code)
    try:
        QTimer.singleShot(220, lambda: close_modal(True))
        QTest.mouseClick(win._input_chips[inactive_code], Qt.MouseButton.LeftButton)
        QTest.qWait(120)
        check(calls == [inactive_code], f"accepted input switch calls controller.set_input({inactive_code}) -> {calls}")
        check(win._pending_input == inactive_code, "pending input tracked")
        check(win._input_chips[inactive_code].is_selected() and not win._input_chips[active_code].is_selected(), "target input chip marked while switching")
        check(f"正在切换到「{inactive_label}」" in win._footer.text(), f"footer shows switching message: {win._footer.text()!r}")
        fake_result = WriteResult(kind="input", ok=True, input_code=inactive_code, actual=inactive_code, target_label=inactive_label)
        win._on_write_finished(fake_result)
        QTest.qWait(80)
        check(win._pending_input is None, "pending input cleared after result")
        check(win._input_chips[active_code].is_selected() and not win._input_chips[inactive_code].is_selected(), "selection reverts to actual readback input after fake finish")
        check(f"已切换到「{inactive_label}」" in win._footer.text(), f"footer shows input result: {win._footer.text()!r}")
    finally:
        win.controller.set_input = real_set_input
    QTest.qWait(120)
    move_inside()

    # ---------------- 收起胶囊上的接口快捷切换
    print("TEST collapsed pill quick input switch")
    win._set_pinned(False)
    move_outside()
    check(wait_until(lambda: (not win._expanded) and win._anim is None, 3.0), "collapse before quick input test")
    QTest.qWait(120)
    quick_btn = win.pill.input_btn
    filter_btn = win.pill.filter_btn
    check(quick_btn.isVisible() and quick_btn.text() == "HDMI", f"collapsed pill shows quick input badge ({quick_btn.text()!r})")
    check(filter_btn.isVisible() == read_color_filter_state().supported, "collapsed pill shows filter button when supported")
    check(win.pill.width() == PILL_W and win.pill._value.text() == f"{orig['brightness']}%", f"collapsed pill stays {PILL_W}px with brightness + filter + input badge ({win.pill._value.text()!r})")

    # 悬停在滤镜快捷按钮上不展开胶囊，并可直接切换系统颜色滤镜
    if filter_btn.isVisible():
        QCursor.setPos(filter_btn.mapToGlobal(filter_btn.rect().center()))
        QTest.qWait(700)
        check((not win._expanded) and win._cursor_over_quick_input(), "hovering pill filter button keeps pill collapsed")
        if filter_btn.isEnabled():
            cfp0 = read_color_filter_state()
            QTest.mouseClick(filter_btn, Qt.MouseButton.LeftButton)
            app.processEvents()
            cfp1 = read_color_filter_state()
            check(cfp1.active != cfp0.active and (not win._expanded), f"pill filter toggled {cfp0.active}->{cfp1.active} while collapsed")
            check(filter_btn.is_active() == cfp1.active, "pill filter button active state follows system")
            QTest.mouseClick(filter_btn, Qt.MouseButton.LeftButton)
            app.processEvents()
            cfp2 = read_color_filter_state()
            check(cfp2.active == cfp0.active and (not win._expanded), f"pill filter restored to {cfp2.active} while collapsed")
            check(filter_btn.is_active() == cfp2.active, "pill filter button state restored")
        else:
            print("SKIP pill filter click (hotkey disabled)", flush=True)
    QTest.qWait(120)

    # 悬停在快捷按钮上不展开胶囊
    QCursor.setPos(quick_btn.mapToGlobal(quick_btn.rect().center()))
    QTest.qWait(700)
    check((not win._expanded) and win._cursor_over_quick_input(), "hovering quick input badge keeps pill collapsed")

    # 取消快捷切换：保持收起、不写入
    before = len(results)
    QTimer.singleShot(220, lambda: close_modal(False))
    QTest.mouseClick(quick_btn, Qt.MouseButton.LeftButton)
    QTest.qWait(120)
    check((not win._expanded) and len(results) == before and win._pending_input is None, "quick input cancel stays collapsed and does not write")
    check(quick_btn.text() == "HDMI", "quick badge label unchanged after cancel")

    # 接受快捷切换（同样用桩替换 controller.set_input，避免真机切到无信号接口）
    quick_calls: list[int] = []
    win.controller.set_input = lambda code: quick_calls.append(code)
    try:
        QTimer.singleShot(220, lambda: close_modal(True))
        QTest.mouseClick(quick_btn, Qt.MouseButton.LeftButton)
        QTest.qWait(120)
        check((not win._expanded) and quick_calls == [inactive_code], f"quick input badge toggles to next input {inactive_code} -> {quick_calls}")
        check(win._pending_input == inactive_code, "quick input pending tracked")
        check(quick_btn.text() == "DP", f"quick badge shows pending target short label ({quick_btn.text()!r})")
        fake_result = WriteResult(kind="input", ok=True, input_code=inactive_code, actual=inactive_code, target_label=inactive_label)
        win._on_write_finished(fake_result)
        QTest.qWait(100)
        check(win._pending_input is None and quick_btn.text() == "HDMI", f"quick badge returns to actual input after finish ({quick_btn.text()!r})")
    finally:
        win.controller.set_input = real_set_input
    QTest.qWait(100)
    move_inside()
    check(wait_until(lambda: win._expanded and win._anim is None, 2.5), "expand from quick badge test")

    # ---------------- 系统颜色滤镜
    print("TEST system color filter toggle")
    cf0 = read_color_filter_state()
    if cf0.supported and cf0.hotkey_enabled:
        QTest.qWait(100)
        check(win._filter_btn.isEnabled(), "filter button enabled")
        check(win._filter_btn.isChecked() == cf0.active, "filter button reflects initial state")
        QTest.mouseClick(win._filter_btn, Qt.MouseButton.LeftButton)
        app.processEvents()
        cf1 = read_color_filter_state()
        check(cf1.active != cf0.active, f"filter toggled active {cf0.active}->{cf1.active}")
        check(win._filter_btn.isChecked() == cf1.active, "filter button checked follows actual state")
        expected_msg = "系统颜色滤镜已开启" if cf1.active else "系统颜色滤镜已关闭"
        check(expected_msg in win._footer.text(), f"filter footer ({win._footer.text()!r})")
        QTest.mouseClick(win._filter_btn, Qt.MouseButton.LeftButton)
        app.processEvents()
        cf2 = read_color_filter_state()
        check(cf2.active == cf0.active, f"filter restored to initial active={cf2.active}")
        check(win._filter_btn.isChecked() == cf2.active, "filter button checked restored")
    else:
        print("SKIP filter toggle (unsupported or hotkey disabled)", cf0)
        check(not win._filter_btn.isEnabled(), "filter button disabled when unsupported/hotkey off")
    QTest.qWait(120)
    move_inside()

    # ---------------- 吸附边几何
    print("TEST edge docking")
    win._set_pinned(True)
    QTest.qWait(80)
    for edge in ("bottom", "left", "right", "top"):
        win.set_edge(edge)
        app.processEvents()
        geom = win.geometry()
        card = card_rect(geom)
        if edge == "top":
            ok = card.top() == avail.top() and abs(geom.center().x() - avail.center().x()) <= 1
        elif edge == "bottom":
            ok = card.bottom() == avail.bottom() and abs(geom.center().x() - avail.center().x()) <= 1
        elif edge == "left":
            ok = card.left() == avail.left() and abs(geom.center().y() - avail.center().y()) <= 1
        else:
            ok = card.right() == avail.right() and abs(geom.center().y() - avail.center().y()) <= 1
        check(ok, f"edge {edge} card {card.getRect()} window {geom.getRect()} in avail {avail.getRect()}")
    check(store.get("edge_side") == "top", "edge side persisted as top")
    win._set_pinned(False)
    move_outside()
    wait_until(lambda: (not win._expanded) and win._anim is None, 3.0)

    # ---------------- 拖动移动位置 + 自动吸附到最近边缘
    print("TEST drag move + edge snap")
    move_outside()
    QTest.qWait(150)
    check((not win._expanded) and card_rect(win.geometry()).top() == avail.top(), "collapsed at top center before drag")

    # 1) 拖收起胶囊到顶部 25% 处
    start = win.pill.mapToGlobal(win.pill.rect().center())
    target = QPoint(int(round(avail.x() + avail.width() * 0.25)), avail.y() + 90)
    send_drag(win.pill, start, target)
    check(wait_until(lambda: win._anim is None, 2.5), "pill drop snap animation finished")
    geom = win.geometry()
    anchor = float(store.get("edge_anchor"))
    expect_cx = int(round(avail.x() + anchor * avail.width()))
    check(store.get("edge_side") == "top" and abs(anchor - 0.25) <= 0.02, f"pill dropped near top snaps top at 25% (anchor={anchor})")
    check(card_rect(geom).top() == avail.top() and abs(geom.center().x() - expect_cx) <= 2, f"pill card flush top at {card_rect(geom).getRect()} window {geom.getRect()} centerX={geom.center().x()} expect={expect_cx}")
    check((not win._expanded) and geom.width() == PILL_W + 2 * SHADOW_M and geom.height() == PILL_H + 2 * SHADOW_M, "pill stays compact at custom spot")

    # 2) 拖收起胶囊到左侧 35% 处
    start = win.pill.mapToGlobal(win.pill.rect().center())
    target = QPoint(avail.x() + 70, int(round(avail.y() + avail.height() * 0.35)))
    send_drag(win.pill, start, target)
    check(wait_until(lambda: win._anim is None, 2.5), "pill left snap animation finished")
    geom = win.geometry()
    anchor = float(store.get("edge_anchor"))
    expect_cy = int(round(avail.y() + anchor * avail.height()))
    check(store.get("edge_side") == "left" and abs(anchor - 0.35) <= 0.02, f"pill dropped near left snaps left at 35% (anchor={anchor})")
    check(card_rect(geom).left() == avail.left() and abs(geom.center().y() - expect_cy) <= 2, f"pill card flush left at {card_rect(geom).getRect()} window {geom.getRect()} centerY={geom.center().y()} expect={expect_cy}")

    # 3) 自定义锚点处悬停展开，锚点中心保持不变
    move_inside()
    check(wait_until(lambda: win._expanded and win._anim is None, 2.5), "hover expands at custom left anchor")
    geom = win.geometry()
    check(card_rect(geom).left() == avail.left() and geom.width() == CARD_W + 2 * SHADOW_M and geom.height() == PANEL_H + 2 * SHADOW_M, "expanded panel docked left flush at custom anchor")
    check(abs(geom.center().y() - expect_cy) <= 2, f"expanded panel keeps anchor center (centerY={geom.center().y()} expect={expect_cy})")
    move_outside()
    check(wait_until(lambda: (not win._expanded) and win._anim is None, 3.0), "auto collapse at custom left anchor")
    geom = win.geometry()
    check(abs(geom.center().y() - expect_cy) <= 2, f"collapsed pill returns to same anchor center (centerY={geom.center().y()})")

    # 4) 固定展开后拖顶栏到底部 70% 处
    move_inside()
    check(wait_until(lambda: win._expanded and win._anim is None, 2.5), "expand for header drag")
    QTest.qWait(100)
    win._set_pinned(True)
    QTest.qWait(80)
    start = win._header.mapToGlobal(win._header.rect().center())
    target = QPoint(int(round(avail.x() + avail.width() * 0.70)), avail.bottom() - 90)
    send_drag(win._header, start, target)
    check(wait_until(lambda: win._anim is None, 2.5), "header drop snap animation finished")
    geom = win.geometry()
    anchor = float(store.get("edge_anchor"))
    expect_cx = int(round(avail.x() + anchor * avail.width()))
    check(store.get("edge_side") == "bottom" and abs(anchor - 0.70) <= 0.02, f"header dropped near bottom snaps bottom at 70% (anchor={anchor})")
    check(card_rect(geom).bottom() == avail.bottom() and abs(geom.center().x() - expect_cx) <= 2, f"panel card flush bottom at {card_rect(geom).getRect()} window {geom.getRect()} centerX={geom.center().x()} expect={expect_cx}")
    check(win._expanded and win.geometry().height() == PANEL_H + 2 * SHADOW_M, "pinned panel stays expanded after drag")
    win._set_pinned(False)
    move_outside()
    check(wait_until(lambda: (not win._expanded) and win._anim is None, 3.0), "collapse at custom bottom anchor")
    geom = win.geometry()
    check(card_rect(geom).bottom() == avail.bottom() and geom.width() == PILL_W + 2 * SHADOW_M and geom.height() == PILL_H + 2 * SHADOW_M, f"pill compact and flush bottom at custom anchor {card_rect(geom).getRect()} window {geom.getRect()}")
    check(abs(geom.center().x() - expect_cx) <= 2, f"bottom pill center kept (centerX={geom.center().x()} expect={expect_cx})")

    # 5) 菜单项与“回到边缘中间”
    menu = QMenu()
    win._populate_menu(menu, include_visibility=True)
    texts = [a.text() for a in menu.actions()]
    check(all(t in texts for t in ("隐藏浮条", "固定展开", "吸附到屏幕边缘", "回到边缘中间", "移到鼠标所在屏幕", "重新连接显示器", "退出 P2425D 浮条")), f"context/tray menu items present: {texts}")
    check(any("颜色滤镜" in t for t in texts), f"color filter menu item present: {texts}")
    sub = next(a.menu() for a in menu.actions() if a.text() == "吸附到屏幕边缘")
    check([a.text() for a in sub.actions()] == ["屏幕顶部", "屏幕底部", "屏幕左侧", "屏幕右侧"], "edge submenu items present")
    win.set_edge("top")
    QTest.qWait(80)
    geom = win.geometry()
    check(store.get("edge_side") == "top" and abs(float(store.get("edge_anchor")) - 0.5) <= 1e-6, "set_edge resets anchor to center")
    check(card_rect(geom).top() == avail.top() and abs(geom.center().x() - avail.center().x()) <= 1, "recenter on top edge")
    menu.deleteLater()

    # ---------------- 收尾恢复
    final = win._state
    if final.brightness != orig["brightness"]:
        set_value(VCP_BRIGHTNESS, orig["brightness"])
    if final.contrast != orig["contrast"]:
        set_value(VCP_CONTRAST, orig["contrast"])
    if final.sharpness != orig["sharpness"]:
        set_value(VCP_SHARPNESS, orig["sharpness"])
    if final.preset_id != orig["preset"]:
        set_preset(orig["preset"])
    QTest.qWait(250)
    final = win._state
    restored = (
        final.brightness == orig["brightness"]
        and final.contrast == orig["contrast"]
        and final.sharpness == orig["sharpness"]
        and final.preset_id == orig["preset"]
    )
    print("FINAL", dict(brightness=final.brightness, contrast=final.contrast, sharpness=final.sharpness, preset=final.preset_id), flush=True)
    check(restored, "monitor state restored to original")
    print("RESULT", "ALL PASS" if not failures else f"FAILURES: {failures}", flush=True)


try:
    run_tests()
finally:
    win._closing = True
    win._allow_close = True
    try:
        win.close()
    except Exception:
        pass
    app.quit()
sys.exit(0 if not failures else 1)
