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

    def test_no_assumption_about_compositor(self):
        for qpa in ("wayland", "xcb", "windows", "cocoa", "offscreen"):
            self.assertFalse(window_mode(qpa).overlay)
        self.assertFalse(window_mode("wayland", probe=True).overlay)
        self.assertTrue(window_mode("xcb", probe=True).overlay)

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


if __name__ == "__main__":
    unittest.main()
