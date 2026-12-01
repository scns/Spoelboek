(() => {
    const start = document.getElementById("start-scanner");
    const stop = document.getElementById("stop-scanner");
    const beeld = document.getElementById("scannerbeeld");
    const status = document.getElementById("scannerstatus");
    const rol = document.getElementById("id_rollabel");
    const vak = document.getElementById("id_vaklabel");
    if (!window.BarcodeDetector || !navigator.mediaDevices?.getUserMedia) return;

    let stream;
    let timer;
    function uitschakelen() {
        clearTimeout(timer);
        stream?.getTracks().forEach(track => track.stop());
        stream = undefined;
        beeld.srcObject = null;
        beeld.hidden = true;
        stop.hidden = true;
        start.disabled = false;
    }

    async function lees(detector, actieveStream) {
        if (stream !== actieveStream) return;
        try {
            const codes = await detector.detect(beeld);
            if (stream !== actieveStream) return;
            for (const {rawValue} of codes) {
                try {
                    const url = new URL(rawValue, window.location.href);
                    if (url.host !== window.location.host) continue;
                    if (!rol.value && /\/rol\/\d+\/verbruik\/$/.test(url.pathname)) {
                        rol.value = rawValue;
                        status.textContent = "Rol gelezen. Scan nu het vaklabel.";
                    } else if (rol.value && /\/opslag\/plek\/\d+\/$/.test(url.pathname)) {
                        vak.value = rawValue;
                        status.textContent = "Vak gelezen. Controleer de plaatsing.";
                        uitschakelen();
                        return;
                    }
                } catch {
                    // Een andere QR-code kan in beeld zijn.
                }
            }
        } catch {
            status.textContent = "De scanner kon het camerabeeld niet lezen. Plak de QR-links.";
            uitschakelen();
            return;
        }
        timer = setTimeout(() => lees(detector, actieveStream), 250);
    }

    start.hidden = false;
    start.addEventListener("click", async () => {
        start.disabled = true;
        try {
            const detector = new BarcodeDetector({formats: ["qr_code"]});
            stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: "environment"}}});
            beeld.srcObject = stream;
            beeld.hidden = false;
            stop.hidden = false;
            await beeld.play();
            if (!stream) return;
            status.textContent = rol.value ? "Scan het vaklabel." : "Scan het rollabel.";
            lees(detector, stream);
        } catch {
            uitschakelen();
            status.textContent = "De camera is niet beschikbaar. Plak de QR-links.";
        }
    });
    stop.addEventListener("click", uitschakelen);
    window.addEventListener("pagehide", uitschakelen);
})();
