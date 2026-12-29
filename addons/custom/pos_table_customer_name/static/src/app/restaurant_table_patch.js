import { patch } from "@web/core/utils/patch";
import { RestaurantTable } from "@pos_restaurant/app/models/restaurant_table";

patch(RestaurantTable.prototype, {
    /** Customers of the open orders on this table, without duplicates. */
    get customerNames() {
        const names = this.getOrders().map((order) => order.getPartnerName());
        return [...new Set(names.filter(Boolean))].join(", ");
    },
});
