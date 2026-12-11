/** @odoo-module **/
// Medir por zonas: en cada partida, un desglose con Uds, largo, ancho, alto y
// % hecho, por zonas y con una nota por línea. El total va a la partida; el
// servidor lo vuelve a calcular al guardar.

import { Component, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { patch } from "@web/core/utils/patch";
import { INPUT, MeasureApp, parse } from "@incoespacio_construction_purchase_measure_app/measure_app";

const NUM = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });
const DIMS = ["units", "length", "width", "height"];
// Las casillas que pide cada unidad (el % va siempre).
const FIELDS = {
  surface: ["units", "length", "width", "height"],
  volume: ["units", "length", "width", "height"],
  length: ["units", "length"],
  units: ["units"],
};
const LABELS = { units: "Uds", length: "Largo", width: "Ancho", height: "Alto" };
let seq = 0;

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
  const out = { id: row.id || false, zone: row.zone, name: row.name, note: row.note };
  for (const key of DIMS) {
    out[key] = parse(row[key]) ?? 0;
  }
  out.percent = percentOf(row);
  return out;
}

class BreakdownDialog extends Component {
  static template = "incoespacio_construction_purchase_measure_breakdown.BreakdownDialog";
  static components = { Dialog };
  static props = ["app", "line", "close"];

  setup() {
    const rows = (this.props.app.state.breakdown[this.props.line.id] || []).map(toEdit);
    this.state = useState({ rows, newZone: "", notes: {} });
    this.fields = FIELDS[this.props.line.kind] || FIELDS.units;
    this.labels = LABELS;
    this.num = (v) => NUM.format(v);
    this.newZoneRef = useRef("newZone");
  }
  qty(row) {
    return rowQty(row, this.props.line.contracted);
  }
  get total() {
    return this.state.rows.reduce((sum, row) => sum + this.qty(row), 0);
  }
  get zones() {
    const zones = [];
    for (const row of this.state.rows) {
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
  newRow(zone, from = {}) {
    return toEdit({ percent: "", ...from, id: false, key: false, zone });
  }
  indexOf(row) {
    return this.state.rows.findIndex((r) => r.key === row.key);
  }
  addZone() {
    const name = this.state.newZone.trim();
    if (!name) {
      return;
    }
    this.state.rows.push(this.newRow(name));
    this.state.newZone = "";
    // El navegador del móvil puede quedarse con lo escrito: se vacía a mano.
    this.newZoneRef.el.value = "";
  }
  addRow(zone) {
    const rows = this.state.rows;
    const last = rows.map((r) => r.zone).lastIndexOf(zone.name);
    rows.splice(last + 1, 0, this.newRow(zone.name));
  }
  duplicate(row) {
    this.state.rows.splice(this.indexOf(row) + 1, 0, this.newRow(row.zone, row));
  }
  remove(row) {
    this.state.rows.splice(this.indexOf(row), 1);
  }
  renameZone(zone, ev) {
    const name = ev.target.value.trim();
    for (const row of this.state.rows.filter((r) => r.zone === zone.name)) {
      row.zone = name;
    }
  }
  toggleNote(row) {
    this.state.notes[row.key] = !this.state.notes[row.key];
  }
  allDone() {
    for (const row of this.state.rows) {
      row.percent = "100";
    }
  }
  apply() {
    this.props.app.applyBreakdown(this.props.line, this.state.rows, this.total);
    this.props.close();
  }
}

patch(MeasureApp.prototype, {
  setup() {
    super.setup(...arguments);
    Object.assign(this.state, { breakdown: {}, dirty: {} });
  },
  async loadLines() {
    await super.loadLines(...arguments);
    const draft = JSON.parse(localStorage.getItem(this.draftKey) || "{}");
    for (const group of this.state.groups) {
      for (const line of group.lines) {
        this.state.breakdown[line.id] = (draft.breakdown?.[line.id] ?? line.items).map(toEdit);
        if (draft.dirty?.[line.id]) {
          this.state.dirty[line.id] = true;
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
    this.dialog.add(BreakdownDialog, { app: this, line });
  },
  applyBreakdown(line, rows, total) {
    this.state.breakdown[line.id] = rows.map((row) => ({ ...row }));
    if (rows.length) {
      this.state.values[line.id] = INPUT.format(total);
    }
    this.state.dirty[line.id] = true;
    this.saveDraft();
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
