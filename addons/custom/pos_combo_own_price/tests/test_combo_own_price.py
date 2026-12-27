from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestComboOwnPrice(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pizza, cls.ham, cls.egg = cls.env["product.product"].create([
            {"name": "Pizza", "list_price": 295},
            {"name": "Ham", "list_price": 60},
            {"name": "Egg", "list_price": 30},
        ])
        cls.base, cls.toppings = cls.env["product.combo"].create([
            {"name": "Pizza", "combo_item_ids": [Command.create({"product_id": cls.pizza.id})]},
            {
                "name": "Toppings", "qty_free": 0, "qty_max": 99,
                "combo_item_ids": [
                    Command.create({"product_id": cls.ham.id}),
                    Command.create({"product_id": cls.egg.id}),
                ],
            },
        ])

    def _charged(self):
        return [self.toppings.base_price + item.extra_price for item in self.toppings.combo_item_ids]

    def test_standard_choice_unchanged(self):
        self.toppings.combo_item_ids[0].extra_price = 5
        self.ham.list_price = 70
        self.assertEqual(self.toppings.base_price, 30)
        self.assertEqual(self.toppings.combo_item_ids.mapped("extra_price"), [5, 0])

    def test_own_price_follows_product(self):
        self.toppings.charge_own_price = True
        self.assertEqual(self._charged(), [60, 30])
        self.ham.list_price = 70
        self.assertEqual(self._charged(), [70, 30])
        tuna = self.env["product.product"].create({"name": "Tuna", "list_price": 45})
        self.toppings.combo_item_ids = [Command.create({"product_id": tuna.id})]
        self.assertEqual(self._charged(), [70, 30, 45])

    def test_price_change_is_reloaded_by_pos(self):
        self.toppings.charge_own_price = True
        self.env.flush_all()
        item = self.toppings.combo_item_ids[0]
        self.env.cr.execute("UPDATE product_combo_item SET write_date = '2020-01-01' WHERE id = %s", [item.id])
        self.env.invalidate_all()
        self.ham.list_price = 70
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertGreater(item.write_date.year, 2020)

    def test_turn_off_keeps_charged_prices(self):
        self.toppings.charge_own_price = True
        self.toppings.charge_own_price = False
        self.assertEqual(self.toppings.base_price, 30)
        self.assertEqual(self._charged(), [60, 30])

    def test_form(self):
        self.toppings.qty_free = 1
        with Form(self.toppings) as form:
            form.charge_own_price = True
        self.assertEqual(self.toppings.qty_free, 0)
        self.assertEqual(self._charged(), [60, 30])

    def test_no_free_items(self):
        with self.assertRaises(ValidationError):
            self.toppings.write({"charge_own_price": True, "qty_free": 1})

    def test_combo_price_needs_included_item(self):
        self.toppings.charge_own_price = True
        vals = {"name": "Pizza Combo", "type": "combo", "list_price": 295}
        with self.assertRaises(ValidationError):
            self.env["product.template"].create({**vals, "combo_ids": self.toppings.ids})
        combo = self.env["product.template"].create({**vals, "combo_ids": (self.base | self.toppings).ids})
        with self.assertRaises(ValidationError):
            self.base.qty_free = 0
        self.assertTrue(combo)
