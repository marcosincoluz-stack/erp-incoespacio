# -*- coding: utf-8 -*-
import re

from odoo import models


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
        c_name = (comp.name or "").strip().lower()
        if name and len(name) >= 4 and c_name:
            if c_name in name.lower() or name.lower() in c_name:
                return True
        return False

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

        Retorna (is_mismatch, details_dict)
        """
        self.ensure_one()
        is_customer = self.move_type in ("out_invoice", "out_refund", "out_receipt")

        my_company = self.company_id
        my_vat = self._clean_vat(my_company.vat)

        emisor_vat = self._clean_vat(emisor_data.get("cif"))
        emisor_name = (emisor_data.get("nombre") or "").strip()

        receptor_vat = self._clean_vat(receptor_data.get("cif"))
        receptor_name = (receptor_data.get("nombre") or "").strip()

        # 1. Facturas de Clientes (out_invoice): El emisor DEBE ser nuestra empresa
        if is_customer:
            if emisor_vat or emisor_name:
                if self._matches_company(my_company, emisor_vat, emisor_name):
                    return False, {}

                # Caso Inversión: Si el receptor somos nosotros y el emisor no, es una factura de proveedor
                if self._matches_company(my_company, receptor_vat, receptor_name):
                    return True, {
                        "title": "Factura de Proveedor detectada en Clientes",
                        "detected_company": my_company,
                        "msg": f"Este documento es una factura de gasto recibida de '{emisor_name or emisor_vat}', "
                        f"donde tu empresa '{my_company.name}' figura como cliente receptor. "
                        f"Debes registrarla en 'Facturas de Proveedor'.",
                    }

                other_comp = self._match_other_company(emisor_vat, emisor_name)
                if other_comp:
                    return True, {
                        "title": f"Factura de otra empresa ({other_comp.name})",
                        "detected_company": other_comp,
                        "msg": f"El documento fue emitido por '{other_comp.name}' (CIF: {emisor_vat or other_comp.vat}), "
                        f"pero tu compañía activa en la factura es '{my_company.name}'. "
                        f"Cambia al entorno de {other_comp.name} para gestionarla.",
                    }

                # Si no coincide con ninguna empresa conocida:
                return True, {
                    "title": "Emisor no coincide con la empresa",
                    "detected_company": False,
                    "msg": f"El emisor de la factura '{emisor_name}' ({emisor_vat}) no coincide con tu empresa '{my_company.name}' ({my_vat}).",
                }

        # 2. Facturas de Proveedores (in_invoice): El receptor DEBE ser nuestra empresa (si viene especificado)
        else:
            # Caso Inversión: Si el emisor somos nosotros, es una factura de cliente
            if emisor_vat or emisor_name:
                if self._matches_company(my_company, emisor_vat, emisor_name):
                    return True, {
                        "title": "Factura de Cliente detectada en Proveedores",
                        "detected_company": my_company,
                        "msg": f"Este documento fue emitido por tu propia empresa '{my_company.name}'. "
                        f"Es una factura de cliente y debe subirse en 'Facturas de Clientes'.",
                    }

            # Si viene receptor en la factura, comprobar que pertenezca a nuestra empresa
            if receptor_vat or receptor_name:
                if self._matches_company(my_company, receptor_vat, receptor_name):
                    return False, {}

                other_comp = self._match_other_company(receptor_vat, receptor_name)
                if other_comp:
                    return True, {
                        "title": f"Factura dirigida a otra empresa ({other_comp.name})",
                        "detected_company": other_comp,
                        "msg": f"Esta factura de gasto está dirigida a '{other_comp.name}' (CIF: {receptor_vat or other_comp.vat}), "
                        f"pero tu compañía activa es '{my_company.name}'. "
                        f"Cambia al entorno de {other_comp.name} para registrar este gasto.",
                    }

        return False, {}
