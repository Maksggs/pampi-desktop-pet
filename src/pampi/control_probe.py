"""One-shot UI check for the packaged app, with no synthetic system input."""
from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer
from PySide6.QtWidgets import QMenu, QPushButton

from .settings import Preferences


def check_controls(ctrl, verify_render):
    def require(ok, message):
        if not ok:
            raise RuntimeError(message)

    def verify_visible(operation):
        elapsed = QElapsedTimer()
        elapsed.start()
        loop = QEventLoop()
        while elapsed.elapsed() < 1500:
            handle = ctrl.window.windowHandle()
            if handle is not None and handle.isExposed():
                break
            QTimer.singleShot(20, loop.quit)
            loop.exec()
        image = ctrl.window.grab().toImage()
        require(ctrl.window.isVisible() and verify_render(ctrl.window, image) == 0,
                f"{operation}: pet window wasn't shown or didn't render")

    def main_action(menu, label):
        return next(action for action in menu.actions() if action.text() == label)

    def size_actions(menu):
        return next(submenu for submenu in menu.findChildren(QMenu) if submenu.title() == "Размер")

    require(not ctrl.prefs_path.exists(), "Initial window unexpectedly wrote preferences")
    verify_visible("startup")
    menu = ctrl.build_context_menu()
    size_menu = size_actions(menu)
    require(main_action(size_menu, "192 px").isChecked(), "Default size wasn't selected")
    main_action(size_menu, "128 px").trigger()
    require((ctrl.window.width(), ctrl.window.height()) == (128, 128),
            "Size action didn't resize the window")
    require(Preferences.load(ctrl.prefs_path).size == 128, "Size wasn't saved")
    verify_visible("resize")
    checked_menu = ctrl.build_context_menu()
    require(main_action(size_actions(checked_menu), "128 px").isChecked(),
            "Rebuilt menu didn't reflect the saved size")
    checked_menu.deleteLater()

    main_action(menu, "Скрыть").trigger()
    ctrl.app.processEvents()
    require(not ctrl.window.isVisible(), "Hide action left the pet visible")
    if ctrl.tray_menu is None:
        require(ctrl.control.isVisible(), "Hidden pet has no fallback control")
        button = next(item for item in ctrl.control.findChildren(QPushButton)
                      if item.text() == "Показать Пампи")
        button.click()
        route = "fallback"
    else:
        require(not ctrl.control.isVisible(), "Unexpected fallback control alongside tray")
        main_action(ctrl.tray_menu, "Показать Пампи").trigger()
        route = "tray-menu"
    verify_visible("restore")
    require(not ctrl.control.isVisible() and ctrl.window.width() == 128,
            "Restore didn't retain the size or dismiss the control dialog")
    menu.deleteLater()
    return {"controls": True, "size": 128, "restored_from": route}
