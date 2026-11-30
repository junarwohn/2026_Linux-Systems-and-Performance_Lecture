#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source tools/params.sh >&2

setting()
{
    awk -v name="$1" -v dies="$2" -v planes="$3" -v page="$4" \
        -v scale="$5" -v tr="$6" -v prog="$7" -v bus="$8" '
        function min(a, b) { return a < b ? a : b }
        BEGIN {
            nand = 1600
            command = 1
            latency = scale * (command + tr + 4096 / nand + 4096 / bus)
            die_iops = 1e6 * dies / (scale * tr)
            nand_iops = 1e6 * nand / (scale * 4096)
            bus_iops = 1e6 / (scale * (command + 4096 / bus))
            iops = min(die_iops, min(nand_iops, bus_iops))
            write_mbps = min(dies * planes * page * 1024 / prog, min(nand, bus)) / scale
            printf "%s,%.2f,%.0f,%.0f,%.0f,%.0f,%.0f,%.2f\n", name,
                latency, 1e6 / latency, die_iops, nand_iops, bus_iops, iops, write_mbps
        }'
}

printf '%s\n' 'setting,qd1_device_us,qd1_device_iops,die_iops,nand_iops,bus_iops,qd32_ceiling_iops,write_ceiling_mbps'
for dies in 1 2 4 6 8; do
    setting "dies-$dies" "$dies" 2 16 4 120 1000 400
done
for planes in 1 2; do
    for page in 4 8 16; do
        setting "planes-$planes-page-$page" 2 "$planes" "$page" 1 120 1000 400
    done
done
read -r tr prog _ <<< "$L1_TIMES"
for dies in 1 2 4; do
    setting "qlc-ddr52-$dies" "$dies" 2 16 1 "${tr#*=}" "${prog#*=}" "${L1_BUS#*=}"
done
