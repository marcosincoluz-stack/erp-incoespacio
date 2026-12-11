/** @odoo-module **/
// Pantalla de medir del jefe de obra, con los componentes de Odoo: sin obra,
// sus obras en tarjetas kanban; con obra (params.project_id, en las migas de
// pan), un bloque por proveedor con la cantidad a origen en la misma fila.

import { Component, onMounted, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { ConnectionLostError } from "@web/core/network/rpc_service";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";

const NUM = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });
// En el campo, sin punto de miles: «1200,5» se vuelve a leer igual.
export const INPUT = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 4, useGrouping: false });
const EUR = new Intl.NumberFormat("es-ES", {
  style: "currency",
  currency: "EUR",
  useGrouping: "always",
});
const MAX_PHOTO = 1600; // px del lado mayor: la foto del móvil, más ligera
const HOME = "incoespacio_construction_purchase_measure_app.action_measure_app";

export function parse(text) {
  const value = parseFloat(
    String(text ?? "")
      .replace(/\s/g, "")
      .replace(",", ".")
  );
  return Number.isFinite(value) ? value : null;
}

// Antes de enviar: lo medido de cada proveedor y a qué correo va, que se
// puede cambiar aquí mismo si el proveedor lo pide en obra.
class SendDialog extends Component {
  static template = "incoespacio_construction_purchase_measure_app.SendDialog";
  static components = { Dialog };
  static props = ["app", "close"];
  setup() {
    this.state = useState(this.props.app.state);
  }
  send() {
    this.props.close();
    return this.props.app.send();
  }
}

