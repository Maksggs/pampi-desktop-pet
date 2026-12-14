import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pampi.platforms import window_mode
from pampi.ui_qt import PetWindow, input_region


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_mask_does_not_cover_transparent_or_subthreshold_pixel(self):
        image = QImage(4, 3, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        image.setPixelColor(2, 1, QColor(250, 150, 100, 255))
        image.setPixelColor(1, 1, QColor(250, 150, 100, 23))
        mask = input_region(image)
        self.assertTrue(mask.contains(QPoint(2, 1)))
        self.assertFalse(mask.contains(QPoint(1, 1)))
        self.assertFalse(mask.contains(QPoint(3, 1)))

    def test_mask_preserves_alpha_threshold_across_image_formats(self):
        image = QImage(7, 3, QImage.Format.Format_ARGB32)
        values = (0, 1, 23, 24, 25, 127, 255)
        for y in range(image.height()):
            for x in range(image.width()):
                image.setPixelColor(x, y, QColor(53, 117, 204, values[(x + y) % len(values)]))
        for fmt in (QImage.Format.Format_ARGB32, QImage.Format.Format_ARGB32_Premultiplied,
                    QImage.Format.Format_RGBA8888, QImage.Format.Format_RGB888,
                    QImage.Format.Format_Alpha8, QImage.Format.Format_Indexed8):
            sample = image.convertToFormat(fmt)
            for threshold in (1, 24, 128, 255):
                with self.subTest(format=fmt, threshold=threshold):
                    mask = input_region(sample, threshold)
                    for y in range(sample.height()):
                        for x in range(sample.width()):
                            self.assertEqual(mask.contains(QPoint(x, y)),
                                             sample.pixelColor(x, y).alpha() >= threshold)
        self.assertTrue(input_region(QImage()).isEmpty())

    def test_transparent_repaint_erases_old_sprite_pixels(self):
        from PySide6.QtGui import QPainter

        first = QImage(32, 32, QImage.Format.Format_ARGB32)
        first.fill(Qt.GlobalColor.transparent)
        first.setPixelColor(5, 6, QColor(53, 117, 204, 255))
        next_frame = QImage(first.size(), first.format())
        next_frame.fill(Qt.GlobalColor.transparent)
        next_frame.setPixelColor(8, 9, QColor(204, 117, 53, 128))
        target = QImage(first.size(), first.format())
        target.fill(Qt.GlobalColor.transparent)
        win = PetWindow(first, window_mode("wayland", silhouette=True), 32)
        self.addCleanup(win.close)
        with QPainter(target) as painter:
            win.paint_frame(painter)
        self.assertEqual(target.pixelColor(5, 6).alpha(), 255)
        win.set_sprite(next_frame)
        with QPainter(target) as painter:
            win.paint_frame(painter)
        self.assertEqual(target.pixelColor(5, 6).alpha(), 0)
        self.assertEqual(target.pixelColor(8, 9).alpha(), 128)
        self.assertFalse(win.input_mask.contains(QPoint(5, 6)))
        self.assertTrue(win.input_mask.contains(QPoint(8, 9)))

    def test_no_assumption_about_compositor(self):
        for qpa in ("wayland", "xcb", "windows", "cocoa", "offscreen"):
            self.assertFalse(window_mode(qpa).overlay)
        self.assertFalse(window_mode("wayland", probe=True).overlay)
        self.assertTrue(window_mode("xcb", probe=True).overlay)

    def test_opt_in_wayland_silhouette_is_not_a_global_overlay(self):
        for qpa in ("wayland", "wayland-egl"):
            mode = window_mode(qpa, silhouette=True)
            self.assertTrue(mode.silhouette)
            self.assertTrue(mode.transparent)
            self.assertFalse(mode.overlay)
            self.assertFalse(window_mode(qpa).transparent)
        self.assertFalse(window_mode("xcb", silhouette=True).transparent)

    def test_silhouette_mask_tracks_visible_pixels_and_size(self):
        image = QImage(64, 64, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        image.setPixelColor(20, 20, QColor("pink"))
        window = PetWindow(image, window_mode("wayland", silhouette=True), 64)
        self.addCleanup(window.close)
        self.assertTrue(window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertFalse(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        window.show()
        self.assertTrue(window.mask().isEmpty(), "silhouette must not clip QWidget painting")
        self.assertEqual(window.windowHandle().mask(), window.input_mask)
        self.assertTrue(window.input_mask.contains(QPoint(20, 20)))
        self.assertFalse(window.input_mask.contains(QPoint(0, 0)))
        window.setFixedSize(128, 128)
        window.set_sprite(image)
        self.assertTrue(window.input_mask.contains(QPoint(40, 40)))
        self.assertFalse(window.input_mask.contains(QPoint(20, 20)))

    def test_silhouette_drag_is_body_only_and_requests_one_system_move(self):
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent

        image = QImage(64, 64, QImage.Format.Format_ARGB32)
        image.fill(QColor("pink"))
        moves, clicks = [], []

        class SpyWindow(PetWindow):
            def _start_system_move(self):
                moves.append(True)
                return False  # A declined request must not be retried.

        window = SpyWindow(image, window_mode("wayland", silhouette=True), 64)
        self.addCleanup(window.close)
        window.clicked.connect(clicks.append)
        window.show()

        def event(kind, x, y):
            pos = QPoint(x, y)
            button = Qt.MouseButton.NoButton if kind is QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
            buttons = Qt.MouseButton.NoButton if kind is QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
            self.app.sendEvent(window, QMouseEvent(kind, QPointF(pos), QPointF(window.mapToGlobal(pos)),
                                                 button, buttons, Qt.KeyboardModifier.NoModifier))

        press, move, release = QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease
        event(press, 20, 45)
        event(move, 28, 45)
        self.assertEqual(moves, [])
        event(move, 29, 45)
        event(move, 33, 45)
        event(release, 33, 45)
        self.assertEqual(moves, [True])
        self.assertEqual(clicks, [])

        event(press, 20, 20)
        event(release, 20, 20)
        event(press, 45, 50)
        event(release, 45, 50)
        self.assertEqual(clicks, ["head", "tail"])
        event(press, 20, 45)
        self.app.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
        event(move, 31, 45)
        self.assertEqual(moves, [True])

    def test_click_a_visible_part_of_sprite_only(self):
        image = QImage(64, 64, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        image.setPixelColor(20, 20, QColor("pink"))
        window = PetWindow(image, window_mode("offscreen"), 64)
        clicks = []
        window.clicked.connect(clicks.append)
        window.show()
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
        self.assertEqual(clicks, ["head"])
        window.close()


    def test_hold_emits_one_start_and_end_and_no_click(self):
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent

        image = QImage(64, 64, QImage.Format.Format_ARGB32)
        image.fill(QColor("pink"))
        window = PetWindow(image, window_mode(self.app.platformName()), 64)
        self.addCleanup(window.close)
        window.show()
        events, ticks = [], [10]
        window._mouse_clock = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.clicked.connect(events.append)
        window.hold_started.connect(lambda: events.append("hold"))
        window.hold_ended.connect(lambda: events.append("release"))

        def local(event_type, x=20, y=20):
            pos = QPoint(x, y)
            event = QMouseEvent(event_type, QPointF(pos), QPointF(window.mapToGlobal(pos)),
                                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window, event)

        local(QEvent.Type.MouseButtonPress)
        ticks[0] = 309
        window._hold_timeout()
        self.assertEqual(events, [])
        ticks[0] = 310
        window._hold_timeout()
        self.assertEqual(events, ["hold"])
        local(QEvent.Type.MouseButtonRelease)
        self.assertEqual(events, ["hold", "release"])
        local(QEvent.Type.MouseButtonPress)
        local(QEvent.Type.MouseButtonRelease, 35, 20)
        self.assertEqual(events, ["hold", "release"])
        local(QEvent.Type.MouseButtonPress)
        self.app.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
        local(QEvent.Type.MouseButtonRelease)
        self.assertEqual(events, ["hold", "release"])


if __name__ == "__main__":
    unittest.main()
