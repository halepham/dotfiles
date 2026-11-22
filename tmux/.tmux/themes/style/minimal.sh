#!/usr/bin/env bash

theme="edge"
colorPath="${HOME}/.tmux/themes/color/$theme.sh"
. "$colorPath"
background=$windowBg

##
# left side of the statusbar
prefix="#[fg=$background,bg=#{?client_prefix,$prefixFlag,$leftFore},bold]"
envArgs="#{client_width} #{client_termname} #{q:session_name}"
envBadge="#(~/.tmux/scripts/env_info.sh $colorPath minimal left $envArgs)"
leftStatus="$prefix #S #[bg=$background]$envBadge"

##
# Right side of the statusbar
lowlight="#[fg=$rightFore,bg=$background,nobold]"
hightlight="#[fg=$background,bg=$rightFore,bold]"
reset="#[fg=$foreground,bg=$background,nobold]"
date="$lowlight%-d-%b %R"
hostname="$hightlight #(~/.tmux/scripts/env_info.sh $colorPath minimal right $envArgs) #[bg=$background]"
memCpuLoad="#(~/.tmux/scripts/mem_cpu_load.sh $colorPath minimal #{client_width})"
rightStatus="${memCpuLoad} $reset| ${date} ${hostname}"

##
# Windows status
active="#[fg=$winActFore,bg=#{?pane_synchronized,$syncFlag,$background},nobold]"
passive="#[fg=$winPasFore,bg=$background,nobold]"
winActive="$active#I:#W#F" # active window
winPassive="$passive#I:#W#F" # passive window

##
# Statusbar settings
tmux set-option -g window-active-style "bg=$background"
tmux set-option -g window-style "bg=$background"
tmux set-option -g pane-active-border-style "bg=$background,fg=$activePane"
tmux set-option -g pane-border-style "bg=$background,fg=$passivePane"
tmux set-option -g message-style "bg=$background,fg=$message"
tmux set-option -g status-style "bg=$background,fg=$message"

##
# print left side of the statusbar
tmux set-option -g status-left "$leftStatus" # sessionname

##
# print right side of the statusbar
tmux set-option -g status-right "$rightStatus" # date|time

##
# print windows status
tmux set-option -g window-status-separator " " # space between windows
tmux set-option -g window-status-current-format "$winActive" # active window
tmux set-option -g window-status-format "$winPassive" # passive windows

##
# Pane number display
tmux set-option -g display-panes-active-colour "$winActFore"
tmux set-option -g display-panes-colour "$winPasFore"

##
# Copy mode style
tmux set-option -g mode-style "bg=$modeBack,fg=$modeFore"

##
# Clock
tmux set-window-option -g clock-mode-colour "$clock"

#Bell
tmux set-window-option -g window-status-activity-style "bold"
tmux set-window-option -g window-status-bell-style "bold"
