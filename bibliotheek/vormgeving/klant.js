const factuurGelijk = document.getElementById('id_factuur_gelijk');
const factuurVelden = document.getElementById('factuur-velden');

function werkFactuurveldenBij() {
    factuurVelden.hidden = factuurGelijk.checked;
    factuurVelden.disabled = factuurGelijk.checked;
}

factuurGelijk.addEventListener('change', werkFactuurveldenBij);
werkFactuurveldenBij();

for (const groep of document.querySelectorAll('[data-adres]')) {
    const soort = groep.dataset.adres;
    const postcode = groep.querySelector(`[name="${soort}postcode"]`);
    const huisnummer = groep.querySelector(`[name="${soort}huisnummer"]`);
    const straat = groep.querySelector(`[name="${soort}adres"]`);
    const plaats = groep.querySelector(`[name="${soort}plaats"]`);
    const land = groep.querySelector(`[name="${soort}land"]`);
    const melding = groep.querySelector('.adresmelding');
    let timer;
    let lopend;

    function zoekNaInvoer() {
        clearTimeout(timer);
        lopend?.abort();
        melding.textContent = '';
        const code = postcode.value.replace(/\s/g, '').toUpperCase();
        const nummer = huisnummer.value.trim();
        const landcode = land.value.trim().toLowerCase();
        if (groep.disabled || !/^[1-9][0-9]{3}[A-Z]{2}$/.test(code) || !nummer
            || !['', 'nederland', 'nl', 'netherlands'].includes(landcode)) {
            return;
        }

        timer = setTimeout(async () => {
            if (groep.disabled) return;
            const controller = new AbortController();
            lopend = controller;
            const oudeWaarden = [straat.value, plaats.value, land.value];
            melding.textContent = 'Adres opzoeken…';
            try {
                const zoektermen = new URLSearchParams({postcode: code, huisnummer: nummer});
                const antwoord = await fetch(`${melding.dataset.zoekUrl}?${zoektermen}`, {signal: controller.signal});
                if (!antwoord.ok) throw new Error();
                const {adres} = await antwoord.json();
                if (controller.signal.aborted || groep.disabled) return;
                if (!adres) {
                    melding.textContent = 'Geen eenduidig adres gevonden. Vul het adres handmatig in.';
                    return;
                }

                const extraRegels = straat.value.split('\n').slice(1);
                const nieuweStraat = [adres.straat, ...extraRegels].join('\n');
                for (const [index, [veld, waarde]] of [[straat, nieuweStraat], [plaats, adres.plaats], [land, adres.land]].entries()) {
                    if (veld.value === oudeWaarden[index]) veld.value = waarde;
                }
                melding.textContent = 'Adres opgehaald. Controleer de gegevens en pas ze zo nodig aan.';
            } catch (fout) {
                if (fout.name !== 'AbortError') melding.textContent = 'Adresdienst niet bereikbaar. Je kunt het adres handmatig invullen.';
            }
        }, 400);
    }

    postcode.addEventListener('input', zoekNaInvoer);
    huisnummer.addEventListener('input', zoekNaInvoer);
    land.addEventListener('input', () => {
        clearTimeout(timer);
        lopend?.abort();
        melding.textContent = '';
    });
}
