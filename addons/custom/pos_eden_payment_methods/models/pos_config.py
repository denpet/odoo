import logging

from odoo import Command, api, models
from odoo.modules import module as odoo_module

_logger = logging.getLogger(__name__)


class PosConfig(models.Model):
    _inherit = "pos.config"

    @api.model_create_multi
    def create(self, vals_list):
        configs = super().create(vals_list)
        # Odoo's own POS tests build configs with their own payment methods; leave those alone.
        if not odoo_module.current_test or self.env.context.get("eden_payment_methods"):
            configs.sudo()._eden_set_payment_methods()
        return configs

    @api.model
    def _eden_apply_to_all(self):
        """Apply the policy to every POS without an open session (called on install/upgrade)."""
        configs = self.sudo().search([])
        open_configs = configs.filtered("current_session_id")
        for config in open_configs:
            _logger.warning(
                "POS %s has an open session, so its payment methods were not changed. Close the "
                "session and run the setup script again.",
                config.name,
            )
        (configs - open_configs)._eden_set_payment_methods()

    def _eden_set_payment_methods(self):
        """Give each POS exactly: its own Cash and Emergency, the shared Card and Charge to Room.

        Methods that no POS uses any more (Customer Account, ...) are archived,
        so they can't be picked again. Their past payments are kept.
        """
        Method = self.env["pos.payment.method"]
        companies = self.env["res.company"]
        for config in self:
            company = config.company_id
            Method = Method.with_company(company)
            own = config.payment_method_ids

            cash = own.filtered(lambda m: m.eden_kind == "cash")[:1] or own.filtered(
                lambda m, c=config: m.journal_id.type == "cash" and not m.eden_kind and m.name != "Emergency"
                and m.config_ids == c
            )[:1]
            if cash:
                cash.write({"name": "Cash", "eden_kind": "cash"})
            else:
                cash = Method._eden_create_cash(config, "cash")
            emergency = own.filtered(lambda m: m.eden_kind == "emergency")[:1] or own.filtered(
                lambda m, c=config: m.journal_id.type == "cash" and not m.eden_kind and m != cash
                and m.name == "Emergency" and m.config_ids == c
            )[:1]
            if emergency:
                emergency.eden_kind = "emergency"
            else:
                emergency = Method._eden_create_cash(config, "emergency")
            card = Method._eden_card(company)
            room = Method._room_charge_setup_company(company)

            config.payment_method_ids = [Command.set((cash | emergency | card | room).ids)]
            companies |= company

        unused = Method.search([("company_id", "in", companies.ids), ("config_ids", "=", False)])
        unused.write({"active": False})
