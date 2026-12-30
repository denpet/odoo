import { test, expect } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import { contains, mountWithCleanup, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { setupPosEnv } from "@point_of_sale/../tests/unit/utils";
import { definePosModels } from "@point_of_sale/../tests/unit/data/generate_model_definitions";
import { ClosePosPopup } from "@point_of_sale/app/components/popups/closing_popup/closing_popup";
import { OpeningControlPopup } from "@point_of_sale/app/components/popups/opening_control_popup/opening_control_popup";

definePosModels();

const closingProps = () => ({
    orders_details: { quantity: 2, amount: 200 },
    opening_notes: "",
    default_cash_details: { id: 1, name: "Cash", amount: 0, opening: 0, payment_amount: 0, moves: [] },
    non_cash_payment_methods: [
        { id: 9, name: "Emergency", type: "cash", number: 1, is_extra_cash: true, opening: 50, payment_amount: 100, amount: 150 },
        { id: 2, name: "Card", type: "bank", number: 1, is_extra_cash: false, amount: 100 },
    ],
    is_manager: false,
    amount_authorized_diff: 10,
    close: () => {},
});

test("closing: extra cash method is counted like cash", async () => {
    const store = await setupPosEnv();
    store.config.cash_control = true;
    const popup = await mountWithCleanup(ClosePosPopup, { props: closingProps() });
    expect(".extra-cash-opening").toHaveCount(1);
    expect(".extra-cash-details").toHaveCount(1);
    expect(popup.getDifference(9)).toBe(-150);
    expect(popup.getMaxDifference()).toBe(150);
    expect(popup.hasUserAuthority()).toBe(false);

    popup.autoFillPMCount(9);
    await animationFrame();
    expect(popup.getMaxDifference()).toBe(0);
    popup.state.payments[9].counted = "145";
    expect(popup.hasUserAuthority()).toBe(true);
    // Never sent as a bank difference
    expect(popup.bankPaymentMethodDiffPairs).toEqual([[2, 0]]);
});

test("closing: counts are sent before the session is closed", async () => {
    const store = await setupPosEnv();
    store.config.cash_control = true;
    const popup = await mountWithCleanup(ClosePosPopup, { props: closingProps() });
    popup.state.payments[9].counted = "145";
    const calls = [];
    patchWithCleanup(store, { pushOrdersWithClosingPopup: async () => true });
    patchWithCleanup(store.router, { close() {} });
    patchWithCleanup(store.data, {
        call: async (model, method, args) => {
            calls.push(method);
            if (method === "post_extra_cash_closing") {
                expect(args[1]).toEqual([{ id: 9, amount: 145, details: "" }]);
            }
            return { successful: true };
        },
    });
    await popup.closeSession();
    expect(calls).toEqual([
        "post_extra_cash_closing",
        "post_closing_cash_details",
        "update_closing_control_state_session",
        "close_session_from_ui",
    ]);
});

test("opening: extra cash method has its own opening balance", async () => {
    const store = await setupPosEnv();
    store.session._extra_cash_opening = [{ id: 9, name: "Emergency", amount: 50 }];
    await mountWithCleanup(OpeningControlPopup, { props: { close: () => {} } });
    expect(".opening-extra-cash-section label").toHaveText("Opening Emergency");
    const calls = [];
    patchWithCleanup(store.data, {
        call: async (model, method, args) => {
            calls.push([method, args[1]]);
        },
    });
    await contains(".opening-extra-cash-section input").edit("75");
    await contains(".modal-footer .btn-primary").click();
    expect(calls).toEqual([
        ["set_extra_cash_opening", [{ id: 9, amount: 75, details: "" }]],
        ["set_opening_control", 0],
    ]);
});
