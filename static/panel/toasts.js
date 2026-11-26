// Avisos flotantes (toasts). Los que vienen con la página los pinta templates/panel/_toasts.html;
// los que llegan en un fragmento de htmx vienen en el evento «toast» (apps/panel/toasts.py).
// Se cierran solos, salvo mientras el puntero o el foco están encima, o con la ×.

const TOAST_ICONS = {
    ok: "circle-check",
    info: "info-circle",
    warn: "alert-triangle",
    bad: "alert-circle",
};
// Un error se lee con más calma que una confirmación.
const TOAST_SECONDS = { ok: 4.5, info: 5, warn: 7, bad: 9 };

const toastLevel = (toast) => Object.keys(TOAST_ICONS).find((level) => toast.classList.contains(level)) || "info";

function dismissToast(toast) {
    if (toast.classList.contains("leaving")) return;
    toast.classList.add("leaving");
    // Si no hay animación (movimiento reducido), «animationend» no llega.
    const remove = () => toast.remove();
    toast.addEventListener("animationend", remove, { once: true });
    setTimeout(remove, 400);
}

function scheduleToast(toast) {
    let remaining = TOAST_SECONDS[toastLevel(toast)] * 1000;
    let started = Date.now();
    let timer = setTimeout(() => dismissToast(toast), remaining);
    let paused = false;
    const pause = () => {
        if (paused) return;
        paused = true;
        clearTimeout(timer);
        remaining -= Date.now() - started;
    };
    const resume = () => {
        if (!paused || toast.matches(":hover, :focus-within")) return;
        paused = false;
        started = Date.now();
        timer = setTimeout(() => dismissToast(toast), Math.max(remaining, 1500));
    };
    toast.addEventListener("mouseenter", pause);
    toast.addEventListener("focusin", pause);
    toast.addEventListener("mouseleave", resume);
    toast.addEventListener("focusout", resume);
}

function showToast(level, text) {
    const container = document.getElementById("toasts");
    if (!container) return;
    const known = level in TOAST_ICONS ? level : "info";
    const toast = document.createElement("div");
    toast.className = `toast ${known}`;
    toast.setAttribute("role", known === "bad" ? "alert" : "status");
    toast.innerHTML = `<i class="ti ti-${TOAST_ICONS[known]}" aria-hidden="true"></i><p></p>
        <button class="toast-close" type="button" aria-label="Cerrar aviso"><i class="ti ti-x" aria-hidden="true"></i></button>`;
    toast.querySelector("p").textContent = text;
    container.append(toast);
    scheduleToast(toast);
}

document.querySelectorAll("#toasts .toast").forEach(scheduleToast);

document.addEventListener("click", (event) => {
    const close = event.target.closest(".toast-close");
    if (close) dismissToast(close.closest(".toast"));
});

// htmx entrega el valor de la cabecera HX-Trigger en detail.value (o en detail, según la versión).
document.addEventListener("toast", (event) => {
    const detail = event.detail || {};
    const list = Array.isArray(detail) ? detail : detail.value;
    (Array.isArray(list) ? list : [list]).forEach((item) => {
        if (item && item.text) showToast(item.level, item.text);
    });
});
