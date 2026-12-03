(() => {
    const camera = document.getElementById("printer-camera");
    const status = camera.querySelector('[role="status"]');
    const formulier = camera.querySelector("form");
    const starten = formulier.querySelector('[type="submit"]');
    const stoppen = formulier.querySelector("[data-stop]");
    const video = camera.querySelector("video");
    const serverknop = formulier.querySelector("[data-beeld-url]");
    const beeld = camera.querySelector("img");
    let verbinding;
    let kijkbeurt;
    let beeldTimer;
    let deadline;

    function start(melding) {
        kijkbeurt = new AbortController();
        starten.disabled = true;
        if (serverknop) serverknop.disabled = true;
        stoppen.hidden = false;
        status.textContent = melding;
        return kijkbeurt;
    }

    function toonServerbeeld() {
        sluit();
        const sessie = start("Camerabeeld ophalen via Spoelboek…");
        async function vernieuw() {
            try {
                const antwoord = await fetch(serverknop.dataset.beeldUrl, {
                    cache: "no-store",
                    signal: AbortSignal.any([sessie.signal, AbortSignal.timeout(6000)]),
                });
                if (!antwoord.ok) throw new Error("Geen camerabeeld via de server. Controleer go2rtc en de JPEG-stream.");
                const jpeg = await antwoord.blob();
                if (sessie.signal.aborted) return;
                const vorige = beeld.src;
                beeld.src = URL.createObjectURL(jpeg);
                if (vorige.startsWith("blob:")) URL.revokeObjectURL(vorige);
                beeld.hidden = false;
                status.textContent = "Camerabeeld via Spoelboek · ververst elke 2 seconden.";
                beeldTimer = setTimeout(vernieuw, 2000);
            } catch (fout) {
                if (!sessie.signal.aborted) sluit(fout.message);
            }
        }
        vernieuw();
    }

    function videoOnbereikbaar(melding) {
        if (serverknop) toonServerbeeld();
        else sluit(melding);
    }

    function sluit(melding = "") {
        clearTimeout(deadline);
        clearTimeout(beeldTimer);
        kijkbeurt?.abort();
        kijkbeurt = null;
        if (beeld) {
            if (beeld.src.startsWith("blob:")) URL.revokeObjectURL(beeld.src);
            beeld.removeAttribute("src");
            beeld.hidden = true;
        }
        if (serverknop) serverknop.disabled = false;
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

    formulier.hidden = false;
    if (!window.RTCPeerConnection) {
        starten.hidden = true;
        status.textContent = "Deze browser ondersteunt geen WebRTC-camera.";
    }
    formulier.addEventListener("submit", async event => {
        event.preventDefault();
        if (kijkbeurt || !window.RTCPeerConnection) return;
        const peer = new RTCPeerConnection();
        verbinding = peer;
        const sessie = start("Camera verbinden…");
        video.onplaying = () => {
            if (verbinding !== peer) return;
            clearTimeout(deadline);
            video.hidden = false;
            status.textContent = "Livebeeld van de camera.";
        };
        deadline = setTimeout(() => {
            if (verbinding === peer) videoOnbereikbaar(
                "Geen videobeeld binnen 15 seconden. Controleer de WebRTC-route naar de printer of gebruik go2rtc via Spoelboek."
            );
        }, 15000);
        peer.ontrack = event => {
            if (verbinding !== peer) return;
            video.srcObject = new MediaStream([event.track]);
            video.play().catch(() => { if (verbinding === peer) video.hidden = false; });
        };
        peer.onconnectionstatechange = () => {
            if (verbinding !== peer) return;
            if (peer.connectionState === "failed") videoOnbereikbaar("Geen cameraverbinding. Controleer of je de printer via het lokale netwerk of VPN kunt bereiken.");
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
                signal: AbortSignal.any([sessie.signal, AbortSignal.timeout(6000)]),
            });
            const gegevens = await antwoord.json();
            if (verbinding !== peer) return;
            if (!antwoord.ok) throw new Error(gegevens.fout || "De camera is niet bereikbaar.");
            await peer.setRemoteDescription(gegevens);
        } catch (fout) {
            if (verbinding === peer) videoOnbereikbaar(fout.message || "De camera kon niet worden verbonden.");
        }
    });
    serverknop?.addEventListener("click", toonServerbeeld);
    stoppen.addEventListener("click", () => sluit("Camera gestopt."));
    window.addEventListener("pagehide", () => sluit());
})();
