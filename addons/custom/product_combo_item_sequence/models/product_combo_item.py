from odoo import fields, models


class ProductComboItem(models.Model):
    _inherit = "product.combo.item"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
