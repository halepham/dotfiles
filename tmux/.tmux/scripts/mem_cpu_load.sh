#!/usr/bin/env bash
# Status line: memory, CPU, GPU and load average.
# Usage: mem_cpu_load.sh <color file> [block|minimal] [client width]

source "$( dirname "${BASH_SOURCE[0]}" )/status_width.sh"
cpuState="/tmp/tmux-${UID}-cpu.stat"

# Color by usage percent
function usage_color() {
    if (( $1 < 20 )); then
        echo "$green"
    elif (( $1 < 50 )); then
        echo "$yellow"
    elif (( $1 < 80 )); then
        echo "$orange"
    else
        echo "$red"
    fi
}

# Color by temperature
function temp_color() {
    if (( $1 < 60 )); then
        echo "$green"
    elif (( $1 < 70 )); then
        echo "$yellow"
    elif (( $1 < 80 )); then
        echo "$orange"
    else
        echo "$red"
    fi
}

# Fixed-width percent (5 chars) from tenths of a percent: 452 -> "45.2%"
function fmt_percent() {
    if (( $1 >= 1000 )); then
        printf ' 100%%'
    else
        printf '%2d.%d%%' $(( $1 / 10 )) $(( $1 % 10 ))
    fi
}

# Fixed-width temperature (3 chars); 100 or more does not fit, so print 99+
function fmt_temp() {
    [[ -n "$1" ]] || return
    if (( $1 >= 100 )); then
        printf '99+'
    else
        printf '%2d°' "$1"
    fi
}

# used/total in GiB; used is padded to the width of total so the text
# length stays constant for a given device
function fmt_size() {
    awk -v u="$1" -v t="$2" 'BEGIN {
        total = sprintf("%.1f", t / 2^30)
        printf "%*.1fG/%sG", length(total), u / 2^30, total
    }'
}

# Print temperature
function temp_text() {
    [[ -n "$1" ]] && printf ' #[fg=%s]%s' "$(temp_color "$1")" "$(fmt_temp "$1")"
}

# Print one module: module <color> <label> <content>
function module() {
    if [[ "$style" == "minimal" ]]; then
        printf '#[fg=%s,bg=%s,nobold]%s:%s' "$1" "$windowBg" "$2" "$3"
    else
        printf '#[fg=%s,bg=%s,bold] %s #[fg=%s,bg=%s,nobold] %s #[bg=%s]' \
            "$blockBg" "$1" "$2" "$1" "$blockBg" "$3" "$statusBg"
    fi
}

# Memory: <used bytes> <total bytes>
function read_memory() {
    awk '
        { v[$1] = $2 }
        END {
            used = v["MemTotal:"] - v["MemFree:"] - v["Buffers:"] - v["Cached:"] \
                 - v["SReclaimable:"] + v["Shmem:"]
            printf "%d %d", used * 1024, v["MemTotal:"] * 1024
        }' /proc/meminfo
}

# CPU temperature
function cpu_temp() {
    local hwmon label input
    for hwmon in /sys/class/hwmon/hwmon*; do
        case $( cat "$hwmon/name" 2>/dev/null ) in
            coretemp) label="Package id 0" ;;
            k10temp)  label="Tctl" ;;
            *) continue ;;
        esac
        for input in "$hwmon"/temp*_input; do
            if [[ "$( cat "${input%_input}_label" 2>/dev/null )" == "$label" ]]; then
                echo $(( $( cat "$input" ) / 1000 ))
                return
            fi
        done
        [[ -r "$hwmon/temp1_input" ]] && echo $(( $( cat "$hwmon/temp1_input" ) / 1000 ))
        return
    done
}

# CPU: <usage in tenths of a percent> [temperature]
function read_cpu() {
    local cur pre idle total
    cur=$( awk '/^cpu /{ print $5 + $6, $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9 }' /proc/stat )
    if [[ -r "$cpuState" ]]; then
        pre=$( cat "$cpuState" )
    else
        pre=$cur
        sleep 1
        cur=$( awk '/^cpu /{ print $5 + $6, $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9 }' /proc/stat )
    fi
    echo "$cur" > "$cpuState"

    read -r -a values <<< "$cur $pre"
    idle=$(( values[0] - values[2] ))
    total=$(( values[1] - values[3] ))
    (( total <= 0 )) && total=1
    echo "$(( (total - idle) * 1000 / total )) $(cpu_temp)"
}

# GPU: <used bytes> <total bytes> [temperature], or nothing without a GPU
function read_gpu() {
    local used=0 total=0 temp="" u t c dev hwmon
    if command -v nvidia-smi &>/dev/null; then
        while IFS=', ' read -r u t c; do
            [[ "$u" =~ ^[0-9]+$ && "$t" =~ ^[0-9]+$ ]] || continue
            (( used += u * 1024 * 1024, total += t * 1024 * 1024 ))
            [[ "$c" =~ ^[0-9]+$ ]] && (( c > ${temp:-0} )) && temp=$c
        done < <( timeout 2 nvidia-smi --format=csv,noheader,nounits \
                  --query-gpu=memory.used,memory.total,temperature.gpu 2>/dev/null )
    fi
    for dev in /sys/class/drm/card[0-9]*/device; do
        [[ -r "$dev/mem_info_vram_total" ]] || continue
        (( used += $( cat "$dev/mem_info_vram_used" ) ))
        (( total += $( cat "$dev/mem_info_vram_total" ) ))
        for hwmon in "$dev"/hwmon/hwmon*; do
            [[ -r "$hwmon/temp1_input" ]] || continue
            c=$(( $( cat "$hwmon/temp1_input" ) / 1000 ))
            (( c > ${temp:-0} )) && temp=$c
        done
    done
    (( total > 0 )) && echo "$used $total $temp"
}

# Load average: <1 min> <5 min> <15 min>
function read_load() {
    local l1 l5 l15 rest
    read -r l1 l5 l15 rest < /proc/loadavg
    echo "$l1 $l5 $l15"
}

# Print the status line for a style and a client width.
# medium omits the load average; small also omits temperatures and shows
# GPU and memory as percentages.
function status_line() {
    local style=$1 level usage temp used total parts=()
    level=$( width_level "$2" )

    read -r usage temp <<< "$(read_cpu)"
    [[ "$level" == small ]] && temp=""
    parts+=( "$(module "$(usage_color $(( usage / 10 )))" C \
        "$(fmt_percent "$usage")$(temp_text "$temp")")" )

    read -r used total temp <<< "$(read_gpu)"
    if [[ -n "$total" ]]; then
        if [[ "$level" == small ]]; then
            parts+=( "$(module "$(usage_color $(( used * 100 / total )))" G \
                "$(fmt_percent $(( used * 1000 / total )))")" )
        else
            parts+=( "$(module "$(usage_color $(( used * 100 / total )))" G \
                "$(fmt_size "$used" "$total")$(temp_text "$temp")")" )
        fi
    fi

    read -r used total <<< "$(read_memory)"
    if [[ "$level" == small ]]; then
        parts+=( "$(module "$(usage_color $(( used * 100 / total )))" M \
            "$(fmt_percent $(( used * 1000 / total )))")" )
    else
        parts+=( "$(module "$(usage_color $(( used * 100 / total )))" M \
            "$(fmt_size "$used" "$total")")" )
    fi

    [[ "$level" == large ]] && parts+=( "$(module "$loadFg" L "$(read_load)")" )

    local IFS=' '
    printf '%s' "${parts[*]}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    source "$1"
    status_line "${2:-block}" "$3"
fi