export class MeasureApp extends Component {
  static template = "incoespacio_construction_purchase_measure_app.MeasureApp";
  static components = { Layout };
  static props = ["*"];

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.dialog = useService("dialog");
    this.notification = useService("notification");
    this.uid = useService("user").userId;
    this.num = (v) => NUM.format(v);
    this.eur = (v) => EUR.format(v);
    // La obra va en la URL: al recargar el móvil se vuelve a la misma obra.
    this.projectId = parseInt(this.props.action.params?.project_id) || false;
    const router = useService("router");
    // Al recargar dentro de una obra Odoo no rehace las migas: se vuelve a
    // entrar desde Mis obras para que salga la flecha de volver.
    this.reentering = this.projectId && this.env.config.breadcrumbs.length < 2;
    onMounted(() => {
      if (this.reentering) {
        return this.reenter();
      }
      return this.projectId && router.pushState({ project_id: this.projectId });
    });
    this.state = useState({
      projects: [],
      groups: [],
      values: {},
      open: {},
      editing: {}, // proveedor → correo que se está escribiendo
      emailError: "",
      note: "",
      photo: false,
      photoName: false,
      saving: false,
      error: "",
    });
    onWillStart(() => {
      if (!this.reentering) {
        return this.projectId ? this.loadLines() : this.loadProjects();
      }
    });
  }
  async reenter() {
    await this.action.doAction(HOME, { clearBreadcrumbs: true });
    await this.openProject({ id: this.projectId });
  }

  // --- Mis obras ---
  async loadProjects() {
    this.env.config.setDisplayName("Medir hoy");
    this.state.projects = await this.orm.call("project.project", "measure_app_projects", []);
  }
  openProject(project) {
    return this.action.doAction({
      type: "ir.actions.client",
      tag: "incoespacio_measure_app",
      name: project.name,
      params: { project_id: project.id },
    });
  }

  // --- Borrador en el móvil: lo escrito no se pierde ---
  get draftKey() {
    return `incoespacio_measure_${this.uid}_${this.projectId}`;
  }
  saveDraft() {
    const { values, note } = this.state;
    localStorage.setItem(this.draftKey, JSON.stringify({ values, note }));
  }

  async loadLines() {
    const data = await this.orm.call("project.project", "measure_app_lines", [this.projectId]);
    this.env.config.setDisplayName(data.name);
    const draft = JSON.parse(localStorage.getItem(this.draftKey) || "{}");
    for (const group of data.groups) {
      this.state.open[group.id] = !group.done;
      for (const line of group.lines) {
        this.state.values[line.id] = draft.values?.[line.id] ?? INPUT.format(line.previous);
      }
    }
    this.state.groups = data.groups;
    this.state.note = draft.note || "";
  }

  // --- Cada partida ---
  qty(line) {
    return parse(this.state.values[line.id]);
  }
  changed(line) {
    const qty = this.qty(line);
    return qty !== null && Math.abs(qty - line.previous) > 1e-6;
  }
  percent(line) {
    const qty = this.qty(line) ?? line.previous;
    return line.contracted ? Math.min(100, Math.round((qty / line.contracted) * 100)) : 0;
  }
  warning(line) {
    const qty = this.qty(line);
    if (qty === null) {
      return this.state.values[line.id] ? "Escribe un número." : "";
    }
    if (qty > line.contracted + 1e-6) {
      return `${this.num(line.contracted)} ${line.uom} contratados, estás midiendo ${this.num(qty)}.`;
    }
    if (qty < line.invoiced - 1e-6) {
      return `Ya ha facturado ${this.num(line.invoiced)} ${line.uom}: escribe la nota abajo.`;
    }
    if (qty < line.previous - 1e-6) {
      return `Antes llevabas ${this.num(line.previous)} ${line.uom}.`;
    }
    return "";
  }
  onInput(line, ev) {
    this.state.values[line.id] = ev.target.value;
    this.saveDraft();
  }
  finish(line) {
    this.state.values[line.id] = INPUT.format(line.contracted);
    this.saveDraft();
  }
  chapterShown(group, index) {
    const line = group.lines[index];
    return line.chapter && (index === 0 || group.lines[index - 1].chapter !== line.chapter);
  }

  // --- Cada proveedor ---
  toggle(group) {
    this.state.open[group.id] = !this.state.open[group.id];
  }
  summary(group) {
    const lines = group.lines.filter((line) => this.changed(line));
    const amount = lines.reduce((sum, l) => sum + (this.qty(l) - l.previous) * l.price, 0);
    return { count: lines.length, amount };
  }
  // --- A qué correo va: el de obra (si lo dio en obra) y el de su ficha ---
  recipients(group) {
    return [group.site_email, group.email].filter(Boolean).join(" + ");
  }
  editEmail(group) {
    this.state.editing[group.id] = group.site_email;
  }
  cancelEmail(group) {
    this.state.emailError = "";
    delete this.state.editing[group.id];
  }
  async saveEmail(group) {
    try {
      group.site_email = await this.orm.call("project.project", "measure_app_set_email", [
        this.projectId,
        group.id,
        this.state.editing[group.id],
      ]);
      this.cancelEmail(group);
    } catch (error) {
      this.state.emailError = error.data?.message || error.message || String(error);
    }
  }
  get changes() {
    return this.state.groups.map((group) => ({ group, ...this.summary(group) })).filter((row) => row.count);
  }
  get changeCount() {
    return this.changes.reduce((sum, row) => sum + row.count, 0);
  }

  // --- Foto y nota ---
  onNote(ev) {
    this.state.note = ev.target.value;
    this.saveDraft();
  }
  async onPhoto(ev) {
    const file = ev.target.files[0];
    if (!file) {
      return;
    }
    const image = await createImageBitmap(file);
    const scale = Math.min(1, MAX_PHOTO / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    this.state.photo = canvas.toDataURL("image/jpeg", 0.8).split(",")[1];
    this.state.photoName = file.name.replace(/\.\w+$/, "") + ".jpg";
  }

  // --- Guardar y enviar: primero lo medido, en el diálogo de Odoo ---
  measuredText(line) {
    const qty = this.qty(line);
    const diff = qty - line.previous;
    const sign = diff > 0 ? "+" : "−";
    return `${line.name}: ${this.num(line.previous)} → ${this.num(qty)} ${line.uom} (${sign}${this.num(
      Math.abs(diff)
    )})`;
  }
  async confirm() {
    if (this.connectionLost) {
      // Se cortó al enviar: puede que la oficina ya lo tenga. Se pregunta antes.
      try {
        await this.loadLines();
      } catch (error) {
        if (error instanceof ConnectionLostError) {
          return; // sigue sin cobertura: el aviso de arriba ya lo dice
        }
        throw error;
      }
      this.connectionLost = false;
      this.state.error = "";
      if (!this.changeCount) {
        localStorage.removeItem(this.draftKey);
        this.notification.add("Ya estaba enviado: llegó antes de cortarse.", { type: "success" });
        return this.leave();
      }
    }
    this.dialog.add(SendDialog, { app: this });
  }

  async send() {
    const values = {};
    for (const group of this.state.groups) {
      for (const line of group.lines.filter((l) => this.changed(l))) {
        values[line.id] = this.qty(line);
      }
    }
    this.state.saving = true;
    this.state.error = "";
    try {
      const { note, photo, photoName } = this.state;
      const result = await this.orm.call(
        "project.project",
        "measure_app_save",
        this.saveArgs(values, note || false, photo || false, photoName || false)
      );
      localStorage.removeItem(this.draftKey);
      this.notification.add(result.message, {
        type: result.kind,
        sticky: result.kind !== "success",
      });
      await this.leave();
    } catch (error) {
      // Lo escrito sigue en pantalla y en el móvil: se puede volver a pulsar.
      this.connectionLost = error instanceof ConnectionLostError;
      this.state.error = this.connectionLost
        ? "Se ha cortado la conexión. Lo escrito sigue guardado en este móvil: cuando tengas cobertura, vuelve a pulsar Enviar."
        : error.data?.message || error.message || String(error);
    } finally {
      this.state.saving = false;
    }
  }
  // Lo que se manda a measure_app_save: los módulos que amplían la pantalla
  // añaden aquí sus argumentos.
  saveArgs(values, note, photo, photoName) {
    return [this.projectId, values, note, photo, photoName];
  }
  async leave() {
    if (this.env.config.breadcrumbs.length > 1) {
      this.env.config.historyBack();
    } else {
      // Se recargó dentro de la obra: no hay migas a las que volver.
      await this.action.doAction(HOME, { clearBreadcrumbs: true });
    }
  }
}

registry.category("actions").add("incoespacio_measure_app", MeasureApp);
