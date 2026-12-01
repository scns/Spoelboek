(() => {
    const adres = new URL(window.location.href);
    adres.searchParams.set("fragment", "1");

    async function ververs() {
        const huidig = document.getElementById("cfs-live-status");
        const open = [...huidig.querySelectorAll("details")].filter(onderdeel => onderdeel.open);
        const openTitels = new Set(open.map(onderdeel => onderdeel.querySelector("summary").textContent));
        const controller = new AbortController();
        const afbreken = setTimeout(() => controller.abort(), 8000);
        let interval = Number(huidig.dataset.interval);
        try {
            const antwoord = await fetch(adres, {cache: "no-store", signal: controller.signal});
            const pagina = new DOMParser().parseFromString(await antwoord.text(), "text/html");
            const fragment = pagina.querySelector("#cfs-live-status");
            if (!antwoord.ok || !fragment) throw new Error("Status niet beschikbaar");
            interval = Number(fragment.dataset.interval);
            for (const onderdeel of fragment.querySelectorAll("details")) {
                onderdeel.open = openTitels.has(onderdeel.querySelector("summary").textContent);
            }
            huidig.replaceWith(fragment);
        } catch {
            document.getElementById("cfs-monitor-status").textContent = "Verversen mislukt. De laatste gegevens blijven zichtbaar.";
        } finally {
            clearTimeout(afbreken);
            setTimeout(ververs, interval * 1000);
        }
    }

    const begin = document.getElementById("cfs-live-status");
    if (begin) setTimeout(ververs, Number(begin.dataset.interval) * 1000);
})();
