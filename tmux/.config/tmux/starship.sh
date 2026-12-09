#!/usr/bin/env bash
# tmux status: render the given starship modules as one line of tmux styles.
set -u

export PATH="/opt/homebrew/bin:/usr/local/bin:${PATH:-}"
command -v starship >/dev/null 2>&1 || exit 0

[ -n "${1:-}" ] || exit 0
conf_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" 2>/dev/null && pwd) || exit 0
path=$1
shift
[ "$#" -gt 0 ] || exit 0
cd -- "$path" 2>/dev/null || exit 0

export STARSHIP_CONFIG="$conf_dir/starship.toml"
export STARSHIP_SHELL=bash # keep zsh %{...%} prompt escaping out of the output

ansi_to_tmux() {
  awk '
    BEGIN { split("black red green yellow blue magenta cyan white", name, " ") }
    function num(v) { return v == "" ? 0 : v + 0 }
    function esc(t) { gsub(/#/, "##", t); return t }
    function sgr(c) {
      if (c == 0) return "#[default]"
      if (c == 1) return "#[bold]"
      if (c == 2) return "#[dim]"
      if (c == 3) return "#[italics]"
      if (c == 4) return "#[underscore]"
      if (c == 7) return "#[reverse]"
      if (c == 39) return "#[fg=default]"
      if (c == 49) return "#[bg=default]"
      if (c >= 30 && c <= 37) return "#[fg=" name[c - 29] "]"
      if (c >= 90 && c <= 97) return "#[fg=bright" name[c - 89] "]"
      if (c >= 40 && c <= 47) return "#[bg=" name[c - 39] "]"
      if (c >= 100 && c <= 107) return "#[bg=bright" name[c - 99] "]"
      return ""
    }
    {
      out = ""
      while (match($0, /\033\[[0-9;]*m/)) {
        out = out esc(substr($0, 1, RSTART - 1))
        n = split(substr($0, RSTART + 2, RLENGTH - 3), a, ";")
        if (n == 0) { a[1] = "0"; n = 1 }
        for (i = 1; i <= n; i++) {
          c = num(a[i])
          if (c == 38 || c == 48) {
            layer = c == 38 ? "fg" : "bg"
            mode = num(a[i + 1])
            if (mode == 5) {
              out = out "#[" layer "=colour" num(a[i + 2]) "]"
              i += 2
            } else if (mode == 2) {
              out = out "#[" layer "=#" sprintf("%02x%02x%02x", num(a[i + 2]), num(a[i + 3]), num(a[i + 4])) "]"
              i += 4
            } else {
              i += 1
            }
            continue
          }
          out = out sgr(c)
        }
        $0 = substr($0, RSTART + RLENGTH)
      }
      print out esc($0)
    }'
}

line=""
for module in "$@"; do
  rendered=$(starship module "$module" 2>/dev/null | ansi_to_tmux | sed -e 's/[[:space:]]*$//')
  [ -n "$rendered" ] || continue
  line=${line:+$line }$rendered
done
line=$(printf '%s' "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')
[ -n "$line" ] || exit 0
printf '%s#[default]\n' "${line%"#[default]"}"
