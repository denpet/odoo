import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { parseFloat } from "@web/views/fields/parsers";
import { ConnectionLostError } from "@web/core/network/rpc";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { MoneyDetailsPopup } from "@point_of_sale/app/components/popups/money_details_popup/money_details_popup";
import { OpeningControlPopup } from "@point_of_sale/app/components/popups/opening_control_popup/opening_control_popup";

patch(OpeningControlPopup.prototype, {
    setup() {
        super.setup(...arguments);
        this.state.extraCash = (this.pos.session._extra_cash_opening || []).map((cash) => ({
            id: cash.id,
            name: cash.name,
            counted: this.env.utils.formatCurrency(cash.amount, false),
            moneyDetails: null,
            details: "",
        }));
    },
    get isExtraCashValid() {
        return this.state.extraCash.every((cash) => this.env.utils.isValidFloat(cash.counted));
    },
    clearExtraCashDetails(cash) {
        cash.moneyDetails = null;
        cash.details = "";
    },
    async openExtraCashDetails(cash) {
        const action = _t("Cash control - opening");
        await this.pos.openCashbox(action);
        this.dialog.add(MoneyDetailsPopup, {
            moneyDetails: cash.moneyDetails,
            action,
            getPayload: ({ total, moneyDetails, moneyDetailsNotes }) => {
                cash.counted = this.env.utils.formatCurrency(total, false);
                cash.moneyDetails = moneyDetails;
                cash.details = moneyDetailsNotes || "";
            },
            context: "Opening",
        });
    },
    async confirm() {
        if (this.state.extraCash.length) {
            try {
                await this.pos.data.call("pos.session", "set_extra_cash_opening", [
                    [this.pos.session.id],
                    this.state.extraCash.map((cash) => ({
                        id: cash.id,
                        amount: parseFloat(cash.counted),
                        details: cash.details,
                    })),
                ]);
            } catch (error) {
                if (error instanceof ConnectionLostError) {
                    this.dialog.add(AlertDialog, {
                        title: _t("Connection Lost"),
                        body: _t("The register cannot be opened while offline. Please try again."),
                    });
                    return;
                }
                return this.pos.reloadIfSessionDeleted(error);
            }
        }
        return super.confirm(...arguments);
    },
});
