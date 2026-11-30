#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source tools/params.sh
mkdir -p logs
if [[ $(id -u) != 0 ]]; then
    printf 'Run this script as root in the assignment VM.\n' >&2
    exit 1
fi

run()
{
    local label=$1
    shift
    {
        printf '$'
        printf ' %q' "$@"
        printf '\n'
        uname -r
        date -Iseconds
        TIMEFORMAT='elapsed_s=%R'
        time "$@"
    } 2>&1 | tee "logs/$label.txt"
}

case ${1:-} in
    l1)
        run "l1-sweep-${2:-run1}" bash tools/l1_sweep.sh "${2:-run1}"
        ;;
    l1-check)
        run l1-check bash tools/l1_check.sh
        ;;
    l2)
        tag=${2:-run1}
        run "l2-$tag-line" bash tools/l2_run.sh "$tag-line" -- -m line -n 1000 -s "$L2_LINE"
        run "l2-$tag-mine" bash tools/l2_run.sh "$tag-mine" -- -m policy -n 20000 -r 4000 \
            -s "$L2_LINE" -e "$L2_ERR" -t "$L2_DELAY" -b 64
        run "l2-$tag-mine-fdatasync" bash tools/l2_run.sh "$tag-mine-fdatasync" -- -m policy \
            -n 20000 -r 4000 -s "$L2_LINE" -e "$L2_ERR" -t "$L2_DELAY" -b 64 -y fdatasync
        for k in 1 4 16 64 256; do
            run "l2-$tag-k$k" bash tools/l2_run.sh "$tag-k$k" -- \
                -m batch -n 8192 -s "$L2_LINE" -k "$k"
        done
        ;;
    l2-check)
        run l2-check bash tools/l2_check.sh
        ;;
    l3)
        tag=${2:-run1}
        ota()
        {
            local name=$tag-$1
            shift
            run "l3-$name" env TS="${TS:-1}" bash tools/l3_run.sh "$name" \
                "$L3_N" "$L3_PERIOD" "$@"
        }
        ota base -- -s "$L3_OTA" -d
        ota rate -- -s "$L3_OTA" -m policy -r 30
        ota quiet -- -s "$L3_OTA" -m policy -c 128 -q 20
        ota ips suspend=ips -- -s "$L3_OTA" -d
        ota ipc suspend=ipc -- -s "$L3_OTA" -d
        ota buffered -- -s "$L3_OTA"
        ota quiet-64-10 -- -s "$L3_OTA" -m policy -c 64 -q 10
        ota quiet-256-40 -- -s "$L3_OTA" -m policy -c 256 -q 40
        ;;
    l3-check)
        shift
        label=check-ts${TS:-1}-${2:-default}-${4:-default}
        status=0
        run "l3-$label" env TS="${TS:-1}" bash tools/l3_check.sh "$@" || status=$?
        mkdir -p "logs/l3/$label"
        for raw in logs/l3/check-{base,policy}*; do
            [[ -f $raw ]] && cp -- "$raw" "logs/l3/$label/"
        done
        exit "$status"
        ;;
    l3-first)
        for variant in 64-10 128-10 128-20 256-40; do
            completed="logs/l3-first-$variant.txt"
            if [[ -f $completed ]] && grep -q '^first_read .* 4096$' "$completed" &&
                grep -q '^elapsed_s=' "$completed"; then
                continue
            fi
            chunk=${variant%-*}
            quiet=${variant#*-}
            cmd="bash tools/l3_run.sh first-$variant $L3_N $L3_PERIOD -- -s $L3_OTA -m policy -c $chunk -q $quiet"
            run "l3-first-$variant" env TS="${TS:-1}" bpftrace analysis/burst_first.bt -c "$cmd"
        done
        ;;
    l2-delay)
        for delay in "$L2_DELAY" "$((L2_DELAY * 10))"; do
            run "checkoff-cost-$delay" bash tools/l2_run.sh "checkoff-cost-$delay" -- \
                -m policy -n 600 -r 200 -s "$L2_LINE" -e 0 -t "$delay" -b 64
        done
        ;;
    checkoff)
        qd4()
        (
            set -x
            trap 'bash tools/emmc.sh down' EXIT
            bash tools/emmc.sh up dies=4 time_scale=4
            export EMMC_CTL=/tmp/emmcsim.ctl
            ./bin/emmcctl reset
            fio --name=qd4 --filename=/dev/nbd0 --direct=1 --ioengine=libaio \
                --rw=randread --bs=4k --iodepth=4 --size=512M --runtime=3 --time_based \
                --output-format=json --output=logs/checkoff-qd4-fio.json
            ./bin/emmcctl stat raw > logs/checkoff-qd4-stat.raw
        )
        long_delay()
        (
            set -x
            trap 'bash tools/emmc.sh down' EXIT
            bash tools/emmc.sh up
            bash tools/emmc.sh mkfs
            ack=logs/l2/checkoff-long-delay-ack.txt
            ./bin/logger -f /mnt/emmc/pc.log -m policy -r 200 -s "$L2_LINE" -e 0 \
                -t "$((L2_DELAY * 10))" -b 64 -n 100000000 -a "$ack" \
                > logs/l2/checkoff-long-delay-logger.txt 2>&1 &
            pid=$!
            sleep 1.82
            bash tools/emmc.sh powercut
            wait "$pid" || true
            bash tools/emmc.sh restore
            ./bin/logger -c /mnt/emmc/pc.log -a "$ack"
        )
        run checkoff-qd4 qd4
        run checkoff-page4 bash tools/l2_run.sh checkoff-page4 page_kb=4 -- \
            -m line -n 1000 -s "$L2_LINE"
        run checkoff-long-delay long_delay
        run checkoff-quiet-off env TS=4 bash tools/l3_run.sh checkoff-quiet-off \
            "$L3_N" "$L3_PERIOD" -- -s "$L3_OTA" -m policy -c 128 -q 0
        run checkoff-ipc-one env TS=4 bash tools/l3_run.sh checkoff-ipc-one \
            "$L3_N" "$L3_PERIOD" suspend=ipc suspend_max=1 -- -s "$L3_OTA" -d
        run checkoff-rate8 env TS=4 bash tools/l3_run.sh checkoff-rate8 \
            "$L3_N" "$L3_PERIOD" -- -s "$L3_OTA" -m policy -r 8
        ;;
    reliability)
        tag=${2:-run1}
        run "rel-$tag-up" bash tools/emmc.sh up read_retry_pct=30
        trap 'bash tools/emmc.sh down' EXIT
        export EMMC_CTL=/tmp/emmcsim.ctl
        for age in old new; do
            if [[ $age == new ]]; then
                run "rel-$tag-rewrite" fio --name=rewrite --filename=/dev/nbd0 \
                    --direct=1 --rw=write --bs=1M --size=256M --end_fsync=1
            fi
            ./bin/emmcctl reset
            run "rel-$tag-$age-fio" fio --name="$age" --filename=/dev/nbd0 \
                --direct=1 --ioengine=libaio --rw=randread --bs=4k --iodepth=1 \
                --size=256M --runtime=5 --time_based --output-format=json
            run "rel-$tag-$age" ./bin/emmcctl stat
            ./bin/emmcctl stat raw > "logs/rel-$tag-$age.raw"
            ./bin/emmcctl trace > "logs/rel-$tag-$age-trace.csv"
        done
        ;;
    *)
        printf 'Usage: %s l1|l1-check|l2|l2-check|l2-delay|l3|l3-check|l3-first|reliability|checkoff [args ...]\n' "$0" >&2
        exit 2
        ;;
esac
