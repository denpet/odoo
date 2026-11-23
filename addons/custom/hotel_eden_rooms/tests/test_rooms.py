from odoo.tests import TransactionCase, tagged

from ..hooks import ROOMS, create_default_rooms


@tagged("post_install", "-at_install")
class TestEdenRooms(TransactionCase):
    def _room(self, sirvoy_name):
        return self.env["hotel.room"].search([("sirvoy_room_name", "=", sirvoy_name)])

    def test_rooms_created_on_install(self):
        self.assertEqual(len(ROOMS), 35)
        for name, sirvoy_name, type_name in ROOMS:
            room = self._room(sirvoy_name)
            self.assertEqual(len(room), 1, sirvoy_name)
            self.assertEqual(room.name, name)
            self.assertEqual(room.room_categ_id.name, type_name)
            self.assertEqual(room.categ_id, room.room_categ_id.product_categ_id)
        types = self.env["hotel.room.type"].search([("name", "in", ["Double", "Twin", "Suite", "Bed"])])
        self.assertEqual(len(types), 4)

    def test_rerun_creates_nothing(self):
        self.assertFalse(create_default_rooms(self.env))

    def test_sirvoy_webhook_finds_room(self):
        event = self.env["sirvoy.webhook.event"]
        self.assertEqual(event._find_room("Twin 05"), self._room("Twin 05"))
