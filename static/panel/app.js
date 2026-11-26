// Detalles de interfaz que htmx no cubre. Todo lo demás lo resuelve el servidor.

// Tema claro u oscuro. La elección se guarda en el navegador; templates/panel/_theme.html la
// aplica al cargar cada página.
const paintThemeToggle = (button) => {
    const dark = document.documentElement.dataset.theme === "dark";
    button.querySelector("i").className = dark ? "ti ti-sun" : "ti ti-moon";
    button.querySelector("span").textContent = dark ? "Tema claro" : "Tema oscuro";
};
document.querySelectorAll("[data-theme-toggle]").forEach(paintThemeToggle);

document.addEventListener("click", (event) => {
    const theme = event.target.closest("[data-theme-toggle]");
    if (theme) {
        const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        if (next === "dark") document.documentElement.dataset.theme = "dark";
        else delete document.documentElement.dataset.theme;
        try { localStorage.setItem("glyph-theme", next); } catch (error) { /* No se recuerda. */ }
        paintThemeToggle(theme);
        return;
    }
    // «Marcar todas / ninguna» dentro de un grupo de casillas.
    const toggle = event.target.closest("[data-check-all]");
    if (toggle) {
        const group = toggle.closest("form").querySelectorAll(toggle.dataset.checkAll);
        const allChecked = [...group].every((box) => box.checked);
        group.forEach((box) => { box.checked = !allChecked; });
        const some = toggle.closest("form").querySelector('input[name="mode"][value="some"]');
        if (some) some.checked = true;
        return;
    }
    // Copiar al portapapeles el texto de otro elemento.
    const copy = event.target.closest("[data-copy]");
    if (copy) {
        const text = document.querySelector(copy.dataset.copy).textContent.trim();
        navigator.clipboard.writeText(text).then(() => { copy.textContent = "Copiado"; });
    }
});

// Marcar una columna elige el modo «columnas elegidas».
document.addEventListener("change", (event) => {
    if (event.target.matches('.editor input[name="columns"]')) {
        const some = event.target.closest("form").querySelector('input[name="mode"][value="some"]');
        if (some) some.checked = true;
    }
});

// --- Calendario propio para los campos de fecha -------------------------------------------
// El navegador no deja diseñar su calendario, así que se dibuja uno con el estilo del panel.
// El campo sigue siendo <input type="date">: se puede escribir la fecha y el valor que viaja al
// servidor es el mismo. Al elegir un día se avisa con «change», que es lo que escucha htmx.

const MONTHS = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];
const WEEKDAYS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"];
const isoDate = (date) =>
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

let calendar = null; // { input, node, year, month }

function closeCalendar() {
    if (calendar) calendar.node.remove();
    calendar = null;
}

function drawCalendar() {
    const { input, node, year, month } = calendar;
    const today = isoDate(new Date());
    // La semana empieza en lunes.
    const offset = (new Date(year, month, 1).getDay() + 6) % 7;
    let days = "";
    for (let cell = 0; cell < 42; cell += 1) {
        const date = new Date(year, month, cell - offset + 1);
        const value = isoDate(date);
        const classes = [
            date.getMonth() === month ? "" : "other",
            value === today ? "today" : "",
            value === input.value ? "selected" : "",
        ].join(" ");
        days += `<button type="button" class="${classes}" data-day="${value}">${date.getDate()}</button>`;
    }
    node.innerHTML = `
        <div class="calendar-head">
            <strong>${MONTHS[month]} de ${year}</strong>
            <button type="button" data-move="-1" aria-label="Mes anterior"><i class="ti ti-chevron-left"></i></button>
            <button type="button" data-move="1" aria-label="Mes siguiente"><i class="ti ti-chevron-right"></i></button>
        </div>
        <div class="calendar-grid">${WEEKDAYS.map((day) => `<span>${day}</span>`).join("")}${days}</div>
        <div class="calendar-foot">
            <button type="button" data-day="">Borrar</button>
            <button type="button" data-day="${today}">Hoy</button>
        </div>`;
}

function openCalendar(input) {
    closeCalendar();
    const start = input.value ? new Date(`${input.value}T00:00:00`) : new Date();
    const node = document.createElement("div");
    node.className = "calendar";
    document.body.append(node);
    calendar = { input, node, year: start.getFullYear(), month: start.getMonth() };
    drawCalendar();
    // Debajo del campo, sin salirse de la pantalla por la derecha.
    const box = input.getBoundingClientRect();
    const left = Math.min(box.left, window.innerWidth - node.offsetWidth - 8);
    node.style.top = `${box.bottom + window.scrollY + 6}px`;
    node.style.left = `${Math.max(8, left) + window.scrollX}px`;
}

