function verwerkCfsMeting(log, meting, interval) {
    if (!meting || !meting.job) {
        if (log) log.vorige = {...log.vorige, rol: null};
        return log;
    }

    const druk = meting.staat === "printing" || meting.staat === "paused";
    const vorige = log?.vorige;
    const nieuw = vorige && (vorige.job !== meting.job || (
        druk && (
            log.afgerond ||
            (meting.duur != null && vorige.duur != null && meting.duur + 1 < vorige.duur)
        )
    ));
    if (!log || nieuw) {
        if (!druk) return log;
        return {vorige: meting, hoogste: meting.mm, onverdeeld: meting.mm, rollen: new Map(), afgerond: false};
    }
    if (log.afgerond) return log;
    if (!druk && !["complete", "completed", "cancelled", "error"].includes(meting.staat)) {
        log.vorige = {...vorige, rol: null};
        return log;
    }

    const verschil = Math.max(0, meting.mm - log.hoogste);
    const rol = meting.rol;
    const tijdverschil = meting.tijd - vorige.tijd;
    const zelfdeRol = rol && vorige.rol?.rol === rol.rol && vorige.rol?.sleuf === rol.sleuf &&
        vorige.rol?.gram_per_mm === rol.gram_per_mm;
    const aaneengesloten = tijdverschil > 0 && tijdverschil <= interval * 2 + 1 &&
        meting.mm >= log.hoogste && vorige.mm === log.hoogste;
    if (verschil && zelfdeRol && aaneengesloten && vorige.staat === "printing" && meting.staat === "printing") {
        const sleutel = rol.sleuf + ":" + rol.rol;
        const regel = log.rollen.get(sleutel) || {...rol, mm: 0, gram: 0, onbekendGewicht: false};
        regel.mm += verschil;
        if (rol.gram_per_mm == null) regel.onbekendGewicht = true;
        else regel.gram += verschil * rol.gram_per_mm;
        log.rollen.set(sleutel, regel);
    } else {
        log.onverdeeld += verschil;
    }
    log.hoogste = Math.max(log.hoogste, meting.mm);
    log.vorige = meting;
    log.afgerond = !druk;
    return log;
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = verwerkCfsMeting;
}

if (typeof document !== "undefined") {
    const paneel = document.getElementById("cfs-verbruik");
    if (paneel) {
        const interval = Number(paneel.dataset.interval);
        const status = document.getElementById("cfs-verbruik-status");
        const regels = document.getElementById("cfs-verbruik-regels");
        const onverdeeld = document.getElementById("cfs-onverdeeld");
        const getal = new Intl.NumberFormat("nl-NL", {maximumFractionDigits: 2});
        let log;

        function toon(meting) {
            log = verwerkCfsMeting(log, meting, interval);
            if (!log) {
                status.textContent = meting ? "Wachten op een actieve print." : "Filamentteller niet beschikbaar.";
                return;
            }
            status.textContent = log.afgerond ? "Print afgerond of gestopt." :
                meting ? "Live schatting. Voorraad boeken gebeurt via het verbruiksscherm." : "Meting ontbreekt. Eerdere gegevens blijven zichtbaar.";
            const resultaat = document.createDocumentFragment();
            for (const rol of log.rollen.values()) {
                const rij = resultaat.appendChild(document.createElement("tr"));
                for (const waarde of [
                    `Rol ${rol.rol} · ${rol.filament}`, rol.sleuf, getal.format(rol.mm),
                    rol.onbekendGewicht ? "Vul de dichtheid van dit filament in" : `${getal.format(rol.gram)} g`,
                ]) {
                    rij.insertCell().textContent = waarde;
                }
            }
            regels.replaceChildren(resultaat);
            onverdeeld.textContent = `${getal.format(log.onverdeeld)} mm kon niet aan een rol worden toegewezen.`;
        }

        function leesFragment(fragment) {
            return JSON.parse(fragment.querySelector("#cfs-meting").textContent);
        }

        toon(leesFragment(document));
        const adres = new URL(window.location.href);
        adres.searchParams.set("fragment", "1");
        let bezig = false;
        setInterval(async () => {
            if (bezig) return;
            bezig = true;
            const controller = new AbortController();
            const afbreken = setTimeout(() => controller.abort(), 8000);
            try {
                const antwoord = await fetch(adres, {cache: "no-store", signal: controller.signal});
                const pagina = new DOMParser().parseFromString(await antwoord.text(), "text/html");
                const fragment = pagina.querySelector("#cfs-live-status");
                if (!antwoord.ok || !fragment) throw new Error("Status niet beschikbaar");
                const meting = leesFragment(fragment);
                document.getElementById("cfs-live-status").replaceWith(fragment);
                toon(meting);
            } catch {
                toon(null);
            } finally {
                clearTimeout(afbreken);
                bezig = false;
            }
        }, interval * 1000);
    }
}
