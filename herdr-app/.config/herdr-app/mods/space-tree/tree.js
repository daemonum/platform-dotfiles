// Agents under the spaces list: an agent on the space's home branch (a linked
// worktree's own, else the repo's default) sits directly below it; agents on other
// branches group under a branch row. A helper labelled branch=B joins B's branch
// row in its parent's space; other helpers stay under their parent.

import { div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { agents, layoutOptions, panes, run, setAgentOrder, terminals } from "herdr";
import { appIcon, helperChoices, helperFamilies, mark, saveHelperChoices, urgency } from "./agents.js";

const BASE = 8;
const STEP = 16;
const pad = level => BASE + level * STEP;
// Name text takes the status colour; idle (or no status) keeps the focus-based default.
const nameColor = (t, status, focused) => status === "working" || status === "blocked" || status === "done"
  ? t[status]
  : focused ? t.foreground : t.muted;

export class SpaceTree {
  constructor() {
    this.order = [];
  }

  // Read the agent and helper data once per render, not once per space.
  begin() {
    const list = agents();
    this.agents = list;
    this.listed = new Map(list.map(a => [a.address, a.status]));
    this.families = helperFamilies(terminals(), this.listed);
    this.panes = new Map(panes().filter(p => p.terminal).map(p => [p.pane, p.branch]));
    this.agentSpace = new Map(list.map(a => [a.address, a.space]));
    // A helper that reports a status shows under its parent in the parent's space, and is not
    // shown if that space is not drawn (same as the shipped list).
    this.nested = new Set(list.flatMap(a => (this.families.get(a.address) ?? []).map(k => k.terminal.address)));
  }

  // One space's agent rows, with the branch rows its agents group under.
  rows(t, { w, g }) {
    // A linked worktree's own branch is home; unknown default branch: main and master.
    const home = g?.linked ? [g.branch] : g?.defaultBranch ? [g.defaultBranch] : ["main", "master"];
    // Helpers labelled branch=B (from `hc run --label branch=B`) belong under B's branch
    // row in their parent's space, not under the parent, unless B is the home branch.
    const moved = new Map();
    const labelled = new Map();
    for (const [parent, members] of this.families) {
      if (this.agentSpace.get(parent) !== w.id) continue;
      for (const k of members) {
        const branch = k.terminal.labels?.branch;
        if (typeof branch !== "string" || !branch || home.includes(branch)) continue;
        // families holds all descendants, so a labelled child is met again under its parent.
        if (moved.has(k.terminal.address)) continue;
        moved.set(k.terminal.address, branch);
        if (!labelled.has(branch)) labelled.set(branch, []);
        labelled.get(branch).push(k);
      }
    }
    const list = this.agents.filter(a => a.space === w.id && !this.nested.has(a.address)
      && !moved.has(a.address));
    if (!list.length && !labelled.size) return [];
    const direct = [];
    const grouped = new Map();
    for (const a of list) {
      const branch = this.panes.get(a.pane) ?? null;
      if (!branch || home.includes(branch)) direct.push(a);
      else {
        if (!grouped.has(branch)) grouped.set(branch, []);
        grouped.get(branch).push(a);
      }
    }
    const rows = [];
    for (const a of direct) rows.push(...this.agent(t, a, 1, moved));
    const branches = [...new Set([...grouped.keys(), ...labelled.keys()])]
      .sort((a, b) => a.localeCompare(b));
    for (const branch of branches) {
      rows.push(h_flex().id(`branch-${w.id}-${branch}`).h(24).pl(pad(1)).pr(8).gap(7).flex_none().items_center()
        .text_size(11.5).text_color(t.dim)
        .child(svg("mods/workspace-chrome/branch.svg").size(13).flex_none())
        .child(div().min_w(0).truncate().child(branch)));
      for (const a of grouped.get(branch) ?? []) rows.push(...this.agent(t, a, 2, moved));
      for (const k of labelled.get(branch) ?? []) {
        if (this.listed.has(k.terminal.address)) this.order.push(k.terminal.address);
        rows.push(this.helper(t, `branch-${w.id}-${branch}`, { ...k, lines: [] }, 2));
        for (const kid of this.family(k.terminal.address, moved)) {
          if (this.listed.has(kid.terminal.address)) this.order.push(kid.terminal.address);
          rows.push(this.helper(t, k.terminal.address, kid, 3));
        }
      }
    }
    return rows;
  }

  // Family rows under `parent`, dropping each moved helper and its own descendants:
  // they are drawn once, under the branch row they moved to.
  family(parent, moved) {
    const members = this.families.get(parent) ?? [];
    const skip = new Set();
    for (const k of members) {
      if (!moved.has(k.terminal.address)) continue;
      skip.add(k.terminal.address);
      for (const d of this.families.get(k.terminal.address) ?? []) skip.add(d.terminal.address);
    }
    return members.filter(k => !skip.has(k.terminal.address));
  }

  agent(t, a, level, moved = new Map()) {
    this.order.push(a.address);
    const members = this.family(a.address, moved);
    const choices = helperChoices();
    const forced = members.some(k => k.status === "blocked");
    // Until the person chooses, the layout's option decides; a helper that needs you always shows.
    const folded = (choices[a.address] ?? layoutOptions().helpers === "folded") && !forced;
    const helperStatus = members.reduce((top, kid) => urgency(kid.status) > urgency(top) ? kid.status : top, null);
    const toggle = (_e, cx) => {
      cx.stop_propagation();
      saveHelperChoices({ ...helperChoices(), [a.address]: !folded });
      cx.notify();
    };
    const pic = appIcon(a.program, 14, t);
    const row = h_flex().id(`agent-${a.address}`).h(26).pl(pad(level)).pr(8).gap(7).flex_none().items_center()
      .rounded(7).when(a.focused, el => el.bg(t.selected)).hover(s => s.bg(t.hover)).cursor_pointer()
      .tooltip([a.space_name, a.tab_name, a.pane_name].filter(Boolean).join(" · "))
      .on_click(() => run("agent.focus", { terminal: a.address }))
      .when(Boolean(pic), el => el.child(div().id(`agent-icon-${a.address}`).flex_none().child(pic)
        .when(members.length > 0 && !forced, icon => icon.on_click(toggle))))
      .child(div().flex_1().min_w(0).truncate().text_color(nameColor(t, a.status, a.focused))
        .child(a.pane_name || a.title || a.program?.name || a.address))
      .when(members.length > 0, el => el.child(h_flex().id(`helper-fold-${a.address}`).gap(2).flex_none().items_center()
        .text_size(11.5).text_color(folded ? t[helperStatus] ?? t.dim : t.dim)
        .when(!forced, btn => btn.h(18).px(3).rounded(4).cursor_pointer()
          .hover(s => s.bg(t.hover).text_color(t.foreground))
          .on_click(toggle).tooltip(folded ? "Show helpers" : "Hide helpers"))
        .child(svg(`mods/workspace-chrome/chevron-${folded ? "right" : "down"}.svg`).size(11))
        .when(folded, btn => btn.child(String(members.length)))))
      .child(mark(t, a.status));
    return folded ? [row] : [row, ...members.map(k => this.helper(t, a.address, k, level + 1))];
  }

  helper(t, parent, { terminal: k, status, lines }, level) {
    const pic = appIcon(k.program, 13, t);
    return h_flex().id(`helper-${parent}-${k.address}`).h(26).pl(pad(level)).pr(8).flex_none().items_center().rounded(7)
      .hover(s => s.bg(t.hover)).cursor_pointer()
      .on_click(() => run(this.listed.has(k.address) ? "pane.focus" : "terminal.peek", { terminal: k.address }))
      .children(lines.map(line => div().self_start().mt(-4).w(9).h(17).mr(4).flex_none()
        .when(Boolean(line), el => el.border_l(1.5).border_color(t.input))
        .when(line === "└" || line === "├", el => el.border_b(1.5).rounded_bl(6))))
      .when(Boolean(pic), el => el.child(div().mr(6).flex_none().child(pic)))
      .child(div().flex_1().min_w(0).truncate().text_color(nameColor(t, status, false)).child(k.name || k.template || k.program?.name || k.address))
      .child(mark(t, status));
  }

  publish() {
    setAgentOrder(this.order);
    this.order = [];
  }
}
