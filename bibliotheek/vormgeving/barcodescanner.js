const dialoog = document.querySelector("#barcodescanner");
const video = dialoog.querySelector("video");
const status = document.querySelector("#barcodescanner-status");
let scan;

function stopCamera() {
    const actief = scan;
    scan = undefined;
    actief?.bediening?.stop();
    actief?.stream?.getTracks().forEach(track => track.stop());
    video.pause();
    video.srcObject = null;
    video.hidden = true;
}

dialoog.querySelector("[data-scanner-sluiten]").addEventListener("click", () => dialoog.close());
dialoog.addEventListener("cancel", stopCamera);
dialoog.addEventListener("close", stopCamera);
window.addEventListener("pagehide", () => {
    stopCamera();
    if (dialoog.open) dialoog.close();
});

if (typeof dialoog.showModal === "function") document.documentElement.classList.add("barcodescanner-beschikbaar");
document.addEventListener("click", async event => {
    const knop = event.target.closest("[data-barcode-scan]");
    if (!knop || dialoog.open) return;
    if (typeof dialoog.showModal !== "function") return;
    const veld = knop.parentElement.querySelector("input");
    const actief = {};
    scan = actief;
    dialoog.showModal();
    status.textContent = "Camera openen…";
    if (!navigator.mediaDevices?.getUserMedia) {
        status.textContent = "Open Spoelboek via HTTPS om de camera te gebruiken, of voer de barcode in.";
        return;
    }
    try {
        await import("./zxing-browser-0.1.5.min.js");
        if (scan !== actief || !dialoog.open) return;
        const stream = await navigator.mediaDevices.getUserMedia({
            video: {facingMode: {ideal: "environment"}},
            audio: false,
        });
        if (scan !== actief || !dialoog.open) {
            stream.getTracks().forEach(track => track.stop());
            return;
        }
        actief.stream = stream;
        video.hidden = false;
        status.textContent = "Houd de barcode op de verpakking scherp in beeld.";
        const lezer = new globalThis.ZXingBrowser.BrowserMultiFormatOneDReader();
        const bediening = await lezer.decodeFromStream(stream, video, resultaat => {
            if (!resultaat || scan !== actief || !dialoog.open) return;
            const code = resultaat.getText().trim();
            if (!code || code.length > veld.maxLength) return;
            veld.value = code;
            veld.dispatchEvent(new Event("input", {bubbles: true}));
            veld.dispatchEvent(new Event("change", {bubbles: true}));
            stopCamera();
            dialoog.close();
            veld.focus();
        });
        if (scan === actief) actief.bediening = bediening;
        else bediening.stop();
    } catch (fout) {
        if (scan !== actief || !dialoog.open) return;
        stopCamera();
        status.textContent = fout.name === "NotAllowedError"
            ? "Geef je browser toestemming voor de camera, of voer de barcode in."
            : "De camera of scanner kon niet starten. Je kunt de barcode ook invoeren.";
    }
});
