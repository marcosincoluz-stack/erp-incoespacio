from odoo import fields, models


class AssistantChapterFamilyMerge(models.TransientModel):
    _name = "assistant.chapter.family.merge"
    _description = "Juntar familias de capítulo"

    family_id = fields.Many2one(
        "assistant.chapter.family", required=True, readonly=True
    )
    target_id = fields.Many2one(
        "assistant.chapter.family",
        string="Juntar con",
        required=True,
        domain="[('id', '!=', family_id)]",
    )

    def action_merge(self):
        """Las partidas y capítulos de una pasan a la otra, que se queda sus
        palabras clave y las de esta. La de origen se archiva."""
        self.ensure_one()
        source, target = self.family_id, self.target_id
        words = [w for w in (target.keywords or "").split(",") if w.strip()]
        words += [
            w
            for w in (source.keywords or "").split(",")
            if w.strip() and w not in words
        ]
        source.mapping_ids.with_context(assistant_family_code=True).write(
            {"family_id": target.id}
        )
        self.env["sale.order.line"].sudo().search(
            [("assistant_family_id", "=", source.id)]
        ).write({"assistant_family_id": target.id})
        target.with_context(assistant_family_merge=True).write(
            {"keywords": ",".join(w.strip() for w in words)}
        )
        source.active = False
        return {"type": "ir.actions.act_window_close"}
