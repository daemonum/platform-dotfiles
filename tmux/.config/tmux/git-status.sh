#!/usr/bin/env bash
# tmux status: git branch + status from starship, as tmux style strings.
set -u

[ -n "${1:-}" ] || exit 0
conf_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" 2>/dev/null && pwd) || exit 0
cd -- "$1" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0

export STARSHIP_CONFIG="$conf_dir/starship.toml"
export STARSHIP_SHELL=bash # keep zsh %{...%} prompt escaping out of the output

ansi_to_tmux() {
  awk '
    BEGIN { split("black red green yellow blue magenta cyan white", name, " ") }
    function sgr(c, fg) {
      fg = (c >= 30 && c <= 37) ? c - 30 : (c >= 90 && c <= 97) ? c - 90 : -1
      if (fg >= 0) return "#[fg=" name[fg + 1] "]"
      if (c == 0) return "#[default]"
      if (c == 1) return "#[bold]"
      if (c == 2) return "#[dim]"
      if (c == 3) return "#[italics]"
      if (c == 4) return "#[underscore]"
      if (c == 7) return "#[reverse]"
      if (c == 39) return "#[fg=default]"
      return ""
    }
    {
      out = ""
      while (match($0, /\033\[[0-9;]*m/)) {
        out = out substr($0, 1, RSTART - 1)
        n = split(substr($0, RSTART + 2, RLENGTH - 3), a, ";")
        for (i = 1; i <= n; i++) out = out sgr(a[i])
        $0 = substr($0, RSTART + RLENGTH)
      }
      print out $0
    }'
}

branch=$(starship module git_branch 2>/dev/null | ansi_to_tmux)
status=$(starship module git_status 2>/dev/null | ansi_to_tmux)
line=$(printf '%s %s' "$branch" "$status" | sed -e 's/[[:space:]]*$//')
line=${line%"#[default]"}
printf '%s#[default]\n' "$line"
