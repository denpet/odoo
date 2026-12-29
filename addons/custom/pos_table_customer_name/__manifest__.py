{
    "name": "POS Customer Name on Table",
    "summary": "Show the customer's name on occupied tables in the POS floor plan",
    "version": "19.0.1.0.0",
    "category": "Sales/Point of Sale",
    "license": "LGPL-3",
    "author": "Eden",
    "depends": ["pos_restaurant"],
    "assets": {
        "point_of_sale._assets_pos": [
            "pos_table_customer_name/static/src/app/**/*",
        ],
        "web.assets_unit_tests": [
            "pos_table_customer_name/static/tests/unit/**/*",
        ],
    },
    "installable": True,
}
