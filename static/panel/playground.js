// Zona de pruebas: envía la pregunta y muestra en qué paso va mientras responde.
// El servidor (apps/playground/views.py, playground_stream) manda una línea JSON por cada paso
// terminado ({"step": {name, detail}}) y una última con el HTML del resultado ({"html": ...}).

// Etapas del flujo, en orden: el nombre con que llega el paso y cómo se dice mientras corre.
const STAGES = [
    { name: "Reescribir la pregunta", doing: "Reescribiendo la pregunta" },
    { name: "Elegir fuente y tablas", doing: "Eligiendo las tablas" },
    { name: "Generar el SQL", doing: "Generando el SQL" },
    { name: "Validar y ejecutar", doing: "Validando y ejecutando la consulta" },
    { name: "Redactar la respuesta", doing: "Redactando la respuesta" },
];
// Una corrección del SQL ocurre mientras se valida y ejecuta: cuenta como la etapa de generar.
const stageOf = (name) => (name === "Corregir el SQL" ? 2 : STAGES.findIndex((s) => s.name === name));

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const escapeHtml = (text) => String(text).replace(/[&<>"']/g, (c) => ESCAPES[c]);

function paintProgress(target, { steps, sqlMode, seconds }) {
    const reached = steps.reduce((last, step) => Math.max(last, stageOf(step.name)), -1);
    let corrections = 0;
    const done = steps
        .map((step) => {
            let title = step.name;
            if (step.name === "Corregir el SQL") {
                corrections += 1;
                title = `Corregir el SQL (intento ${corrections + 1})`;
            }
            return `<li class="done"><i class="ti ti-circle-check" aria-hidden="true"></i>
                <div><strong>${escapeHtml(title)}</strong><span>${escapeHtml(step.detail)}</span></div></li>`;
        })
        .join("");
    const current = STAGES[reached + 1];
    const doing = sqlMode ? "Ejecutando la consulta" : current ? current.doing : "Terminando";
    const pending = sqlMode
        ? ""
        : STAGES.slice(reached + 2)
              .map((stage) => `<li class="pending"><i class="ti ti-circle" aria-hidden="true"></i>
                  <div>${escapeHtml(stage.name)}</div></li>`)
              .join("");
    target.innerHTML = `
        <div class="run-progress" role="status" aria-live="polite">
            <ol>${done}
                <li class="current"><i class="ti ti-loader-2" aria-hidden="true"></i>
                    <div><strong>${doing}…</strong><span>${seconds} s</span></div></li>
                ${pending}
            </ol>
        </div>`;
}

async function submitPlayground(form) {
    const target = document.querySelector(form.dataset.result);
    const button = form.querySelector("button[type=submit]");
    const mode = form.querySelector('[name="mode"]');
    const state = { steps: [], sqlMode: mode?.value === "sql", seconds: 0 };
    const started = Date.now();
    const repaint = () => paintProgress(target, state);
    const timer = setInterval(() => {
        state.seconds = Math.round((Date.now() - started) / 1000);
        repaint();
    }, 1000);
    button.disabled = true;
    button.classList.add("htmx-request");
    repaint();

    try {
        const response = await fetch(form.dataset.stream, { method: "POST", body: new FormData(form) });
        if (!response.ok || !response.headers.get("content-type")?.includes("ndjson")) {
            // Por ejemplo, la sesión venció y llegó la pantalla de ingreso: se recarga la página.
            window.location.reload();
            return;
        }
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        let buffer = "";
        for (;;) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += value;
            const lines = buffer.split("\n");
            buffer = lines.pop();
            for (const line of lines.filter(Boolean)) {
                const message = JSON.parse(line);
                if (message.step) {
                    state.steps.push(message.step);
                    repaint();
                } else if (message.html !== undefined) {
                    clearInterval(timer);
                    target.innerHTML = message.html;
                    // Que htmx prepare lo que trae el resultado (enlaces, botones).
                    window.htmx?.process(target);
                }
            }
        }
    } catch (error) {
        target.innerHTML = `<p class="note bad">Se cortó la conexión antes de terminar. Inténtalo de
            nuevo; si se repite, revisa el registro del servidor.</p>`;
    } finally {
        clearInterval(timer);
        button.disabled = false;
        button.classList.remove("htmx-request");
    }
}

// Como en un chat: Enter envía y Shift+Enter hace un salto de línea (útil para SQL largo).
document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    const form = event.target.closest("form[data-stream]");
    if (!form || event.target.tagName !== "TEXTAREA") return;
    event.preventDefault();
    // Mientras responde, el botón está desactivado: no se manda otra encima.
    if (!form.querySelector("button[type=submit]").disabled) form.requestSubmit();
});

document.addEventListener("submit", (event) => {
    const form = event.target.closest("form[data-stream]");
    if (!form) return;
    event.preventDefault();
    submitPlayground(form);
});
