// SatTrack: the List tab on AG Grid Community (roadmap 2.4, D-105). The owner's design: round 13 of the options
// page, export B ("Export as a sheet") and a card per object on phones (13 Dec 2026).
//
// AG Grid draws the rows (virtual scroll, sort, resize). Everything the Community edition doesn't offer is here:
// - the list's search (an external filter) and three column filters, "Contains", "Show (any of)" and From / To,
//   whose rules match app/core/list_view.py exactly, so the export's "As filtered" writes the rows shown;
// - the header: the count, the search, Export and the ⋯ menu (Columns…, Copy the citation, Row height; on phones
//   Sort… in place of Columns and row height);
// - the active filters as chips, with Clear all;
// - the export sheet (side sheet on laptops, bottom sheet on phones): rows and columns, a preview of the file's first
//   lines from the server (POST /download/objects-preview), and the download (a form post, D-063);
// - a card per object on phones (one column, no sideways scroll);
// - a row or card opens the object on the globe with its card.
// Every data string goes in as text (React escapes it, and textContent elsewhere).
(function () {
  "use strict";
  var GRID = "satellite-list";
  var PHONE = "(max-width: 640px)";
  var dagfuncs = (window.dashAgGridFunctions = window.dashAgGridFunctions || {});
  var dagcomp = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});
  var MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  var ORBIT_ORDER = ["LEO", "MEO", "GSO", "GEO", "VHEO"];
  var TYPE_TOKEN = { "Payload": "--st-payload", "Rocket body": "--st-rocket", "Debris": "--st-debris" };
  // the columns the list can show, in order (app/core/list_view.py COLUMNS); Name is always shown
  var DATA_COLS = ["name", "id", "type", "status", "orbit", "alt", "owner", "cons", "op", "launch", "lat", "lon", "shape", "time"];
  var DEFAULT_SHOWN = ["name", "id", "type", "status", "orbit", "alt", "owner", "cons", "launch"];
  var ICONS = {
    search: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
    down: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>', cols: '<rect x="4" y="5" width="16" height="14" rx="1"/><path d="M10 5v14M15 5v14"/>',
    more: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
    cite: '<path d="M5 18c2-1 3-3 3-6H5V6h5v6c0 4-2 6-5 7zM14 18c2-1 3-3 3-6h-3V6h5v6c0 4-2 6-5 7z"/>',
    sort: '<path d="M7 4v16M4 17l3 3 3-3M17 20V4M14 7l3-3 3 3"/>',
  };
  var S = { q: "", vis: DEFAULT_SHOWN.slice(), dense: false, phone: false, rows: "filtered", cols: "shown", total: 0,
            api: null, opener: null, sheetOpener: null, previewTimer: 0, previewSeq: 0 };

  var $ = function (id) { return document.getElementById(id); };
  function lower(v) { return v === null || v === undefined ? "" : String(v).toLowerCase(); }
  function num(v, dp) { return Number(v).toLocaleString("en-GB", { minimumFractionDigits: dp, maximumFractionDigits: dp }).replace("-", "−"); }
  function dText(s) {
    if (!s) return "–";
    var p = String(s).split("-").map(Number);
    if (p.length === 1) return String(p[0]);
    if (p.length === 2) return MON[p[1] - 1] + " " + p[0];
    return p[2] + " " + MON[p[1] - 1] + " " + p[0];
  }
  function svg(name) {
    var s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "st-lg-svg");
    s.innerHTML = ICONS[name] || ""; return s;   // our own constant markup, never data
  }
  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") e.textContent = attrs[k];
      else if (k === "on") Object.keys(attrs.on).forEach(function (t) { e.addEventListener(t, attrs.on[t]); });
      else if (attrs[k] !== null && attrs[k] !== undefined && attrs[k] !== false) e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (k) { if (k !== null && k !== undefined) e.append(k); });
    return e;
  }
  function icons(root) {
    (root || document).querySelectorAll(".st-lg-ico[data-ico]:not([data-drawn])").forEach(function (s) {
      s.setAttribute("data-drawn", "1"); s.append(svg(s.getAttribute("data-ico")));
    });
  }

  // ---- the list's rules (the same as app/core/list_view.py) -------------------------------------------------------
  function searchPass(d, q) {
    return lower(d.name).indexOf(q) >= 0 || String(d.id).indexOf(q) >= 0 || lower(d.owner).indexOf(q) >= 0 ||
      lower(d.op).indexOf(q) >= 0 || lower(d.cons).indexOf(q) >= 0;   // the operator too (owner, 18 Dec 2026)
  }
  function rangeValue(key, v) {
    if (v === null || v === undefined || v === "") return null;
    return key === "launch" ? parseInt(String(v).slice(0, 4), 10) : Number(v);
  }
  function passes(key, model, v) {
    if (!model) return true;
    if (model.filterType === "contains") { var t = (model.text || "").trim().toLowerCase(); return !t || lower(v).indexOf(t) >= 0; }
    if (model.filterType === "anyOf") { return !model.values.length || model.values.indexOf(v === undefined ? null : v) >= 0; }
    var x = rangeValue(key, v), lo = model.from, hi = model.to;
    if (lo === null && hi === null) return true;
    return x !== null && !isNaN(x) && (lo === null || x >= lo) && (hi === null || x <= hi);
  }

  // ---- functions the grid calls (named in viz_table.py; dash-ag-grid parses them, no eval) ----------------------
  dagfuncs.stListSearchOn = function () { return S.q.trim() !== ""; };
  dagfuncs.stListSearchPass = function (params) { return searchPass(params.data, S.q.trim().toLowerCase()); };
  dagfuncs.stListCell = function (params) { var v = params.value; return v === null || v === undefined || v === "" ? "–" : String(v); };
  dagfuncs.stListNum = function (params, dp) { var v = params.value; return v === null || v === undefined ? "–" : num(v, dp); };
  dagfuncs.stListId = function (params) { var v = params.value; return v === null || v === undefined ? "–" : String(v); };
  dagfuncs.stListDate = function (params) { return dText(params.value); };
  dagfuncs.stListTime = function () {
    var t = $("list-download-time");
    return t && t.value ? t.value.replace("T", " ").replace("Z", " UTC") : null;
  };
  dagfuncs.stListTheme = function (ag) {
    return ag.themeQuartz.withParams({
      backgroundColor: "var(--st-panel)", foregroundColor: "var(--st-fg)", textColor: "var(--st-fg)",
      headerBackgroundColor: "var(--st-raised)", headerTextColor: "var(--st-muted)", headerFontWeight: 600,
      headerFontSize: 12, fontSize: 13, fontFamily: "inherit", borderColor: "var(--st-line)",
      rowBorder: { color: "var(--st-line)" }, columnBorder: false, wrapperBorder: false, wrapperBorderRadius: 0,
      rowHoverColor: "var(--st-hover)", oddRowBackgroundColor: "var(--st-panel)", accentColor: "var(--st-accent-hi)",
      chromeBackgroundColor: "var(--st-raised)", selectedRowBackgroundColor: "var(--st-accent-soft)",
      iconColor: "var(--st-muted)", cellHorizontalPadding: 10, browserColorScheme: "dark",
      tooltipBackgroundColor: "var(--st-raised)", tooltipTextColor: "var(--st-fg)", tooltipBorder: { color: "var(--st-control)" },
    });
  };

  // ---- custom components (React; dash-ag-grid wraps them) ----------------------------------------------------------
  // React is read when a component renders (Dash loads it; this file may run first)
  var R = {
    useRef: function (v) { return window.React.useRef(v); },
    useCallback: function (f, d) { return window.React.useCallback(f, d); },
    useState: function (v) { return window.React.useState(v); },
    useEffect: function (f, d) { return window.React.useEffect(f, d); },
  };
  var h = function () { return window.React.createElement.apply(window.React, arguments); };
  function dot(type) {
    return h("i", { className: "st-lg-dot", style: { background: "var(" + (TYPE_TOKEN[type] || "--st-muted") + ")" }, "aria-hidden": "true" });
  }
  dagcomp.StListName = function (props) {
    return h("span", { className: "st-lg-name" }, dot(props.data && props.data.type), props.value);
  };
  dagcomp.StListCard = function (props) {
    var d = props.data || {};
    var m1 = [d.type, d.orbit, d.status, "NORAD " + d.id].filter(Boolean).join(" · ");
    var m2 = [d.owner, d.cons, d.launch ? "launched " + dText(d.launch) : null].filter(Boolean).join(" · ");
    return h("div", { className: "st-lg-crd", title: "Show on the globe" },
      h("span", { className: "nm" }, dot(d.type), d.name),
      h("span", { className: "hk" }, d.alt === null || d.alt === undefined ? "–" : num(d.alt, 0) + " km"),
      h("span", { className: "m1" }, m1), m2 ? h("span", { className: "m2" }, m2) : null);
  };

  function filterHead(props, title) {
    return h("div", { className: "st-lg-ph" }, h("b", null, "Filter: " + title),
      h("button", { type: "button", className: "st-lg-x", "aria-label": "Close", onClick: closeFilters },
        h("svg", { viewBox: "0 0 24 24", className: "st-lg-svg", "aria-hidden": "true" }, h("path", { d: "M6 6l12 12M18 6L6 18" }))));
  }
  function closeFilters() {   // the grid's filter popup, wherever the focus is
    if (S.api && document.querySelector("#satellite-list .ag-popup")) { S.api.hidePopupMenu(); return true; }
    return false;
  }
  function filterFoot(props, label) {
    return h("div", { className: "st-lg-pf" },
      h("button", { type: "button", className: "lk", onClick: function () { props.onModelChange(null); } }, "Clear this filter"),
      h("span", { className: "small2" }, label));
  }
  function useGridFilter(key, modelRef) {
    var hook = window.dash_ag_grid && window.dash_ag_grid.useGridFilter;
    var doesFilterPass = R.useCallback(function (p) {
      var model = p && p.model !== undefined ? p.model : modelRef.current;
      return passes(key, model, p.node.data[key]);
    }, [key]);
    if (hook) hook({ doesFilterPass: doesFilterPass });
  }
  dagcomp.StListAnyOf = function (props) {
    var key = props.column.getColId(), model = props.model, ref = R.useRef(model);
    ref.current = model;
    useGridFilter(key, ref);
    var picked = model ? model.values : [];
    var counts = new Map();
    props.api.forEachNode(function (n) { var v = n.data[key]; v = v === undefined ? null : v; counts.set(v, (counts.get(v) || 0) + 1); });
    var values = Array.from(counts.keys()).sort(function (a, b) {
      if (a === null) return 1; if (b === null) return -1;
      if (key === "orbit") return ORBIT_ORDER.indexOf(a) - ORBIT_ORDER.indexOf(b);
      return a < b ? -1 : a > b ? 1 : 0;
    });
    picked.forEach(function (v) { if (values.indexOf(v) < 0) values.push(v); });   // picked, now with no rows
    var toggle = function (v) {
      var next = picked.indexOf(v) >= 0 ? picked.filter(function (x) { return x !== v; }) : picked.concat([v]);
      props.onModelChange(next.length ? { filterType: "anyOf", values: next } : null);
    };
    return h("div", { className: "st-lg-filter" }, filterHead(props, props.colDef.headerName),
      h("div", { className: "st-lg-pb" },
        h("p", { className: "st-lg-lab" }, "Show (any of)"),
        h("div", { className: "st-lg-seg" + (values.length > 3 ? " wrap3" : ""), role: "group", "aria-label": props.colDef.headerName },
          values.map(function (v) {
            return h("button", { key: String(v), type: "button", className: "st-lg-segb", "aria-pressed": String(picked.indexOf(v) >= 0),
              onClick: function () { toggle(v); } }, v === null ? "– (none)" : v, h("small", null, (counts.get(v) || 0).toLocaleString("en-GB")));
          })),
        filterFoot(props, "Pick one or more")));
  };
  dagcomp.StListContains = function (props) {
    var key = props.column.getColId(), model = props.model, ref = R.useRef(model);
    ref.current = model;
    useGridFilter(key, ref);
    return h("div", { className: "st-lg-filter" }, filterHead(props, props.colDef.headerName),
      h("div", { className: "st-lg-pb" },
        h("label", null, h("span", { className: "st-lg-lab" }, "Contains"),
          h("input", { className: "st-lg-in", type: "text", value: model ? model.text : "", placeholder: "Contains…", maxLength: 100,
            "aria-label": props.colDef.headerName + " contains",
            onChange: function (e) { var t = e.target.value; props.onModelChange(t.trim() ? { filterType: "contains", text: t } : null); } })),
        filterFoot(props, "Upper or lower case")));
  };
  dagcomp.StListRange = function (props) {
    var key = props.column.getColId(), model = props.model, ref = R.useRef(model), year = !!(props.colDef.filterParams || {}).year;
    ref.current = model;
    useGridFilter(key, ref);
    var draft = R.useState({ from: model && model.from !== null ? String(model.from) : "", to: model && model.to !== null ? String(model.to) : "" });
    var d = draft[0], setD = draft[1];
    R.useEffect(function () { if (!model) setD({ from: "", to: "" }); }, [model]);
    var set = function (end, text) {
      var next = Object.assign({}, d); next[end] = text; setD(next);
      var parse = function (t) { var n = t.trim() === "" ? null : Number(t); return n === null || isNaN(n) ? null : n; };
      var lo = parse(next.from), hi = parse(next.to);
      props.onModelChange(lo === null && hi === null ? null : { filterType: "range", from: lo, to: hi });
    };
    var box = function (end, label) {
      return h("label", null, h("span", { className: "st-lg-lab" }, label),
        h("input", { className: "st-lg-in", type: "number", inputMode: "decimal", value: d[end], placeholder: label,
          "aria-label": props.colDef.headerName + " " + label.toLowerCase(), onChange: function (e) { set(end, e.target.value); } }));
    };
    return h("div", { className: "st-lg-filter" }, filterHead(props, props.colDef.headerName),
      h("div", { className: "st-lg-pb" },
        h("div", { className: "st-lg-two" }, box("from", year ? "From year" : "From"), box("to", year ? "To year" : "To")),
        filterFoot(props, "Both ends included")));
  };

  // ---- the header, chips and count --------------------------------------------------------------------------------
  function label(key) {
    var c = S.api && S.api.getColumn(key);
    return c ? c.getColDef().headerName : key;
  }
  function chipText(key, m) {
    if (m.filterType === "contains") return label(key) + ": " + m.text.trim();
    if (m.filterType === "anyOf") return label(key) + ": " + m.values.map(function (v) { return v === null ? "–" : v; }).join(", ");
    return label(key) + ": " + (m.from === null ? "…" : m.from) + " to " + (m.to === null ? "…" : m.to);
  }
  function setSearch(text) {
    S.q = text; var inp = $("list-search");
    if (inp && inp.value !== text) {   // a Dash input: change it through Dash so React keeps the same value
      if (window.dash_clientside && window.dash_clientside.set_props) window.dash_clientside.set_props("list-search", { value: text });
      else inp.value = text;
    }
    var clr = $("list-search-clear"); if (clr) clr.hidden = !text;
    var box = inp && inp.closest(".st-lg-search"); if (box) box.classList.toggle("has-text", !!text);
    if (S.api) S.api.onFilterChanged();
  }
  // The search box's hint: the longest that fits whole in the box as it is now (owner, 18 Dec 2026: no cut-off
  // words); the box's title and label always name every field searched.
  var HINTS = ["Name, NORAD id, owner, operator", "Name, ID, owner, operator", "Search the list"];
  function fitHint() {
    var inp = $("list-search"); if (!inp || !inp.clientWidth) return;
    var cs = getComputedStyle(inp), ctx = fitHint.ctx || (fitHint.ctx = document.createElement("canvas").getContext("2d"));
    ctx.font = cs.fontStyle + " " + cs.fontWeight + " " + cs.fontSize + " " + cs.fontFamily;
    var room = inp.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    var hint = HINTS.find(function (t) { return ctx.measureText(t).width <= room; }) || HINTS[HINTS.length - 1];
    if (inp.placeholder !== hint) inp.placeholder = hint;
  }
  S.fitHint = fitHint;
  window.addEventListener("resize", fitHint);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitHint);
  function refresh() {
    var api = S.api; if (!api) return;
    var n = api.getDisplayedRowCount(), count = $("list-count");
    if (count) {
      count.textContent = "";
      count.append(el("b", { text: n.toLocaleString("en-GB") }), " of " + S.total.toLocaleString("en-GB"),
        el("span", { class: "w", text: S.total === 1 ? " object" : " objects" }));
    }
    var chips = $("list-chips"); if (!chips) return;
    var list = [];
    if (S.q.trim()) list.push(["Search: " + S.q.trim(), function () { setSearch(""); }]);
    var fm = api.getFilterModel() || {};
    DATA_COLS.forEach(function (k) {
      if (fm[k]) list.push([chipText(k, fm[k]), function () { api.setColumnFilterModel(k, null).then(function () { api.onFilterChanged(); }); }]);
    });
    // drawn again only when they change: the grid also reports an update when no filter did, and one between a
    // press and its release would take the button away and lose the click
    var said = JSON.stringify(list.map(function (c) { return c[0]; }));
    if (chips.said !== said || chips.grid !== api) {
      chips.said = said; chips.grid = api;
      chips.textContent = "";
      chips.hidden = list.length === 0;
      list.forEach(function (c) {
        chips.append(el("span", { class: "st-lg-chip" }, [c[0], el("button", { type: "button", "aria-label": "Remove " + c[0], on: { click: c[1] } }, [svg("x")])]));
      });
      if (list.length > 1) chips.append(el("button", { type: "button", class: "clear", text: "Clear all",
        on: { click: function () { S.setFilterModel(null); setSearch(""); } } }));
    }
    var sheet = $("list-sheet"); if (sheet && !sheet.hidden) fillSheet();
  }

  // ---- popovers: the ⋯ menu, Columns, Sort ------------------------------------------------------------------------
  function closePop() {
    var pop = $("list-pop"); if (!pop || pop.hidden) return;
    pop.hidden = true;
    if (S.opener) { S.opener.setAttribute("aria-expanded", "false"); S.opener.focus({ preventScroll: true }); }
  }
  function openPop(btn, build) {
    var pop = $("list-pop"), card = $("list-card");
    pop.textContent = ""; build(pop); pop.hidden = false;
    S.opener = btn; btn.setAttribute("aria-expanded", "true");
    var cr = card.getBoundingClientRect(), br = btn.getBoundingClientRect();
    pop.style.top = (br.bottom - cr.top + 4) + "px";
    var w = pop.offsetWidth;
    pop.style.left = Math.max(8, Math.min(br.right - cr.left - w, cr.width - w - 8)) + "px";
    pop.style.maxHeight = Math.max(160, cr.height - (br.bottom - cr.top) - 12) + "px";
    var f = pop.querySelector("button:not([disabled]), input"); if (f) f.focus({ preventScroll: true });
  }
  function seg(items, cur, set) {
    return el("div", { class: "st-lg-seg", role: "group" }, items.map(function (it) {
      return el("button", { type: "button", class: "st-lg-segb", "aria-pressed": String(cur === it[0]), text: it[1],
        on: { click: function () { set(it[0]); } } });
    }));
  }
  function setDense(dense) {
    S.dense = dense;
    if (!S.phone && S.api) { S.api.setGridOption("rowHeight", dense ? 28 : 36); S.api.resetRowHeights(); }
    $("list-card").classList.toggle("dense", dense);
  }
  function menu(pop) {
    var items = [];
    if (S.phone) items.push(el("button", { type: "button", on: { click: function () { var o = S.opener; closePop(); openPop(o, sortPanel); } } }, [svg("sort"), "Sort…"]));
    else items.push(el("button", { type: "button", id: "list-columns", on: { click: function () { var o = S.opener; closePop(); openPop(o, colsPanel); } } }, [svg("cols"), "Columns…"]));
    items.push(el("button", { type: "button", id: "list-copy-cite", on: { click: function () { closePop(); copyCite(); } } }, [svg("cite"), "Copy the citation"]));
    pop.append(el("div", { class: "st-lg-mi", role: "menu" }, items));
    if (!S.phone) {
      var box = el("div", { class: "mrow" }, [el("p", { class: "st-lg-lab", text: "Row height" })]);
      var draw = function () { var old = box.querySelector(".st-lg-seg"); if (old) old.remove();
        box.append(seg([[false, "Comfortable"], [true, "Compact"]], S.dense, function (v) { setDense(v); draw(); })); };
      draw(); pop.querySelector(".st-lg-mi").append(box);
    }
  }
  function setVisible(vis) {
    S.vis = DATA_COLS.filter(function (k) { return vis.indexOf(k) >= 0 || k === "name"; });
    if (S.api && !S.phone) {
      S.api.setColumnsVisible(DATA_COLS.filter(function (k) { return S.vis.indexOf(k) >= 0; }), true);
      S.api.setColumnsVisible(DATA_COLS.filter(function (k) { return S.vis.indexOf(k) < 0; }), false);
    }
  }
  function colsPanel(pop) {
    var list = el("div", { class: "st-lg-cols", role: "group", "aria-label": "Columns shown" });
    var draw = function () {
      list.textContent = "";
      DATA_COLS.forEach(function (k) {
        var on = S.vis.indexOf(k) >= 0, pinned = k === "name";
        list.append(el("button", { type: "button", "aria-pressed": String(on), disabled: pinned ? "disabled" : null, "data-col": k,
          on: { click: function () { setVisible(on ? S.vis.filter(function (x) { return x !== k; }) : S.vis.concat([k])); draw(); } } },
          [el("span", { text: label(k) }), el("small", { text: pinned ? "always shown" : on ? "shown" : "hidden" })]));
      });
    };
    draw();
    pop.append(el("div", { class: "st-lg-ph" }, [el("b", { text: "Columns" }),
      el("button", { type: "button", class: "st-lg-x", "aria-label": "Close", on: { click: closePop } }, [svg("x")])]),
      el("div", { class: "st-lg-pb" }, [list, el("div", { class: "st-lg-pf" }, [
        el("button", { type: "button", class: "lk", text: "Reset columns", on: { click: function () { setVisible(DEFAULT_SHOWN); setDense(false); draw(); } } }),
        el("span", { class: "small2", text: "Shown columns go in the export" })])]));
  }
  function sortPanel(pop) {
    var cur = (S.api.getColumnState() || []).filter(function (c) { return c.sort; })[0] || { colId: "name", sort: "asc" };
    var opts = [["name", "asc", "Name, A to Z"], ["alt", "asc", "Height, lowest first"], ["alt", "desc", "Height, highest first"],
      ["launch", "desc", "Launched, newest first"], ["id", "asc", "NORAD id"]];
    pop.append(el("div", { class: "st-lg-ph" }, [el("b", { text: "Sort the list" }),
      el("button", { type: "button", class: "st-lg-x", "aria-label": "Close", on: { click: closePop } }, [svg("x")])]),
      el("div", { class: "st-lg-pb" }, [el("div", { class: "st-lg-cols", role: "group", "aria-label": "Sort by" }, opts.map(function (o) {
        return el("button", { type: "button", "aria-pressed": String(cur.colId === o[0] && cur.sort === o[1]),
          on: { click: function () { S.api.applyColumnState({ state: [{ colId: o[0], sort: o[1] }], defaultState: { sort: null } }); closePop(); } } },
          [el("span", { text: o[2] })]);
      })), el("p", { class: "st-lg-lab", text: "Type, orbit and owner: the Filter panel. Column filters: a wider screen." })]));
  }
  function toast(text) {
    var t = $("list-toast"); if (!t) return;
    t.textContent = text; t.hidden = false; clearTimeout(t._h);
    t._h = setTimeout(function () { t.hidden = true; }, 2600);
  }
  function copyCite() {
    var text = $("list-more").getAttribute("data-cite");
    var done = function () { toast("Citation copied"); }, fail = function () { toast("Could not copy: " + text); };
    try { navigator.clipboard.writeText(text).then(done, fail); } catch (e) { fail(); }
  }

  // ---- the export sheet -------------------------------------------------------------------------------------------
  function listState() {
    return { search: S.q, filters: S.api ? S.api.getFilterModel() || {} : {},
             columns: S.cols === "shown" ? S.vis.slice() : null, rows: S.rows };
  }
  function fillSheet() {
    var whole = Number(($("list-whole") || {}).value || 0), shown = S.api ? S.api.getDisplayedRowCount() : 0;
    var set = function (id, t) { var e = $(id); if (e) e.textContent = t; };
    set("list-rows-filtered-n", shown.toLocaleString("en-GB") + " rows");
    set("list-rows-all-n", whole.toLocaleString("en-GB") + " rows");
    var unplaced = Number(($("list-unplaced") || {}).value || 0), note = $("list-unplaced-note");
    if (note) {   // owner, 18 Dec 2026: "Whole list" keeps the objects without a position, and says so
      var one = unplaced === 1;
      note.textContent = unplaced > 0 ? "Whole list includes " + unplaced.toLocaleString("en-GB") +
        (one ? " object" : " objects") + " without a current position (not in the list; " +
        (one ? "its" : "their") + " position columns are empty)." : "";
      note.hidden = !(unplaced > 0);
    }
    set("list-cols-shown-n", S.vis.length + " columns");
    set("list-cols-all-n", "every field");
    document.querySelectorAll("#list-sheet [data-seg]").forEach(function (b) {
      var cur = b.getAttribute("data-seg") === "rows" ? S.rows : S.cols;
      b.setAttribute("aria-pressed", String(b.getAttribute("data-v") === cur));
    });
    $("list-download-list").value = JSON.stringify(listState());
    clearTimeout(S.previewTimer);
    S.previewTimer = setTimeout(preview, 200);
  }
  function preview() {
    var form = $("list-download-form"), pre = $("list-preview");
    if (!form || !$("list-download-spec").value) { pre.textContent = "Nothing to export: the Filter panel selects no objects."; return; }
    var seq = ++S.previewSeq;
    fetch(form.getAttribute("data-preview"), { method: "POST", body: new URLSearchParams(new FormData(form)), credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (doc) {
        if (seq !== S.previewSeq) return;
        pre.textContent = "";
        var header = doc.lines.length - Math.min(3, doc.rows) - 1;
        doc.lines.forEach(function (line, i) {
          pre.append(el("span", { class: i < header ? "n" : i === header ? "hd" : null, text: line }), "\n");
        });
        if (doc.rows > 3) pre.append(el("span", { class: "n", text: "…" }));
        $("list-download-label").textContent = "Download CSV · " + doc.rows.toLocaleString("en-GB") + " rows, " + doc.columns + " columns";
        $("list-file-name").textContent = doc.file_name;
        $("list-cols-all-n").textContent = (S.cols === "all" ? doc.columns : 80) + " fields";
      })
      .catch(function () { if (seq === S.previewSeq) pre.textContent = "The preview could not load. The download still works."; });
  }
  function openSheet(btn) {
    closePop(); S.sheetOpener = btn;
    $("list-scrim").hidden = false; $("list-sheet").hidden = false;
    $("list-card").classList.add("sheet-open");
    fillSheet();
    $("list-sheet-title").focus({ preventScroll: true });
  }
  function closeSheet() {
    var sheet = $("list-sheet"); if (!sheet || sheet.hidden) return;
    sheet.hidden = true; $("list-scrim").hidden = true; $("list-card").classList.remove("sheet-open");
    if (S.sheetOpener) S.sheetOpener.focus({ preventScroll: true });
  }

  // ---- phones: a card per object ----------------------------------------------------------------------------------
  function setPhone(on) {
    S.phone = on; var api = S.api; if (!api) return;
    closePop();
    if (on) {
      api.setColumnsVisible(DATA_COLS, false); api.setColumnsVisible(["card"], true);
      api.setGridOption("headerHeight", 0); api.setGridOption("rowHeight", 66);
    } else {
      api.setColumnsVisible(["card"], false); setVisible(S.vis);
      api.setGridOption("headerHeight", 38); api.setGridOption("rowHeight", S.dense ? 28 : 36);
    }
    api.resetRowHeights();
    $("list-card").classList.toggle("phone", on);
    $("list-more").title = on ? "More: sort, citation" : "More: columns, row height, citation";
  }

  // ---- a row opens the object on the globe ------------------------------------------------------------------------
  function openOnGlobe(id) {
    id = Number(id); if (!id) return;
    if (window.sattrackDid) window.sattrackDid("satellite_opened_list");
    if (window.dash_clientside && window.dash_clientside.set_props) window.dash_clientside.set_props("sat-viz-tabs", { active_tab: "globe" });
    var tries = 0;
    var go = function () {
      var v = window.sattrackViewer, globe = $("globe");
      if (v && v.ready && v.selectSatcat && globe && globe.offsetParent !== null) { v.selectSatcat(id, { fly: true }); return; }
      if (v && v.failure) return;   // no globe on this device: the list stays the way in (the tab already switched)
      if (++tries < 150) { requestAnimationFrame(go); return; }
      location.hash = "v=1&sat=" + id;   // the globe isn't ready yet: it reads the link when it is
    };
    requestAnimationFrame(go);
  }

  // ---- wiring -----------------------------------------------------------------------------------------------------
  function setup(api) {
    if (S.api === api) return;
    S.api = api;
    // Only the visitor changes the filters. dash-ag-grid reports every filter change to Dash as its filterModel property,
    // gets it back a moment later and sets it on the grid again; a filter typed or cleared in between was put back to how
    // it stood before. So its calls do nothing, and Clear all uses the grid's own function, kept here.
    S.setFilterModel = api.setFilterModel.bind(api);
    api.setFilterModel = function () {};
    var count = function () { var n = 0; api.forEachNode(function () { n++; }); S.total = n; };
    api.addEventListener("rowDataUpdated", function () { count(); refresh(); });
    api.addEventListener("filterChanged", refresh);
    api.addEventListener("modelUpdated", refresh);
    api.addEventListener("rowClicked", function (e) { if (e.data) openOnGlobe(e.data.id); });
    api.addEventListener("cellKeyDown", function (e) {
      if (e.event && e.event.key === "Enter" && e.data) { e.event.preventDefault(); openOnGlobe(e.data.id); }
    });
    var mq = window.matchMedia(PHONE);
    setPhone(mq.matches);
    if (!S.mqBound) { S.mqBound = true; mq.addEventListener("change", function (e) { setPhone(e.matches); }); }
    if (S.rows_ !== undefined) api.setGridOption("rowData", S.rows_);
    count(); refresh(); fitHint();
  }
  // The rows come from the server through a store (list-rows), not as a grid prop, so the page's callbacks never
  // name the grid, which only exists once its script has loaded (app/core/lazy_grid.py). Kept for a grid placed later.
  S.setRows = function (rows) {
    S.rows_ = rows || [];
    if (S.api && !S.api.isDestroyed()) S.api.setGridOption("rowData", S.rows_);
    else {   // the grid's script is still loading: the header's count shows at once
      var n = S.rows_.length, c = $("list-count");
      if (c) {
        c.textContent = "";
        c.append(el("b", { text: n.toLocaleString("en-GB") }), " of " + n.toLocaleString("en-GB"),
          el("span", { class: "w", text: n === 1 ? " object" : " objects" }));
      }
    }
  };
  function connect() {
    var el = $(GRID);
    if (!el || !window.dash_ag_grid || !window.dash_ag_grid.getApiAsync) return false;
    if (S.connecting && S.gridEl === el) return true;
    S.gridEl = el;   // a new grid (the tracker drawn again after another page): connect to it
    S.connecting = true;
    var retry = function (ms) { S.connecting = false; S.gridEl = null; setTimeout(connect, ms); };
    window.dash_ag_grid.getApiAsync(GRID).then(function (api) {
      if (api.isDestroyed()) retry(200); else setup(api);   // the old grid's, not yet forgotten
    }, function () { retry(500); });
    return true;
  }

  document.addEventListener("input", function (e) {
    if (e.target && e.target.id === "list-search") setSearch(e.target.value);
  });
  document.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target.closest("button, #list-scrim") : null;
    if (!t) return;
    if (t.id === "list-search-clear") { setSearch(""); $("list-search").focus(); }
    else if (t.id === "list-export-open") openSheet(t);
    else if (t.id === "list-sheet-close" || t.id === "list-scrim") closeSheet();
    else if (t.id === "list-more") { var pop = $("list-pop"); if (!pop.hidden && S.opener === t) closePop(); else { closePop(); openPop(t, menu); } }
    else if (t.hasAttribute && t.hasAttribute("data-seg") && t.closest("#list-sheet")) {
      if (t.getAttribute("data-seg") === "rows") S.rows = t.getAttribute("data-v"); else S.cols = t.getAttribute("data-v");
      fillSheet();
    }
  });
  document.addEventListener("pointerdown", function (e) {
    var pop = $("list-pop");
    if (pop && !pop.hidden && !pop.contains(e.target) && !(S.opener && S.opener.contains(e.target))) closePop();
  });
  document.addEventListener("keydown", function (e) {
    var sheet = $("list-sheet");
    if (e.key === "Escape") {
      if (closeFilters()) e.preventDefault();
      else if (sheet && !sheet.hidden) { closeSheet(); e.preventDefault(); }
      else if ($("list-pop") && !$("list-pop").hidden) { closePop(); e.preventDefault(); }
    } else if (e.key === "Tab" && sheet && !sheet.hidden) {   // keep the focus in the sheet while it's open
      var f = Array.prototype.filter.call(sheet.querySelectorAll("button, [tabindex='-1']"), function (x) { return x.offsetParent !== null; });
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && (document.activeElement === first || !sheet.contains(document.activeElement))) { last.focus(); e.preventDefault(); }
      else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
    }
  }, true);   // capture: the grid stops Escape inside its popups
  document.addEventListener("submit", function (e) {
    if (e.target && e.target.id === "list-download-form") $("list-download-list").value = JSON.stringify(listState());
  }, true);

  // Dash draws the page after this file runs: wait for the grid, draw the icons
  var obs = new MutationObserver(function () {
    icons();
    // a grid not yet connected, or a new one (the tracker drawn again after another page, without a reload)
    var el = $(GRID);
    if (el && (!S.api || S.gridEl !== el)) connect();
    var inp = $("list-search");
    if (inp && inp !== S.searchEl && inp.clientWidth) { S.searchEl = inp; fitHint(); }
  });
  function start() { obs.observe(document.body, { childList: true, subtree: true }); icons(); connect(); }
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
  window.sattrackList = S;   // for the browser tests
})();
