{
    "name": "POS Cash Control for Every Cash Method",
    "summary": "Count and reconcile extra cash methods, e.g. Emergency, like the main cash drawer",
    "version": "19.0.1.0.0",
    "category": "Sales/Point of Sale",
    "license": "LGPL-3",
    "author": "Eden",
    "depends": ["point_of_sale"],
    "data": [
        "security/ir.model.access.csv",
        "views/pos_session_views.xml",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "pos_multi_cash_control/static/src/app/**/*",
        ],
        "web.assets_unit_tests": [
            "pos_multi_cash_control/static/tests/unit/**/*",
        ],
    },
    "installable": True,
}
