#!/usr/bin/env bash
# Client width thresholds (in columns) shared by the status bar scripts.

largeWidth=140
mediumWidth=110

# Print the status bar level for a client width: large, medium, or small.
# A missing or non-numeric width gives large, so callers without a width
# keep the full status bar.
function width_level() {
    if [[ ! "$1" =~ ^[0-9]+$ ]] || (( $1 >= largeWidth )); then
        echo large
    elif (( $1 >= mediumWidth )); then
        echo medium
    else
        echo small
    fi
}
