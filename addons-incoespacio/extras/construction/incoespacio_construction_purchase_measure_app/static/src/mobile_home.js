/** @odoo-module **/
// En el móvil, quien mide en obra entra directo a «Medir hoy»; en el PC entra
// como cualquiera. Solo cuando la dirección no pide ya otra pantalla.

import { isMobileOS } from "@web/core/browser/feature_detection";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

const HOME = "incoespacio_construction_purchase_measure_app.action_measure_app";
const MEASURER = "incoespacio_construction_purchase_measure.group_purchase_measurer";

patch(WebClient.prototype, {
  async _loadDefaultApp() {
    if (isMobileOS() && (await this.env.services.user.hasGroup(MEASURER))) {
      return this.actionService.doAction(HOME, { clearBreadcrumbs: true });
    }
    return super._loadDefaultApp(...arguments);
  },
});
