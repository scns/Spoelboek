const voorbeeld = document.querySelector("#banner-voorbeeld");
const afbeelding = voorbeeld.querySelector("img");
const urls = JSON.parse(document.querySelector("#bannerfoto-urls").textContent);
const foto = document.querySelector("#id_bannerfoto");
const positieX = document.querySelector("#id_banner_x");
const positieY = document.querySelector("#id_banner_y");
const zoom = document.querySelector("#id_banner_zoom");

function toonUitsnede() {
    const url = urls[foto?.value] || voorbeeld.dataset.automatischeFoto;
    afbeelding.hidden = !url;
    if (url && afbeelding.getAttribute("src") !== url) afbeelding.src = url;
    afbeelding.style.setProperty("--banner-x", (positieX?.value ?? 50) + "%");
    afbeelding.style.setProperty("--banner-y", (positieY?.value ?? 50) + "%");
    afbeelding.style.setProperty("--banner-zoom", zoom?.value ?? 100);
}

for (const veld of [foto, positieX, positieY, zoom]) veld?.addEventListener("input", toonUitsnede);
toonUitsnede();
