# -*- coding: utf-8 -*-
import re

from odoo import models

_SWITCH = (
    "Cambia de empresa en el selector superior de Odoo antes de registrarla. "
    "Si es de esta empresa, pulsa «Forzar procesado de todos modos»."
)
_FOREIGN = (
    "No la registres: devuélvesela al proveedor. "
    "Si de verdad es tuya (CIF mal leído), pulsa «Forzar procesado de todos modos»."
)


def _fiscal_mismatch(title, msg, hint=_SWITCH):
    return True, {"title": title, "msg": msg, "hint": hint}


def _plain(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


class AccountMove(models.Model):
    _inherit = "account.move"

    @staticmethod
    def _clean_vat(vat_str):
        if not vat_str:
            return ""
        vat = re.sub(r"[^A-Za-z0-9]", "", str(vat_str)).upper()
        if vat.startswith("ES") and len(vat) > 2:
            vat = vat[2:]
        return vat

    def _matches_company(self, comp, vat, name):
        c_vat = self._clean_vat(comp.vat)
        if (
            vat
            and c_vat
            and (c_vat == vat or c_vat.endswith(vat) or vat.endswith(c_vat))
        ):
            return True
        # Sin puntuación: «INCOESPACIO, S.L.» y «Incoespacio SL» son la misma.
        c_name, name = _plain(comp.name), _plain(name)
        return len(name) >= 4 and bool(c_name) and (c_name in name or name in c_name)

    def _match_other_company(self, vat, name):
        # sudo justificado: la ir.rule multi-compañía limita res.company a company_ids
        # del usuario, y el cortafuegos fiscal debe poder ver todo el grupo
        for comp in (
            self.env["res.company"]
            .sudo()
            .search([])
            .filtered(lambda c: c.id != self.company_id.id)
        ):
            if self._matches_company(comp, vat, name):
                return comp
        return False

    def _check_fiscal_identity(self, emisor_data, receptor_data):
        """Valida que la factura pertenezca a la empresa activa y al tipo contable correcto.

        Retorna (is_mismatch, details_dict) con title, msg y hint.
        """
        self.ensure_one()
        my_company = self.company_id
        my_vat = self._clean_vat(my_company.vat)
        emisor_vat = self._clean_vat(emisor_data.get("cif"))
        emisor_name = (emisor_data.get("nombre") or "").strip()
        receptor_vat = self._clean_vat(receptor_data.get("cif"))
        receptor_name = (receptor_data.get("nombre") or "").strip()
        is_me = self._matches_company
        if self.move_type in ("out_invoice", "out_refund", "out_receipt"):
            # Cliente: el emisor DEBE ser nuestra empresa.
            if not (emisor_vat or emisor_name) or is_me(
                my_company, emisor_vat, emisor_name
            ):
                return False, {}
            if is_me(my_company, receptor_vat, receptor_name):
                return _fiscal_mismatch(
                    "Factura de Proveedor detectada en Clientes",
                    f"Este documento es una factura de gasto recibida de '{emisor_name or emisor_vat}', "
                    f"donde tu empresa '{my_company.name}' figura como cliente receptor. "
                    f"Debes registrarla en 'Facturas de Proveedor'.",
                )
            other_comp = self._match_other_company(emisor_vat, emisor_name)
            if other_comp:
                return _fiscal_mismatch(
                    f"Factura de otra empresa ({other_comp.name})",
                    f"El documento fue emitido por '{other_comp.name}' (CIF: {emisor_vat or other_comp.vat}), "
                    f"pero tu compañía activa en la factura es '{my_company.name}'. "
                    f"Cambia al entorno de {other_comp.name} para gestionarla.",
                )
            return _fiscal_mismatch(
                "Emisor no coincide con la empresa",
                f"El emisor de la factura '{emisor_name}' ({emisor_vat}) no coincide con tu empresa '{my_company.name}' ({my_vat}).",
            )
        # Proveedor: si el emisor somos nosotros, es una factura de cliente.
        if (emisor_vat or emisor_name) and is_me(my_company, emisor_vat, emisor_name):
            return _fiscal_mismatch(
                "Factura de Cliente detectada en Proveedores",
                f"Este documento fue emitido por tu propia empresa '{my_company.name}'. "
                f"Es una factura de cliente y debe subirse en 'Facturas de Clientes'.",
            )
        # El receptor, si viene, DEBE ser nuestra empresa.
        if not (receptor_vat or receptor_name) or is_me(
            my_company, receptor_vat, receptor_name
        ):
            return False, {}
        other_comp = self._match_other_company(receptor_vat, receptor_name)
        if other_comp:
            return _fiscal_mismatch(
                f"Factura dirigida a otra empresa ({other_comp.name})",
                f"Esta factura de gasto está dirigida a '{other_comp.name}' (CIF: {receptor_vat or other_comp.vat}), "
                f"pero tu compañía activa es '{my_company.name}'. "
                f"Cambia al entorno de {other_comp.name} para registrar este gasto.",
            )
        # Un tercero ajeno al grupo: solo con CIF, que el nombre lo lee mal el OCR.
        if receptor_vat and my_vat:
            return _fiscal_mismatch(
                "Factura dirigida a otra empresa",
                f"Esta factura de gasto está dirigida a '{receptor_name or receptor_vat}' (CIF: {receptor_vat}), "
                f"que no es tu empresa '{my_company.name}' ({my_vat}) ni otra del grupo.",
                hint=_FOREIGN,
            )
        return False, {}
