from odoo import api, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.constrains("type", "combo_ids", "list_price")
    def _check_combo_price_has_line(self):
        """The combo product's line is always free: its price is spread over the included items of
        its choices. Without any, the POS would divide by zero."""
        for template in self:
            if (
                template.type == "combo"
                and template.list_price
                and any(template.combo_ids.mapped("charge_own_price"))
                and not any(combo.qty_free and combo.base_price for combo in template.combo_ids)
            ):
                raise ValidationError(self.env._(
                    "%s has a price of its own, which needs an item to be booked on. Add a combo "
                    "choice that includes 1 item, e.g. a choice with only the pizza itself.",
                    template.name,
                ))
