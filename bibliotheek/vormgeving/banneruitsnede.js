const editor = document.querySelector("#banner-editor");
const bron = editor.querySelector(".banner-bron img");
const kader = editor.querySelector(".banner-kader");
const hoek = editor.querySelector(".banner-hoek");
const voorbeeld = editor.querySelector("#banner-voorbeeld img");
const urls = JSON.parse(document.querySelector("#bannerfoto-urls").textContent);
const foto = document.querySelector("#id_bannerfoto");
const positieX = document.querySelector("#id_banner_x");
const positieY = document.querySelector("#id_banner_y");
const zoom = document.querySelector("#id_banner_zoom");
const verhouding = 3;
let sleep;

function begrens(getal, minimum, maximum) {
    return Math.max(minimum, Math.min(maximum, getal));
}

function formaat() {
    const {width, height} = bron.getBoundingClientRect();
    const maximum = Math.min(width, height * verhouding);
    const breedte = maximum * 100 / begrens(Number(zoom.value) || 100, 100, 300);
    const hoogte = breedte / verhouding;
    return {
        width, height, maximum, breedte, hoogte,
        x: (width - breedte) * begrens(Number(positieX.value), 0, 100) / 100,
        y: (height - hoogte) * begrens(Number(positieY.value), 0, 100) / 100,
    };
}

function teken() {
    if (!bron.naturalWidth) return;
    const {breedte, hoogte, x, y} = formaat();
    kader.hidden = false;
    Object.assign(kader.style, {left: x + "px", top: y + "px", width: breedte + "px", height: hoogte + "px"});
    voorbeeld.style.setProperty("--banner-x", positieX.value + "%");
    voorbeeld.style.setProperty("--banner-y", positieY.value + "%");
    voorbeeld.style.setProperty("--banner-zoom", zoom.value);
}

function kiesFoto() {
    const url = urls[foto?.value] || editor.dataset.automatischeFoto;
    if (!url || bron.getAttribute("src") === url) return;
    sleep = undefined;
    kader.hidden = true;
    bron.src = url;
    voorbeeld.src = url;
}

function bewaar(vak, x, y, breedte) {
    const verhoudingZoom = begrens(Math.round(100 * vak.maximum / breedte), 100, 300);
    const afgerondeBreedte = vak.maximum * 100 / verhoudingZoom;
    const vrijeX = vak.width - afgerondeBreedte;
    const vrijeY = vak.height - afgerondeBreedte / verhouding;
    zoom.value = verhoudingZoom;
    if (vrijeX > 0) positieX.value = Math.round(begrens(x / vrijeX, 0, 1) * 100);
    if (vrijeY > 0) positieY.value = Math.round(begrens(y / vrijeY, 0, 1) * 100);
    teken();
}

function verkleinOfVergroot(vak, verschil) {
    const maximum = Math.min(vak.maximum, vak.width - vak.x, (vak.height - vak.y) * verhouding);
    bewaar(vak, vak.x, vak.y, begrens(vak.breedte + verschil, vak.maximum / 3, maximum));
}

kader.addEventListener("pointerdown", event => {
    if (event.button !== 0 || !event.isPrimary) return;
    sleep = {vak: formaat(), id: event.pointerId, x: event.clientX, y: event.clientY, schaal: event.target === hoek};
    kader.setPointerCapture(event.pointerId);
});

kader.addEventListener("pointermove", event => {
    if (sleep?.id !== event.pointerId) return;
    const {vak, x, y, schaal} = sleep;
    const dx = event.clientX - x;
    const dy = event.clientY - y;
    if (schaal) {
        const verschil = (dx * verhouding + dy) * verhouding / (verhouding ** 2 + 1);
        verkleinOfVergroot(vak, verschil);
    } else {
        bewaar(vak, vak.x + dx, vak.y + dy, vak.breedte);
    }
});

kader.addEventListener("lostpointercapture", () => { sleep = undefined; });
kader.addEventListener("keydown", event => {
    const richting = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[event.key];
    if (!richting) return;
    event.preventDefault();
    const vak = formaat();
    const [dx, dy] = richting;
    const stap = event.shiftKey ? 20 : 5;
    if (event.target === hoek) verkleinOfVergroot(vak, (dx + dy) * stap);
    else bewaar(vak, vak.x + dx * stap, vak.y + dy * stap, vak.breedte);
});

bron.addEventListener("load", teken);
foto?.addEventListener("change", kiesFoto);
new ResizeObserver(teken).observe(bron);
kiesFoto();
