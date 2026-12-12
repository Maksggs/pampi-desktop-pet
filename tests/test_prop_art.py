import unittest

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter

from pampi.animation import SpriteBank, palette
from pampi.prop_art import ground_box, paint_prop, prop_box
from pampi.props import Kind, Props, Status


class PropArtTests(unittest.TestCase):
    def setUp(self):
        self.items = Props()
        self.pet = QRect(122, 39, 128, 128)
        self.floor = 162

    def position(self, pid, now):
        return prop_box(self.items.current(pid, "A"), self.pet, self.floor, now)

    def test_note_accelerates_without_jumping_back_or_duplicating(self):
        pid = self.items.add(Kind.NOTE, "A", 230, ttl=20_000, carry_for=1000)
        start = self.position(pid, 780)
        middle = self.position(pid, 830)
        self.assertLess(start.y(), middle.y())
        self.items.advance(830)
        self.assertTrue(self.items.request_note_placement(pid, "A", delay=110))
        self.assertEqual(self.position(pid, 830), middle)
        end = self.position(pid, 940)
        self.assertEqual(end, ground_box(Kind.NOTE, 230, self.floor))
        released, = self.items.advance(940)
        self.assertEqual((released.id, released.status), (pid, Status.ON_GROUND))
        self.assertEqual(self.position(pid, 940), end)
        self.assertFalse(self.items.advance(980))

    def test_toy_starts_at_mouth_and_ends_on_floor_using_same_id(self):
        pid = self.items.add(Kind.TOY, "A", 230, ttl=5000)
        self.assertTrue(self.items.pickup_toy(pid, "A"))
        mouth = self.position(pid, 0)
        self.assertAlmostEqual(mouth.center().x(), 163, delta=1)
        self.assertTrue(self.items.offer_toy(pid, "A", 240, delay=220))
        self.assertEqual(self.position(pid, 0), mouth)
        self.assertGreater(self.position(pid, 110).y(), mouth.y())
        before = self.position(pid, 220)
        self.assertEqual(self.items.advance(220)[0].id, pid)
        self.assertEqual(self.position(pid, 220), before)
        self.assertEqual(before.bottom(), self.floor)

    def test_icons_render_only_reference_palette_rgb(self):
        approved = {color & 0xFFFFFF for color in palette(SpriteBank.load().reference)}
        for kind in Kind:
            with self.subTest(kind=kind):
                pid = self.items.add(kind, "A", 80, ttl=2400)
                item = self.items.current(pid, "A")
                surface = QImage(100, 180, QImage.Format.Format_ARGB32)
                surface.fill(0)
                with QPainter(surface) as painter:
                    paint_prop(painter, item, self.position(pid, 0), 0)
                drawn = {color & 0xFFFFFF for color in surface.bits().cast("I") if color >> 24}
                self.assertGreaterEqual(len(drawn), 1 if kind is Kind.FOOTPRINT else 2)
                self.assertLessEqual(drawn, approved)

    def test_removed_note_picture_is_stationary_then_rises_and_fades(self):
        from pampi.prop_art import retrieve_note_box

        pid = self.items.add(Kind.NOTE, "A", 230, ttl=20_000)
        item = self.items.current(pid, "A")
        ground = ground_box(item.kind, item.x, self.floor)
        self.assertEqual(retrieve_note_box(item, self.pet, self.floor, 0), (ground, 1.0))
        self.assertEqual(retrieve_note_box(item, self.pet, self.floor, 260), (ground, 1.0))
        halfway, alpha = retrieve_note_box(item, self.pet, self.floor, 325)
        self.assertLess(halfway.y(), ground.y())
        self.assertEqual(alpha, 1.0)
        end, alpha = retrieve_note_box(item, self.pet, self.floor, 519)
        self.assertLess(end.y(), halfway.y())
        self.assertLess(alpha, 0.02)
