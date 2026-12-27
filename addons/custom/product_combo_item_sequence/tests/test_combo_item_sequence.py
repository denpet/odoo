from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestComboItemSequence(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ham, cls.egg, cls.tuna = cls.env["product.product"].create(
            [{"name": name} for name in ("Ham", "Egg", "Tuna")]
        )
        cls.combo = cls.env["product.combo"].create({
            "name": "Toppings",
            "combo_item_ids": [
                Command.create({"product_id": product.id}) for product in (cls.ham, cls.egg, cls.tuna)
            ],
        })

    def _products(self, combo):
        combo.invalidate_recordset()
        return combo.combo_item_ids.product_id

    def test_default_order_is_creation_order(self):
        self.assertEqual(self._products(self.combo).ids, (self.ham | self.egg | self.tuna).ids)

    def test_reorder(self):
        ham, egg, tuna = self.combo.combo_item_ids
        self.combo.write({"combo_item_ids": [
            Command.update(tuna.id, {"sequence": 10}),
            Command.update(ham.id, {"sequence": 11}),
            Command.update(egg.id, {"sequence": 12}),
        ]})
        expected = (self.tuna + self.ham + self.egg).ids
        self.assertEqual(self._products(self.combo).ids, expected)
        self.assertEqual(self._products(self.combo.copy()).ids, expected)
