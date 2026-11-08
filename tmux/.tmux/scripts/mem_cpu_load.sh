#!/usr/bin/env bash
# Status line: memory, CPU, GPU and load average.
# Usage: mem_cpu_load.sh <color file> [block|minimal]

source "$1"
style=${2:-block}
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

# Print temperature
function temp_text() {
    [[ -n "$1" ]] && printf ' #[fg=%s]%s°' "$(temp_color "$1")" "$1"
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

# Memory usage
function memory() {
    local used total percent
    read -r used total percent < <( awk '
        { v[$1] = $2 }
        END {
            used = v["MemTotal:"] - v["MemFree:"] - v["Buffers:"] - v["Cached:"] \
                 - v["SReclaimable:"] + v["Shmem:"]
            printf "%.2f %.1f %d", used / 1048576, v["MemTotal:"] / 1048576,
                   used * 100 / v["MemTotal:"]
        }' /proc/meminfo )
    module "$(usage_color "$percent")" M "${used}G/${total}G"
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

# CPU usage
function cpu() {
    local cur pre idle total usage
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
    # usage in tenths of a percent
    usage=$(( (total - idle) * 1000 / total ))

    module "$(usage_color $(( usage / 10 )))" C \
        "$( printf '%d.%d%%' $(( usage / 10 )) $(( usage % 10 )) )$(temp_text "$(cpu_temp)")"
}

# GPU usage
function gpu() {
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
    (( total > 0 )) || return

    module "$(usage_color $(( used * 100 / total )))" G \
        "$( awk -v u="$used" -v t="$total" 'BEGIN { printf "%.2fG/%.1fG", u / 2^30, t / 2^30 }' )$(temp_text "$temp")"
}

# Load average
function load_average() {
    local l1 l5 l15 rest
    read -r l1 l5 l15 rest < /proc/loadavg
    module "$loadFg" L "$l1 $l5 $l15"
}

printf '%s %s %s %s' "$(cpu)" "$(gpu)" "$(memory)" "$(load_average)"
