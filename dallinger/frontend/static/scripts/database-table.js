/**
 * Column menus and filters for the dashboard's database tables.
 *
 * Selecting a column's name opens a menu, which sorts by the column, hides it
 * or filters it. A filter is either a list of values to show or a text that the
 * value must contain, as in Experiment.table_data. The server filters and
 * counts, so the menu asks for a column's values only when it opens.
 *
 * The page keeps the search, sorting, filters and hidden columns in the part of
 * its address after "#". They survive a reload, which follows each action on
 * selected rows, and can be shared as a link.
 */
(function (root) {
  "use strict";

  /** Reads the view from the address, without columns that the table lacks. */
  function readView(hash, columns) {
    const params = new URLSearchParams(hash.replace(/^#/, ""));
    const known = (name) => columns.includes(name);
    let filters = {};
    try {
      filters = JSON.parse(params.get("filters") || "{}") || {};
    } catch (error) {
      console.warn("Ignoring unreadable filters in the address", error);
    }
    const [column, direction] = (params.get("sort") || "").split(/:(?=\w+$)/);
    return {
      search: params.get("search") || "",
      sort: known(column) ? { column, direction: direction === "desc" ? "desc" : "asc" } : null,
      filters: Object.fromEntries(
        Object.entries(filters).filter(([name, wanted]) => {
          const valid = Array.isArray(wanted)
            ? wanted.every((value) => typeof value === "string")
            : typeof wanted === "string";
          return known(name) && valid && wanted.length > 0;
        })
      ),
      hidden: params.getAll("hidden").filter(known),
    };
  }

  /** The counterpart of readView; an empty string for the default view. */
  function writeView(view) {
    const params = new URLSearchParams();
    if (view.search) params.set("search", view.search);
    if (view.sort) params.set("sort", `${view.sort.column}:${view.sort.direction}`);
    if (Object.keys(view.filters).length) params.set("filters", JSON.stringify(view.filters));
    view.hidden.forEach((name) => params.append("hidden", name));
    const text = params.toString();
    return text && `#${text}`;
  }

  /** A filter in words, such as "type: node, source". */
  function describeFilter(name, wanted) {
    if (typeof wanted === "string") return `${name} contains “${wanted}”`;
    if (wanted.length > 3) return `${name}: ${wanted.length} values`;
    return `${name}: ${wanted.map((value) => value || "(empty)").join(", ")}`;
  }

  function element(tag, attributes = {}, ...children) {
    const node = document.createElement(tag);
    Object.entries(attributes).forEach(([name, value]) => {
      if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
      else if (value === true) node.setAttribute(name, "");
      else if (value !== false && value !== null) node.setAttribute(name, value);
    });
    node.append(...children);
    return node;
  }

  function icon(name, path) {
    const holder = document.createElement("span");
    holder.className = `column-icon column-icon-${name}`;
    holder.setAttribute("aria-hidden", "true");
    holder.innerHTML = `<svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor"><path d="${path}"/></svg>`;
    return holder;
  }

  const FUNNEL = "M1.5 2h13a.5.5 0 0 1 .4.8L10 9.2V14a.5.5 0 0 1-.7.5l-3-1.4A.5.5 0 0 1 6 12.6V9.2L1.1 2.8A.5.5 0 0 1 1.5 2z";
  const ARROW = "M8 2.5l4.5 5H9.25v6h-2.5v-6H3.5z";
  const CHEVRON = "M3.5 5.5h9L8 11z";

  /**
   * Creates the DataTable with its column menus.
   *
   * @param {string} selector - The table.
   * @param {Object} options - DataTables options. A column with `orderable` or
   *   `searchable` set to false cannot be sorted or filtered.
   * @returns The DataTables API of the table.
   */
  function create(selector, options) {
    const names = options.columns.map((column) => column.name || column.data);
    const canSort = options.columns.map((column) => column.orderable !== false);
    const canFilter = options.columns.map((column) => column.searchable !== false);
    const view = readView(root.location.hash, names);

    options.columns.forEach((column, index) => {
      // The menu sorts, so a click on the name must not.
      column.orderable = false;
      column.visible = !view.hidden.includes(names[index]);
    });
    if (view.sort) options.order = [[names.indexOf(view.sort.column), view.sort.direction]];
    options.search = { search: view.search };
    options.language = { search: "", searchPlaceholder: "Search all columns", ...options.language };
    options.ajax.data = (data) => {
      data.column_filters = JSON.stringify(view.filters);
    };

    const table = root.jQuery(selector).DataTable(options);
    const wrapper = table.table().container();
    const summary = wrapper.querySelector(".database-filters");
    const menu = element("div", { class: "column-menu", popover: "auto", role: "dialog" });
    document.body.append(menu);
    wrapper.querySelector(".dataTables_filter input").setAttribute("aria-label", "Search all columns");

    // ------------------------------------------------------------ The view

    function show({ redraw = true } = {}) {
      root.history.replaceState(null, "", writeView(view) || root.location.pathname + root.location.search);
      showSummary();
      if (redraw) table.draw();
      else markHeaders();
    }

    /** Marks sorted and filtered columns. Each draw of DataTables resets aria-sort. */
    function markHeaders() {
      names.forEach((name, index) => {
        const header = table.column(index).header();
        const filter = view.filters[name];
        header.classList.toggle("column-filtered", Boolean(filter));
        header.querySelector(".column-button").title = filter ? describeFilter(name, filter) : "";
        if (view.sort && view.sort.column === name) {
          header.setAttribute("aria-sort", view.sort.direction === "desc" ? "descending" : "ascending");
        } else {
          header.removeAttribute("aria-sort");
        }
      });
    }

    function setFilter(name, wanted) {
      if (wanted && wanted.length) view.filters[name] = wanted;
      else delete view.filters[name];
      show();
    }

    function clearAll() {
      view.filters = {};
      view.search = "";
      table.search("");
      show();
    }

    function showHidden() {
      view.hidden = [];
      table.columns().visible(true);
      show({ redraw: false });
    }

    /** The filters above the table, each with a button that removes it. */
    function showSummary() {
      const filters = Object.entries(view.filters).map(([name, wanted]) => {
        const text = describeFilter(name, wanted);
        return element(
          "button",
          {
            type: "button",
            class: "btn btn-sm btn-secondary database-filter",
            "aria-label": `Remove filter ${text}`,
            onclick: () => setFilter(name, null),
          },
          element("span", {}, text),
          element("span", { "aria-hidden": "true" }, "×")
        );
      });
      const buttons = [];
      if (filters.length || view.search) {
        buttons.push(
          element("button", { type: "button", class: "btn btn-sm btn-link", id: "clear-filters", onclick: clearAll }, "Clear all filters")
        );
      }
      if (view.hidden.length) {
        const label = view.hidden.length === 1 ? "Show 1 hidden column" : `Show ${view.hidden.length} hidden columns`;
        buttons.push(element("button", { type: "button", class: "btn btn-sm btn-link", onclick: showHidden }, label));
      }
      summary.replaceChildren(...filters, ...buttons);
    }

    // ------------------------------------------------------ The column menu

    let opened = null;
    let request = 0;

    // Not with fetch, which fails if the page's address contains the login.
    function fetchValues(name, search) {
      return root.jQuery.post(options.ajax.url, {
        values_of: name,
        value_search: search,
        column_filters: JSON.stringify(view.filters),
        "search[value]": view.search,
      });
    }

    /** The part of the menu that filters, which asks the server for the values. */
    function filterSection(name) {
      const input = element("input", {
        type: "search",
        class: "form-control form-control-sm",
        placeholder: "Search values",
        "aria-label": `Search the values of ${name}`,
      });
      const list = element("div", { class: "column-menu-values", role: "group", "aria-label": `Values of ${name}` });
      const note = element("p", { class: "column-menu-note", role: "status" }, "Loading…");
      const contains = element("button", { type: "button", class: "column-menu-item", hidden: true });

      const selected = () => (Array.isArray(view.filters[name]) ? view.filters[name] : []);

      function option({ value, label, count }) {
        const box = element("input", {
          type: "checkbox",
          class: "form-check-input",
          onchange: () => {
            const others = selected().filter((other) => other !== value);
            setFilter(name, box.checked ? [...others, value] : others);
          },
        });
        box.checked = selected().includes(value);
        return element(
          "label",
          { title: label },
          box,
          element("span", { class: label ? "column-menu-label" : "column-menu-label column-menu-empty" }, label || "(empty)"),
          element("span", { class: "column-menu-count" }, count.toLocaleString())
        );
      }

      async function load() {
        const current = ++request;
        const search = input.value.trim();
        contains.hidden = !search;
        contains.textContent = `Rows that contain “${search}”`;
        let answer;
        try {
          answer = await fetchValues(name, search);
        } catch (error) {
          console.error("Could not load the values of", name, error);
          if (current === request) note.textContent = "The values could not be loaded.";
          return;
        }
        if (current !== request) return;
        const { values, more } = answer;
        if (!search) {
          // Keep a selected value in reach if no other filter leaves it.
          const listed = new Set(values.map(({ value }) => value));
          selected()
            .filter((value) => !listed.has(value))
            .forEach((value) => values.push({ value, label: value, count: 0 }));
        }
        const collator = new Intl.Collator(undefined, { numeric: true });
        values.sort((a, b) => collator.compare(a.label, b.label));
        list.replaceChildren(...values.map(option));
        if (more) note.textContent = "Only the most common values are listed. Search to find others.";
        else note.textContent = values.length ? "" : "No values";
      }

      function filterByText() {
        const search = input.value.trim();
        if (!search) return;
        setFilter(name, search);
        menu.hidePopover();
      }

      let timer;
      input.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(load, 200);
      });
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") filterByText();
      });
      contains.addEventListener("click", filterByText);
      load();
      return [input, contains, list, note];
    }

    function item(label, onclick, attributes = {}) {
      const act = () => {
        onclick();
        menu.hidePopover();
      };
      return element("button", { type: "button", class: "column-menu-item", onclick: act, ...attributes }, label);
    }

    function sortItem(name, label, direction) {
      const active = Boolean(view.sort && view.sort.column === name && view.sort.direction === direction);
      const sort = () => {
        view.sort = active ? null : { column: name, direction };
        table.order(view.sort ? [names.indexOf(name), direction] : []);
        show();
      };
      return item(label, sort, { "aria-pressed": String(active) });
    }

    function hide(name) {
      view.hidden.push(name);
      table.column(names.indexOf(name)).visible(false);
      show({ redraw: false });
    }

    function open(index, button) {
      const name = names[index];
      const parts = [];
      if (canSort[index]) {
        parts.push(sortItem(name, "Sort ascending", "asc"), sortItem(name, "Sort descending", "desc"));
      }
      parts.push(item("Hide column", () => hide(name)));
      if (name in view.filters) parts.push(item("Clear filter", () => setFilter(name, null)));
      const filter = canFilter[index] ? filterSection(name) : [];
      menu.setAttribute("aria-label", `Column ${name}`);
      menu.replaceChildren(element("div", { class: "column-menu-items" }, ...parts), ...filter);

      menu.showPopover();
      if (opened) opened.setAttribute("aria-expanded", "false");
      opened = button;
      button.setAttribute("aria-expanded", "true");
      placeMenu();
      // On a touch screen, focus would bring up the keyboard unasked.
      if (filter.length && root.matchMedia("(pointer: fine)").matches) {
        filter[0].focus({ preventScroll: true });
      }
    }

    /** Puts the menu below its column, also when the page or the table moves. */
    function placeMenu() {
      if (!opened) return;
      const column = opened.getBoundingClientRect();
      const top = Math.max(8, column.bottom + 4);
      const left = Math.min(column.left, root.innerWidth - menu.offsetWidth - 8);
      menu.style.top = `${top}px`;
      menu.style.left = `${Math.max(8, left)}px`;
      menu.style.maxHeight = `${Math.max(240, root.innerHeight - top - 8)}px`;
    }

    menu.addEventListener("toggle", (event) => {
      if (event.newState !== "closed" || !opened) return;
      opened.setAttribute("aria-expanded", "false");
      opened = null;
    });
    document.addEventListener("scroll", placeMenu, true);
    root.addEventListener("resize", placeMenu);

    names.forEach((name, index) => {
      let wasOpen = false;
      const button = element(
        "button",
        {
          type: "button",
          class: "column-button",
          "aria-haspopup": "dialog",
          "aria-expanded": "false",
          // The press itself closes an open menu, before the click.
          onpointerdown: () => (wasOpen = opened === button),
          onclick: () => {
            if (!wasOpen) open(index, button);
            wasOpen = false;
          },
        },
        name,
        icon("filter", FUNNEL),
        icon("sort", ARROW),
        icon("menu", CHEVRON)
      );
      table.column(index).header().replaceChildren(button);
    });

    table.on("search.dt", () => {
      if (table.search() === view.search) return;
      view.search = table.search();
      show({ redraw: false });
    });
    table.on("draw.dt", () => {
      markHeaders();
      placeMenu();
    });
    show({ redraw: false });
    return table;
  }

  /**
   * Makes an export button write every row that matches the filters. The table
   * itself holds only the rows of the current page. Selected rows are exported
   * alone, as before.
   */
  function exportAllRows(action) {
    return function (event, table, node, config) {
      const run = () => action.call(this, event, table, node, config);
      const { start, length, recordsDisplay } = table.page.info();
      if (recordsDisplay <= length || table.rows({ selected: true }).any()) {
        run();
        return;
      }
      table.one("preXhr.dt", (_event, _settings, request) => {
        request.start = 0;
        request.length = recordsDisplay;
        // The rows have arrived; export them instead of drawing them.
        table.one("preDraw.dt", () => {
          try {
            run();
          } finally {
            table.one("preXhr.dt", (_e, settings, next) => {
              settings._iDisplayStart = start;
              next.start = start;
            });
            setTimeout(() => table.ajax.reload(null, false), 0);
          }
          return false;
        });
      });
      table.ajax.reload(null, false);
    };
  }

  const api = { create, exportAllRows, readView, writeView, describeFilter };
  root.dallingerDatabaseTable = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window === "undefined" ? globalThis : window);
