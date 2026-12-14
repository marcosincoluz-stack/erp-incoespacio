/** @odoo-module **/
// Medir por zonas: en cada partida, un desglose con Uds, largo, ancho, alto y
// % hecho, por zonas y con una nota por línea. El total va a la partida; el
// servidor lo vuelve a calcular al guardar.

import { Component, onWillUnmount, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { patch } from "@web/core/utils/patch";
import { INPUT, MeasureApp, parse } from "@incoespacio_construction_purchase_measure_app/measure_app";

const NUM = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });
const DIMS = ["units", "length", "width", "height"];
const LABELS = { units: "Uds", length: "Largo", width: "Ancho", height: "Alto" };
let seq = 0;
const AUTOSAVE_MS = 1200; // tras dejar de escribir

// El % vacío es 100 si hay medidas y 0 si no: una línea recién añadida no
// cuenta hasta que se escribe algo.
function percentOf(row) {
  return parse(row.percent) ?? (DIMS.some((key) => parse(row[key])) ? 100 : 0);
}

// Uds × Largo × Ancho × Alto × %; las vacías no cuentan; sin medidas, el %
// de lo contratado. Igual que _qty_for en el servidor.
export function rowQty(row, contracted) {
  const nums = DIMS.map((key) => parse(row[key])).filter((num) => num);
  let base = nums.length ? 1 : contracted;
  for (const num of nums) {
    base *= num;
  }
  return (base * percentOf(row)) / 100;
}

function toEdit(row) {
  const out = { ...row, key: row.key || (row.id ? `i${row.id}` : `n${++seq}`) };
  for (const key of [...DIMS, "percent"]) {
    out[key] = typeof row[key] === "number" ? INPUT.format(row[key]) : row[key] || "";
  }
  return out;
}

function toServer(row) {
  const out = { id: row.id || false, key: row.key, zone: row.zone, name: row.name, note: row.note };
  for (const key of DIMS) {
    out[key] = parse(row[key]) ?? 0;
  }
  out.percent = percentOf(row);
  return out;
}

// Lo que se escribe aquí va directo a la partida y se guarda solo: en el
// móvil al momento y en el servidor al dejar de escribir. No hay que aplicar.
class BreakdownDialog extends Component {
  static template = "incoespacio_construction_purchase_measure_breakdown.BreakdownDialog";
  static components = { Dialog };
  static props = ["app", "line", "close"];

  setup() {
    this.app = useState(this.props.app.state);
    this.state = useState({ newZone: "", notes: {} });
    // Todas las casillas en todas las partidas: el BC3 trae como «Unidades»
    // partidas que se miden en metros, y las vacías no cuentan.
    this.fields = DIMS;
    this.labels = LABELS;
    this.num = (v) => NUM.format(v);
    this.newZoneRef = useRef("newZone");
  }
  get rows() {
    return this.app.breakdown[this.props.line.id];
  }
  qty(row) {
    return rowQty(row, this.props.line.contracted);
  }
  get total() {
    return this.rows.reduce((sum, row) => sum + this.qty(row), 0);
  }
  get zones() {
    const zones = [];
    for (const row of this.rows) {
      let zone = zones.find((z) => z.name === row.zone);
      if (!zone) {
        zone = { name: row.zone, rows: [], total: 0 };
        zones.push(zone);
      }
      zone.rows.push(row);
      zone.total += this.qty(row);
    }
    return zones;
  }
  changed(ev) {
    if (ev?.target !== this.newZoneRef.el) {
      this.props.app.breakdownChanged(this.props.line, this.total);
    }
  }
  newRow(zone, from = {}) {
    return toEdit({ percent: "", ...from, id: false, key: false, zone });
  }
  indexOf(row) {
    return this.rows.findIndex((r) => r.key === row.key);
  }
  addZone() {
    const name = this.state.newZone.trim();
    if (!name) {
      return;
    }
    this.rows.push(this.newRow(name));
    this.state.newZone = "";
    // El navegador del móvil puede quedarse con lo escrito: se vacía a mano.
    this.newZoneRef.el.value = "";
    this.changed();
  }
  addRow(zone) {
    const last = this.rows.map((r) => r.zone).lastIndexOf(zone.name);
    this.rows.splice(last + 1, 0, this.newRow(zone.name));
    this.changed();
  }
  duplicate(row) {
    this.rows.splice(this.indexOf(row) + 1, 0, this.newRow(row.zone, row));
    this.changed();
  }
  remove(row) {
    this.rows.splice(this.indexOf(row), 1);
    this.changed();
  }
  renameZone(zone, ev) {
    const name = ev.target.value.trim();
    for (const row of this.rows.filter((r) => r.zone === zone.name)) {
      row.zone = name;
    }
    this.changed();
  }
  toggleNote(row) {
    this.state.notes[row.key] = !this.state.notes[row.key];
  }
  allDone() {
    for (const row of this.rows) {
      row.percent = "100";
    }
    this.changed();
  }
}

