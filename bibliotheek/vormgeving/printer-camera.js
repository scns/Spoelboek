(() => {
    const camera = document.getElementById("printer-camera");
    const status = camera.querySelector('[role="status"]');
    const formulier = camera.querySelector("form");
    const starten = formulier.querySelector('[type="submit"]');
    const stoppen = formulier.querySelector("[data-stop]");
    const video = camera.querySelector("video");
    let verbinding;

    function sluit(melding = "") {
        if (verbinding) {
            verbinding.onconnectionstatechange = null;
            verbinding.close();
            verbinding = null;
        }
        video.srcObject = null;
        video.hidden = true;
        starten.disabled = false;
        stoppen.hidden = true;
        status.textContent = melding;
    }

    async function wachtOpIce(peer) {
        if (peer.iceGatheringState === "complete") return;
        await new Promise(resolve => {
            const klaar = () => {
                clearTimeout(timer);
                peer.removeEventListener("icegatheringstatechange", controle);
                resolve();
            };
            const controle = () => { if (peer.iceGatheringState === "complete") klaar(); };
            const timer = setTimeout(klaar, 2500);
            peer.addEventListener("icegatheringstatechange", controle);
        });
    }

    if (!window.RTCPeerConnection) {
        status.textContent = "Deze browser ondersteunt geen WebRTC-camera.";
        return;
    }
    formulier.hidden = false;
    formulier.addEventListener("submit", async event => {
        event.preventDefault();
        if (verbinding) return;
        const peer = new RTCPeerConnection();
        verbinding = peer;
        starten.disabled = true;
        stoppen.hidden = false;
        status.textContent = "Camera verbinden…";
        peer.ontrack = event => {
            if (verbinding !== peer) return;
            video.srcObject = new MediaStream([event.track]);
            video.hidden = false;
            video.play().catch(() => {});
        };
        peer.onconnectionstatechange = () => {
            if (verbinding !== peer) return;
            if (peer.connectionState === "connected") status.textContent = "Camera verbonden.";
            if (peer.connectionState === "failed") sluit("Geen cameraverbinding. Controleer of je de printer via het lokale netwerk of VPN kunt bereiken.");
        };
        try {
            peer.addTransceiver("video", {direction: "recvonly"});
            await peer.setLocalDescription(await peer.createOffer());
            await wachtOpIce(peer);
            if (verbinding !== peer) return;
            const antwoord = await fetch(formulier.action, {
                method: "POST",
                headers: {"Content-Type": "application/sdp", "X-CSRFToken": formulier.elements.csrfmiddlewaretoken.value},
                body: peer.localDescription.sdp,
                signal: AbortSignal.timeout(6000),
            });
            const gegevens = await antwoord.json();
            if (verbinding !== peer) return;
            if (!antwoord.ok) throw new Error(gegevens.fout || "De camera is niet bereikbaar.");
            await peer.setRemoteDescription(gegevens);
        } catch (fout) {
            if (verbinding === peer) sluit(fout.message || "De camera kon niet worden verbonden.");
        }
    });
    stoppen.addEventListener("click", () => sluit("Camera gestopt."));
    window.addEventListener("pagehide", () => sluit());
})();
