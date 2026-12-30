import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { parseFloat } from "@web/views/fields/parsers";
import { MoneyDetailsPopup } from "@point_of_sale/app/components/popups/money_details_popup/money_details_popup";
import { ClosePosPopup } from "@point_of_sale/app/components/popups/closing_popup/closing_popup";

patch(ClosePosPopup.prototype, {
    get extraCashMethods() {
        return this.props.non_cash_payment_methods.filter((pm) => pm.is_extra_cash);
    },
    getInitialState() {
        const initialState = super.getInitialState(...arguments);
        // Like the main drawer: starts at 0, so it has to be counted. Being in `payments` also
        // includes it in the validation and the maximum difference check.
        for (const pm of this.extraCashMethods) {
            initialState.payments[pm.id] = { counted: "0", moneyDetails: null, details: "" };
        }
        return initialState;
    },
    showCount(pm) {
        return pm.is_extra_cash || (pm.type === "bank" && pm.number !== 0);
    },
    clearExtraCashDetails(paymentId) {
        Object.assign(this.state.payments[paymentId], { moneyDetails: null, details: "" });
    },
    autoFillPMCount(paymentId) {
        super.autoFillPMCount(...arguments);
        this.clearExtraCashDetails(paymentId);
    },
    openExtraCashDetails(paymentId) {
        const payment = this.state.payments[paymentId];
        const action = _t("Cash control - closing");
        this.hardwareProxy.openCashbox(action);
        this.dialog.add(MoneyDetailsPopup, {
            moneyDetails: payment.moneyDetails,
            action,
            getPayload: ({ total, moneyDetails, moneyDetailsNotes }) => {
                payment.counted = this.env.utils.formatCurrency(total, false);
                payment.moneyDetails = moneyDetails;
                payment.details = moneyDetailsNotes || "";
            },
            context: "Closing",
        });
    },
    async closeSession() {
        if (this.extraCashMethods.length) {
            // Sync first: the server compares the counts with the orders it knows
            if (!(await this.pos.pushOrdersWithClosingPopup())) {
                return;
            }
            await this.pos.data.call("pos.session", "post_extra_cash_closing", [
                [this.pos.session.id],
                this.extraCashMethods.map((pm) => ({
                    id: pm.id,
                    amount: parseFloat(this.state.payments[pm.id].counted),
                    details: this.state.payments[pm.id].details,
                })),
            ]);
        }
        return super.closeSession(...arguments);
    },
});
