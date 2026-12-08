# Ensure XDG variables load even if a parent app pre-sets ZDOTDIR
[[ -z "$XDG_DATA_HOME" ]] && source "$HOME/.zshenv"

# Deduplicate PATH entries automatically
typeset -U path PATH
export PATH="/opt/homebrew/bin:$HOME/.cargo/bin:$HOME/.local/bin:$HOME/.local/share/mise/shims:$PATH"

export HOMEBREW_AUTO_UPDATE_SECS=86400

# Default programs
export EDITOR="nvim"
export DIFFPROG="nvim -d"
export VISUAL="nvim"

# Man pages & less colors
export LESS="-R"
export MANROFFOPT="-c"
export MANPAGER="sh -c 'col -bx | bat -l man -p'"

# GPG
export GNUPGHOME="${XDG_CONFIG_HOME}/gnupg"

# Optional local overrides
[[ -f "$ZDOTDIR/.zprofile.local" ]] && source "$ZDOTDIR/.zprofile.local"
