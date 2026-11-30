#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source tools/params.sh

if (( $# > 1 )) || [[ ${1:-run1} =~ [^a-zA-Z0-9_-] ]]; then
    printf 'Usage: %s [run-tag]\n' "$0" >&2
    exit 2
fi
tag=${1:-run1}
csv=logs/l1/results.csv
header=name,keys,qd1_iops,qd1_fio_p50_us,qd1_dev_p50_us,qd32_iops,qd32_die_busy_pct,qd32_bus_busy_pct,write_mbps,write_die_busy_pct
mkdir -p logs/l1
if [[ ! -s $csv ]]; then
    printf '%s\n' "$header" > "$csv"
else
    read -r existing_header < "$csv"
    # l1_point.sh's echo can insert spaces that l1_check.sh treats as column names.
    if [[ $existing_header != "$header" && ${existing_header// /} == "$header" ]]; then
        sed -i '1s/, */,/g' "$csv"
    fi
fi
read -r -a nand_times <<< "$L1_TIMES"

measure()
{
    local name=$tag-$1
    shift
    if [[ -f $csv ]] && grep -q "^$name," "$csv"; then
        printf 'Skipping existing measurement: %s\n' "$name"
        return
    fi
    printf '+ bash tools/l1_point.sh %s %s\n' "$name" "$*"
    bash tools/l1_point.sh "$name" "$@"
    if ! grep -q "^$name," "$csv"; then
        printf 'No results row was recorded for %s\n' "$name" >&2
        return 1
    fi
}

for dies in 1 2 4 6 8; do
    measure "dies-$dies" "dies=$dies" time_scale=4
done

for planes in 1 2; do
    for page in 4 8 16; do
        measure "planes-$planes-page-$page" "planes=$planes" "page_kb=$page"
    done
done

for dies in 1 2 4; do
    measure "qlc-ddr52-$dies" "dies=$dies" "${nand_times[@]}" "$L1_BUS"
done
