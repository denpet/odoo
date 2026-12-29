import { test, expect } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { FloorScreen } from "@pos_restaurant/app/screens/floor_screen/floor_screen";

definePosModels();

test("customer name follows the order on the table", async () => {
    const store = await setupPosEnv();
    store.currentFloor = store.models["restaurant.floor"].get(2);
    const table = store.models["restaurant.table"].get(2);
    const partner = store.models["res.partner"].getFirst();
    const order = store.addNewOrder({ table_id: table });
    await mountWithCleanup(FloorScreen, {});
    expect(".table-customer-name").toHaveCount(0);

    order.setPartner(partner);
    await animationFrame();
    expect(".tableId-2 .table-customer-name").toHaveText(partner.name);
    expect(".table-customer-name").toHaveCount(1);

    order.setPartner(false);
    await animationFrame();
    expect(".table-customer-name").toHaveCount(0);
});

test("customers of several orders are listed once each", async () => {
    const store = await setupPosEnv();
    const table = store.models["restaurant.table"].get(2);
    const [first, second] = store.models["res.partner"].getAll();
    for (const partner of [first, second, first]) {
        store.addNewOrder({ table_id: table }).setPartner(partner);
    }
    expect(table.customerNames).toBe(`${first.name}, ${second.name}`);
});