document.addEventListener("click", (event) => {
    const input = event.target.closest("input[type=date]");
    if (input) {
        // Evita que algunos navegadores abran además su propio calendario.
        event.preventDefault();
        if (calendar && calendar.input === input) closeCalendar();
        else openCalendar(input);
        return;
    }
    if (!calendar) return;
    if (!calendar.node.contains(event.target)) {
        closeCalendar();
        return;
    }
    const move = event.target.closest("[data-move]");
    if (move) {
        const next = new Date(calendar.year, calendar.month + Number(move.dataset.move), 1);
        calendar.year = next.getFullYear();
        calendar.month = next.getMonth();
        drawCalendar();
        return;
    }
    const day = event.target.closest("[data-day]");
    if (day) {
        const field = calendar.input;
        field.value = day.dataset.day;
        closeCalendar();
        field.dispatchEvent(new Event("change", { bubbles: true }));
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeCalendar();
});
// Si el listado se vuelve a cargar o la ventana cambia, el calendario abierto queda descolocado.
window.addEventListener("resize", closeCalendar);

// Tiempo transcurrido en los avisos de carga marcados con data-elapsed («Consultando… 12 s»).
// Una pregunta al chat tarda varios segundos: ver que el reloj avanza dice que sigue viva.
const timers = new WeakMap();
document.addEventListener("htmx:beforeRequest", (event) => {
    const label = event.detail.elt.querySelector?.("[data-elapsed]");
    if (!label) return;
    const started = Date.now();
    label.textContent = label.dataset.elapsed;
    timers.set(label, setInterval(() => {
        label.textContent = `${label.dataset.elapsed} ${Math.round((Date.now() - started) / 1000)} s`;
    }, 1000));
});
document.addEventListener("htmx:afterRequest", (event) => {
    const label = event.detail.elt.querySelector?.("[data-elapsed]");
    if (label && timers.has(label)) {
        clearInterval(timers.get(label));
        timers.delete(label);
    }
});
// --- Desplegables con buscador -----------------------------------------------------------
// Un <select data-search> se muestra como un botón que abre una lista con un buscador arriba.
// El <select> sigue en la página, oculto: es el que se envía, así que validar no cambia. Al
// elegir se avisa con «change», como si se hubiera usado el <select>.

const normalize = (text) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

let openSearch = null; // { select, wrap, panel, input, list, items, active }
// Resultados que se muestran a la vez; el resto se alcanza escribiendo.
const SEARCH_LIMIT = 5;

function selectedLabel(select) {
    const option = select.options[select.selectedIndex];
    return option ? option.textContent.trim() : "";
}

function closeSearchSelect({ focus = false } = {}) {
    if (!openSearch) return;
    const { wrap, panel } = openSearch;
    panel.remove();
    wrap.classList.remove("open");
    wrap.querySelector(".search-select-button").setAttribute("aria-expanded", "false");
    if (focus) wrap.querySelector(".search-select-button").focus();
    openSearch = null;
}

function paintSearchList() {
    const { select, input, list } = openSearch;
    const words = normalize(input.value).split(/\s+/).filter(Boolean);
    const matches = [...select.options].filter((option) => {
        const haystack = normalize(`${option.textContent} ${option.value}`);
        return words.every((word) => haystack.includes(word));
    });
    openSearch.items = matches.slice(0, SEARCH_LIMIT);
    // Sin búsqueda, el elegido se ve aunque no esté entre los primeros.
    const chosenOption = select.options[select.selectedIndex];
    if (!words.length && chosenOption && !openSearch.items.includes(chosenOption)) {
        openSearch.items.push(chosenOption);
    }
    const hidden = matches.length - openSearch.items.filter((o) => matches.includes(o)).length;
    if (!openSearch.items.length) {
        list.innerHTML = '<li class="search-select-empty">Sin resultados</li>';
        openSearch.active = -1;
        return;
    }
    list.innerHTML = "";
    openSearch.items.forEach((option, index) => {
        const item = document.createElement("li");
        item.setAttribute("role", "option");
        item.dataset.index = index;
        item.textContent = option.textContent.trim();
        if (option.selected) {
            item.classList.add("selected");
            item.setAttribute("aria-selected", "true");
        }
        list.append(item);
    });
    if (hidden > 0) {
        const more = document.createElement("li");
        more.className = "search-select-more";
        more.textContent = `${hidden} más: escribe para buscar`;
        list.append(more);
    }
    // Al abrir se marca el elegido; al escribir, el primer resultado.
    const chosen = openSearch.items.findIndex((option) => option.selected);
    moveSearchActive(words.length || chosen < 0 ? 0 : chosen);
}

function moveSearchActive(index) {
    const { list, items } = openSearch;
    if (!items.length) return;
    openSearch.active = (index + items.length) % items.length;
    list.querySelectorAll("li").forEach((item, position) => {
        item.classList.toggle("active", position === openSearch.active);
    });
    list.children[openSearch.active]?.scrollIntoView({ block: "nearest" });
}

function chooseSearchOption(index) {
    const { select, wrap, items } = openSearch;
    const option = items[index];
    if (!option) return;
    select.value = option.value;
    wrap.querySelector(".search-select-label").textContent = selectedLabel(select);
    closeSearchSelect({ focus: true });
    select.dispatchEvent(new Event("change", { bubbles: true }));
}

function openSearchSelect(wrap) {
    closeSearchSelect();
    const select = wrap.querySelector("select");
    const panel = document.createElement("div");
    panel.className = "search-select-panel";
    panel.innerHTML = `
        <div class="search-select-input"><i class="ti ti-search" aria-hidden="true"></i>
            <input type="text" placeholder="Buscar…" aria-label="Buscar" autocomplete="off"></div>
        <ul role="listbox"></ul>`;
    wrap.append(panel);
    wrap.classList.add("open");
    wrap.querySelector(".search-select-button").setAttribute("aria-expanded", "true");
    openSearch = {
        select, wrap, panel, items: [], active: -1,
        input: panel.querySelector("input"),
        list: panel.querySelector("ul"),
    };
    paintSearchList();
    // Si se sale de la pantalla por la derecha, se alinea al borde derecho del campo.
    if (panel.getBoundingClientRect().right > window.innerWidth - 8) panel.classList.add("to-left");
    openSearch.input.focus();
}

function enhanceSelect(select) {
    if (select.dataset.searchReady) return;
    select.dataset.searchReady = "1";
    const wrap = document.createElement("div");
    wrap.className = "search-select";
    select.before(wrap);
    wrap.innerHTML = `<button type="button" class="search-select-button" aria-haspopup="listbox"
        aria-expanded="false"><span class="search-select-label"></span></button>`;
    wrap.append(select);
    const button = wrap.querySelector("button");
    button.querySelector(".search-select-label").textContent = selectedLabel(select);
    // La etiqueta del campo apunta al botón, que es lo que se ve y recibe el foco.
    if (select.id) {
        const label = document.querySelector(`label[for="${select.id}"]`);
        button.id = `${select.id}-search`;
        if (label) label.htmlFor = button.id;
    }
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");
}

const enhanceSelects = (root) => {
    if (root.matches?.("select[data-search]")) enhanceSelect(root);
    root.querySelectorAll?.("select[data-search]").forEach(enhanceSelect);
};
enhanceSelects(document);
// Lo que htmx trae después (por ejemplo, la lista de modelos) también se prepara.
document.addEventListener("htmx:load", (event) => enhanceSelects(event.target));

document.addEventListener("click", (event) => {
    const button = event.target.closest(".search-select-button");
    if (button) {
        const wrap = button.closest(".search-select");
        if (openSearch && openSearch.wrap === wrap) closeSearchSelect();
        else openSearchSelect(wrap);
        return;
    }
    if (!openSearch) return;
    const item = event.target.closest(".search-select-panel li[role=option]");
    if (item) {
        chooseSearchOption(Number(item.dataset.index));
        return;
    }
    if (!openSearch.panel.contains(event.target)) closeSearchSelect();
});

document.addEventListener("input", (event) => {
    if (openSearch && event.target === openSearch.input) paintSearchList();
});

document.addEventListener("keydown", (event) => {
    const button = event.target.closest?.(".search-select-button");
    if (button && ["ArrowDown", "ArrowUp"].includes(event.key)) {
        event.preventDefault();
        openSearchSelect(button.closest(".search-select"));
        return;
    }
    if (!openSearch || !openSearch.panel.contains(event.target)) return;
    if (event.key === "Tab") {
        // El foco vuelve al botón antes de cerrar, así Tab sigue al campo siguiente.
        closeSearchSelect({ focus: true });
        return;
    }
    if (event.key === "ArrowDown") moveSearchActive(openSearch.active + 1);
    else if (event.key === "ArrowUp") moveSearchActive(openSearch.active - 1);
    else if (event.key === "Enter") chooseSearchOption(openSearch.active);
    else if (event.key === "Escape") closeSearchSelect({ focus: true });
    else return;
    event.preventDefault();
});
