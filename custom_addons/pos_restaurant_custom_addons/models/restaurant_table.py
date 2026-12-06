import uuid

from odoo import fields, models


class RestaurantTable(models.Model):
    """Memastikan field `identifier` selalu memiliki nilai default saat data meja
    `pos_data.xml` dimuat sebelum modul `pos_self_order`."""

    _inherit = "restaurant.table"

    identifier = fields.Char(
        string="Security Token",
        copy=False,
        default=lambda self: uuid.uuid4().hex[:10],
    )
