"use strict";
const config = JSON.parse(document.querySelector("#config").textContent);
const statusPanel = document.querySelector("#status");
const rooms = new Map();
const objects = new Set(["board","clock"]);
let receive;
let active = "";
let crew = new Set();
const canvas = document.querySelector("#canvas");
const mapLabel = canvas.getAttribute("aria-label");
const post = data => {
    if (parent !== window) parent.postMessage(data, location.origin);
};
window.office = {
    place(slug, title, x, y, selected) {
        if (!rooms.has(slug)) {
            const pin = document.createElement("button");
            pin.textContent = title;
            pin.addEventListener("click", () => receive("select", slug));
            document.querySelector("#pins").append(pin);
            rooms.set(slug, pin);
        }
        const pin = rooms.get(slug);
        pin.style.left = x * 100 + "%";
        pin.style.top = y * 100 + "%";
        pin.setAttribute("aria-pressed", String(selected));
        pin.classList.toggle("active", slug === active);
    },
    select(slug) {
        if ((slug === "" || rooms.has(slug)) && parent !== window) {
            parent.postMessage({type: "ultra-room", room: slug}, location.origin);
        }
    },
    hint(role) {
        if (role === "" || role === "door" || objects.has(role) || crew.has(role)) {
            post({type: "ultra-hint", role});
        }
    },
    talk(role) {
        if (crew.has(role)) {
            document.body.classList.add("conversation");
            post({type: "ultra-talk", role});
        }
    },
    inspect(object) {
        if (objects.has(object)) post({type: "ultra-inspect", object});
    },
    leave() { post({type: "ultra-exit"}); },
    ready(callback) {
        receive = callback;
        document.querySelectorAll("nav button").forEach(button => {
            button.addEventListener("click", () => receive(button.dataset.command, ""));
        });
        statusPanel.remove();
        if (parent !== window) parent.postMessage({type: "ultra-ready"}, location.origin);
    }
};
window.addEventListener("message", event => {
    const message = event.data;
    if (!receive || event.origin !== location.origin || event.source !== parent || !message) return;
    if (message.type === "ultra-visit") {
        if ((!rooms.has(message.id) && message.id !== "direccion") ||
            !Array.isArray(message.crew) || !message.crew.length || message.crew.length > 6 ||
            !message.crew.every(a => typeof a.role === "string" && Number.isInteger(a.model) &&
                a.model >= 0 && a.model < 34)) return;
        const entered = document.body.dataset.room !== message.id;
        if (entered) document.body.classList.remove("conversation");
        document.body.dataset.room = message.id;
        canvas.setAttribute("aria-label", "Oficina 3D. Muévete con WASD, arrastra para mirar y pulsa E para hablar.");
        crew = new Set(message.crew.map(a => a.role));
        receive("visit", JSON.stringify(message));
        if (entered) {
            canvas.focus({preventScroll: true});
            post({type: "ultra-entered", room: message.id});
        }
        return;
    }
    if (message.type === "ultra-control" && crew.size) {
        const {command, value} = message;
        if (command === "talk" && crew.has(value)) {
            document.body.classList.add("conversation");
            receive(command, value);
        }
        if (command === "dismiss") document.body.classList.remove("conversation");
        if (command === "answer" && Number.isFinite(value)) receive(command, String(value));
        if (command === "pause") receive(command, value ? "on" : "off");
        if (["dismiss","reset","release"].includes(command)) receive(command, "");
        if (["dismiss","reset","focus"].includes(command)) canvas.focus({preventScroll:true});
        return;
    }
    if (message.type !== "ultra-active" || !(message.room === "" || rooms.has(message.room))) return;
    if (crew.size) {
        receive("map", "");
        crew.clear();
        document.body.classList.remove("conversation");
        delete document.body.dataset.room;
        canvas.setAttribute("aria-label", mapLabel);
        canvas.focus({preventScroll:true});
    }
    if (message.room === active) return;
    active = message.room;
    receive("active", active);
});
window.addEventListener("blur", () => { if (crew.size) receive("release",""); });
const stick = document.querySelector("#stick");
let pointer = null;
function steering(event) {
    if (event.pointerId !== pointer) return;
    const box = stick.getBoundingClientRect();
    const dx = event.clientX - box.x - box.width / 2;
    const dy = event.clientY - box.y - box.height / 2;
    const distance = Math.max(box.width * .33, Math.hypot(dx,dy));
    const vector = [dx/distance,dy/distance];
    stick.firstElementChild.style.transform = "translate("+vector[0]*26+"px,"+vector[1]*26+"px)";
    receive("stick", JSON.stringify(vector));
}
stick.addEventListener("pointerdown", e => {
    if (pointer !== null) return;
    pointer = e.pointerId;
    stick.setPointerCapture(pointer);
    steering(e);
});
stick.addEventListener("pointermove", steering);
stick.addEventListener("lostpointercapture", () => {
    pointer = null;
    stick.firstElementChild.style.transform = "";
    receive("stick", "[0,0]");
});
function failure(error) {
    console.error(error);
    statusPanel.textContent = "Este plano requiere WebGL 2 y WebAssembly.";
    post({type: "ultra-unavailable"});
}
if (Engine.getMissingFeatures({threads: false}).length) {
    failure("WebGL 2 / WebAssembly");
} else {
    new Engine(config).startGame({
        onProgress(loaded, total) {
            if (total) statusPanel.querySelector("progress").value = loaded / total;
        }
    }).catch(failure);
}