patch(MeasureApp.prototype, {
  setup() {
    super.setup(...arguments);
    Object.assign(this.state, { breakdown: {}, dirty: {}, autosave: "" });
    this.unsaved = new Set();
    // Si se sale de la pantalla justo después de escribir, se guarda igual.
    onWillUnmount(() => this.unsaved.size && this.saveBreakdownNow());
  },
  async loadLines() {
    await super.loadLines(...arguments);
    const draft = JSON.parse(localStorage.getItem(this.draftKey) || "{}");
    for (const group of this.state.groups) {
      for (const line of group.lines) {
        const rows = (draft.breakdown?.[line.id] ?? line.items).map(toEdit);
        this.state.breakdown[line.id] = rows;
        const total = rows.reduce((sum, row) => sum + rowQty(row, line.contracted), 0);
        // Desglose guardado solo y aún sin enviar: lo medido es su suma.
        if (draft.dirty?.[line.id] || (rows.length && Math.abs(total - line.previous) > 1e-6)) {
          this.state.dirty[line.id] = true;
          this.state.values[line.id] = INPUT.format(total);
        }
      }
    }
  },
  saveDraft() {
    const { values, note, breakdown, dirty } = this.state;
    localStorage.setItem(this.draftKey, JSON.stringify({ values, note, breakdown, dirty }));
  },
  hasBreakdown(line) {
    return Boolean(this.state.breakdown[line.id]?.length);
  },
  breakdownInfo(line) {
    const rows = this.state.breakdown[line.id] || [];
    const zones = new Set(rows.map((r) => r.zone)).size;
    return `${rows.length} ${rows.length === 1 ? "línea" : "líneas"} en ${zones} ${zones === 1 ? "zona" : "zonas"}`;
  },
  openBreakdown(line) {
    this.state.breakdown[line.id] ||= [];
    this.dialog.add(BreakdownDialog, { app: this, line });
  },
  breakdownChanged(line, total) {
    if (this.state.breakdown[line.id].length) {
      this.state.values[line.id] = INPUT.format(total);
    }
    this.state.dirty[line.id] = true;
    this.saveDraft();
    this.unsaved.add(String(line.id));
    this.state.autosave = "saving";
    clearTimeout(this.autosaveTimer);
    this.autosaveTimer = setTimeout(() => this.saveBreakdownNow(), AUTOSAVE_MS);
  },
  async saveBreakdownNow() {
    clearTimeout(this.autosaveTimer);
    const ids = [...this.unsaved];
    this.unsaved.clear();
    const payload = Object.fromEntries(ids.map((id) => [id, this.state.breakdown[id].map(toServer)]));
    try {
      // El orm sin proteger: también vale al salir de la pantalla.
      const created = await this.env.services.orm.call("project.project", "measure_app_save_breakdown", [
        this.projectId,
        payload,
      ]);
      for (const id of ids) {
        for (const row of this.state.breakdown[id]) {
          row.id ||= created[row.key] || false;
        }
      }
      this.saveDraft();
      this.state.autosave = this.unsaved.size ? "saving" : "saved";
    } catch {
      // Sin cobertura: sigue en el móvil y se reintenta con el próximo cambio.
      ids.forEach((id) => this.unsaved.add(id));
      this.state.autosave = "offline";
    }
  },
  // Cambiar solo zonas o notas también se guarda.
  changed(line) {
    return super.changed(line) || Boolean(this.state.dirty[line.id] && this.qty(line) !== null);
  },
  measuredText(line) {
    if (Math.abs((this.qty(line) ?? line.previous) - line.previous) < 1e-6) {
      return `${line.name}: desglose actualizado`;
    }
    return super.measuredText(line);
  },
  saveArgs() {
    const breakdown = {};
    for (const id of Object.keys(this.state.dirty)) {
      breakdown[id] = (this.state.breakdown[id] || []).map(toServer);
    }
    return [...super.saveArgs(...arguments), Object.keys(breakdown).length ? breakdown : false];
  },
});
