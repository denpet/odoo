from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged("post_install", "-at_install")
class TestRoomCharge(TestPoSCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref("hotel.group_hotel_manager") | cls.env.ref("sales_team.group_sale_manager")
        cls.config = cls.basic_config
        cls.clearing = cls.env["account.account"].create({
            "name": "Guest Ledger (Room Charges)", "code": "101499", "account_type": "asset_current",
            "reconcile": True,
        })
        journal = cls.env["account.journal"].create({"name": "Room Charges", "code": "ROOMT", "type": "bank"})
        cls.room_pm = cls.env["pos.payment.method"].create({
            "name": "Charge to Room", "journal_id": journal.id, "outstanding_account_id": cls.clearing.id,
            "is_room_charge": True,
        })
        cls.config.payment_method_ids = [(4, cls.room_pm.id)]
        cls.vat_account = cls.tax_received_account
        cls.vat = cls.env["account.tax"].create({
            "name": "VAT 12%", "amount": 12, "amount_type": "percent", "type_tax_use": "sale",
            "invoice_repartition_line_ids": [
                (0, 0, {"repartition_type": "base"}),
                (0, 0, {"repartition_type": "tax", "account_id": cls.vat_account.id}),
            ],
            "refund_repartition_line_ids": [
                (0, 0, {"repartition_type": "base"}),
                (0, 0, {"repartition_type": "tax", "account_id": cls.vat_account.id}),
            ],
        })
        cls.beer = cls.create_product("Beer", cls.categ_basic, 100.0, tax_ids=cls.vat.ids)
        now = fields.Datetime.now()
        cls.folio = cls.env["hotel.folio"].create({
            "partner_id": cls.customer.id,
            "checkin_date": now - timedelta(hours=2),
            "checkout_date": now + timedelta(days=1),
        })

    def _order(self, qty, payments, folio=None):
        folio = folio or self.folio
        total = 112.0 * qty
        return self.create_ui_order_data(
            [(self.beer, qty)],
            pos_order_ui_args={"room_charge_folio_ref": folio.id, "room_charge_label": "Room X"},
            payments=payments if payments is not None else [(self.room_pm, total)],
        )

    def _balance(self, account):
        lines = self.env["account.move.line"].search([("account_id", "=", account.id), ("parent_state", "=", "posted")])
        return sum(lines.mapped("balance"))

    def test_charge_to_room_full_cycle(self):
        income = self.beer._get_product_accounts()["income"]
        vat_account = self.vat_account
        self.open_new_session()
        self.env["pos.order"].sync_from_ui([self._order(2, None)])
        order = self.pos_session.order_ids
        self.assertEqual(order.hotel_folio_id, self.folio)
        self.assertEqual(order.partner_id, self.customer)
        self.assertTrue(order.room_charge_vat_on_folio)

        header, line = self.folio.service_line_ids
        self.assertEqual(header.display_type, "line_section")
        self.assertEqual(header.name, f"Ticket {order.pos_reference}")
        self.assertEqual(self.folio.order_id.order_line, header.service_line_id | line.service_line_id)
        self.assertEqual(line.pos_order_id, order)
        self.assertEqual(line.product_id, self.beer)
        self.assertEqual(line.product_uom_qty, 2)
        self.assertAlmostEqual(line.price_unit, 100.0)
        self.assertEqual(line.tax_ids, self.vat)
        self.assertAlmostEqual(line.price_total, 224.0)
        self.assertIn("Beer", line.name)
        self.assertNotIn(order.pos_reference, line.name)

        # The POS books nothing for a room charge: no revenue, no VAT, no payment
        income_before, vat_before = self._balance(income), self._balance(vat_account)
        self.pos_session.action_pos_session_validate()
        self.assertEqual(self.pos_session.state, "closed")
        self.assertFalse(self.pos_session.move_id)
        self.assertEqual(order.state, "done")
        self.assertAlmostEqual(self._balance(self.clearing), 0.0)
        self.assertAlmostEqual(self._balance(income), income_before)
        self.assertAlmostEqual(self._balance(vat_account), vat_before)

        # The folio invoice books revenue on the product's income account and the VAT
        self.folio.action_confirm()
        invoice = self.folio.order_id._create_invoices()
        invoice.action_post()
        self.assertAlmostEqual(invoice.amount_total, 224.0)
        self.assertAlmostEqual(invoice.amount_tax, 24.0)
        self.assertEqual(invoice.invoice_line_ids.account_id, income)
        self.assertEqual(invoice.invoice_line_ids.mapped("display_type"), ["line_section", "product"])
        self.assertAlmostEqual(self._balance(income), income_before - 200.0)
        self.assertAlmostEqual(self._balance(vat_account), vat_before - 24.0)

    def _check_not_delivered_twice(self):
        """Charge 2 beers, invoice the folio: no second delivery and no second cost entry."""
        self.open_new_session()
        self.env["pos.order"].sync_from_ui([self._order(2, None)])
        line = self.folio.service_line_ids.service_line_id.filtered("product_id")
        self.assertEqual(line.product_id, self.beer)
        self.folio.action_confirm()
        # A quantity change on a confirmed order is what makes Odoo deliver
        line.product_uom_qty = 3
        self.assertFalse(self.folio.order_id.picking_ids)
        self.assertFalse(line.move_ids)
        self.assertEqual(line.qty_delivered, 3)
        self.assertEqual(line.qty_to_invoice, 3)
        invoice = self.folio.order_id._create_invoices()
        invoice.action_post()
        self.assertFalse(invoice.line_ids.filtered(lambda l: l.display_type == "cogs"))
        self.assertAlmostEqual(invoice.amount_total, 336.0)

    def test_storable_not_delivered_twice(self):
        self.beer.write({"is_storable": True, "invoice_policy": "delivery", "standard_price": 40.0})
        self._check_not_delivered_twice()

    def test_real_time_valuation_cost_not_booked_twice(self):
        self.beer.categ_id = self.categ_anglo
        self.beer.write({"is_storable": True, "standard_price": 40.0})
        self.assertEqual(self.beer.valuation, "real_time")
        self._check_not_delivered_twice()

    def test_charge_on_confirmed_folio_not_delivered(self):
        self.beer.is_storable = True
        self.folio.action_confirm()
        self.open_new_session()
        self.env["pos.order"].sync_from_ui([self._order(1, None)])
        self.assertEqual(self.folio.service_line_ids.product_id, self.beer)
        self.assertFalse(self.folio.order_id.picking_ids)

    def test_later_invoice_only_shows_its_own_tickets(self):
        self.open_new_session()
        self.folio.action_confirm()
        self.env["pos.order"].sync_from_ui([self._order(1, None)])
        first = self.folio.order_id._create_invoices()
        first.action_post()
        self.env["pos.order"].sync_from_ui([self._order(2, None)])
        second = self.folio.order_id._create_invoices()
        headers = self.folio.service_line_ids.filtered("display_type")
        self.assertEqual(len(headers), 2)
        for invoice, header in zip([first, second], headers):
            sections = invoice.invoice_line_ids.filtered(lambda l: l.display_type == "line_section")
            self.assertEqual(sections.mapped("name"), [header.name])

    def test_session_books_only_other_orders(self):
        income = self.beer._get_product_accounts()["income"]
        income_before = self._balance(income)
        self.open_new_session()
        self.env["pos.order"].sync_from_ui([
            self._order(1, None),
            self._order(1, [(self.cash_pm1, 112.0)]),
        ])
        self.pos_session.action_pos_session_validate()
        self.assertEqual(self.pos_session.state, "closed")
        self.assertEqual(set(self.pos_session.order_ids.mapped("state")), {"done"})
        self.assertAlmostEqual(self._balance(income), income_before - 100.0)
        self.assertAlmostEqual(self._balance(self.clearing), 0.0)

    def test_mixed_payment_rejected(self):
        self.open_new_session()
        data = self._order(1, [(self.room_pm, 50.0), (self.cash_pm1, 62.0)])
        with self.assertRaises(UserError):
            self.env["pos.order"].sync_from_ui([data])

    def test_checked_out_folio_rejected(self):
        now = fields.Datetime.now()
        old = self.env["hotel.folio"].create({
            "partner_id": self.customer.id,
            "checkin_date": now - timedelta(days=3),
            "checkout_date": now - timedelta(days=1),
        })
        self.assertNotIn(old.id, [f["id"] for f in self.env["hotel.folio"].get_room_charge_folios()])
        self.open_new_session()
        with self.assertRaises(UserError):
            self.env["pos.order"].sync_from_ui([self._order(1, None, folio=old)])

    def test_refund_adds_negative_line(self):
        self.open_new_session()
        self.env["pos.order"].sync_from_ui([self._order(1, None)])
        refund = self._order(-1, [(self.room_pm, -112.0)])
        self.env["pos.order"].sync_from_ui([refund])
        self.assertAlmostEqual(sum(self.folio.service_line_ids.mapped("price_subtotal")), 0.0)

    def test_order_without_room_payment_ignores_folio(self):
        self.open_new_session()
        self.env["pos.order"].sync_from_ui([self._order(1, [(self.cash_pm1, 112.0)])])
        order = self.pos_session.order_ids
        self.assertFalse(order.hotel_folio_id)
        self.assertFalse(self.folio.service_line_ids)
