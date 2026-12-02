#!/usr/bin/env bash
set -euo pipefail

: "${FILAMENT_DATA:?Stel een tijdelijke datamap in}"
if [[ -e "$FILAMENT_DATA/filament.sqlite3" ]]; then
    echo "De upgradecontrole vereist een lege datamap." >&2
    exit 1
fi

if [[ "${GITHUB_REF_TYPE:-}" == tag ]]; then
    vorige=$(git tag --merged HEAD --sort=-version:refname --list 'v[0-9]*' | awk -v nu="$GITHUB_REF_NAME" '$0 != nu' | sed -n '1p')
else
    vorige=$(git tag --merged HEAD --sort=-version:refname --list 'v[0-9]*' | sed -n '1p')
fi
[[ -n "$vorige" ]]
mkdir -p "$FILAMENT_DATA"
vorige_map=$(mktemp -d)
trap 'git worktree remove "$vorige_map" --force' EXIT
git worktree add --detach "$vorige_map" "$vorige"
(
    cd "$vorige_map"
    python manage.py migrate --noinput
    python manage.py shell -c '
from bibliotheek.models import Filament, Rol
kleur = Filament.objects.create(merk="Upgradecontrole", kleur="Rood", materiaal="PLA")
Rol.objects.create(filament=kleur, restgewicht_gram=435)
'
)
python manage.py migrate --noinput
python manage.py shell -c '
from bibliotheek.models import Rol
assert Rol.objects.get(filament__merk="Upgradecontrole").restgewicht_gram == 435
'
