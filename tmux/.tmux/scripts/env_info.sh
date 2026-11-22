#!/usr/bin/env bash
# Status line: environment badge (ssh, nested tmux, docker) and host label.
# Usage: env_info.sh <color file> <block|minimal> <left|right> <client width>
#                    <client termname> <session>
#   left  prints the badge with style codes, or nothing when tmux runs locally
#   right prints the host label as plain text

source "$( dirname "${BASH_SOURCE[0]}" )/status_width.sh"
dockerEnvFile="/.dockerenv"
cgroupFile="/proc/1/cgroup"
hostLength=7

# SSH_CONNECTION of the session; tmux updates it on each attach, so it
# reflects how the current client connected
function ssh_connection() {
    local value
    value=$( tmux show-environment -t "$1" SSH_CONNECTION 2>/dev/null ) || return
    [[ "$value" == SSH_CONNECTION=* ]] && echo "${value#SSH_CONNECTION=}"
}

# Print docker, tmux, ssh, or local, highest priority first.
# A nested tmux client inherits TERM from the outer tmux (tmux-* or
# screen-*), and ssh forwards TERM, so the check also works over ssh.
function detect_env() {
    if [[ -e "$dockerEnvFile" ]] || grep -qE 'docker|containerd' "$cgroupFile" 2>/dev/null; then
        echo docker
    elif [[ "$1" == tmux* || "$1" == screen* ]]; then
        echo tmux
    elif [[ -n "$(ssh_connection "$2")" ]]; then
        echo ssh
    else
        echo local
    fi
}

# badge_label <env> <level>
function badge_label() {
    [[ "$1" == local ]] && return
    if [[ "$2" == large ]]; then
        echo "$1"
    else
        local label=${1:0:1}
        echo "${label^^}"
    fi
}

# host_label <env> <level> <hostname>
# A container hostname defaults to a 12-character ID, so truncate it at
# every level.
function host_label() {
    if [[ "$2" == large && "$1" != docker ]]; then
        echo "$3"
    else
        echo "${3:0:$hostLength}"
    fi
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    source "$1"
    style=$2
    level=$( width_level "$4" )
    env=$( detect_env "$5" "$6" )
    case $3 in
        left)
            label=$( badge_label "$env" "$level" )
            [[ -n "$label" ]] || exit 0
            case $env in
                ssh)    color=$leftFore ;;
                tmux)   color=$green ;;
                docker) color=$cyan ;;
            esac
            if [[ "$style" == minimal ]]; then
                reset=$windowBg
            else
                reset=$statusBg
            fi
            printf '#[fg=%s,bg=%s,bold] %s #[bg=%s]' "$color" "$leftBack" "$label" "$reset"
            ;;
        right)
            host_label "$env" "$level" "$( hostname 2>/dev/null || cat /proc/sys/kernel/hostname )"
            ;;
    esac
fi
