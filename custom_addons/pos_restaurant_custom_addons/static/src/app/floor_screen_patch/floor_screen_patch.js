/** @odoo-module */

import { onWillStart, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { FloorScreen } from "@pos_restaurant/app/floor_screen/floor_screen";
import { PettyCashPopup } from "@pos_restaurant_custom_addons/app/petty_cash_popup/petty_cash_popup";
import { useService } from "@web/core/utils/hooks";
import {
    accessStore,
    ensureAccessProfileLoaded,
} from "@pos_restaurant_custom_addons/shared/access_store";

patch(FloorScreen.prototype, {
    setup() {
        super.setup(...arguments);
        this.popup = useService("popup");
        this.orm = useService("orm");
        this.restaurantAccess = useState(accessStore);
        onWillStart(() => ensureAccessProfileLoaded(this.orm));
    },
    async onPettyCashClick() {
        if (!this.restaurantAccess.can_access_petty_cash) {
            return;
        }
        await this.popup.add(PettyCashPopup);
    },
});
