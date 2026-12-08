# Tell terminal apps that 24-bit color is supported.
export COLORTERM=truecolor

# Allow GPG passphrase prompts in this terminal.
export GPG_TTY="$(tty)"

# Prevent Ctrl-S from pausing terminal output.
stty stop undef

# Allow comments in interactive commands.
setopt interactive_comments

# History configuration.
HISTFILE="$ZDOTDIR/.zhistory"
HISTSIZE=50000
SAVEHIST=50000
setopt EXTENDED_HISTORY
setopt INC_APPEND_HISTORY_TIME
setopt HIST_IGNORE_DUPS
setopt HIST_IGNORE_SPACE
setopt HIST_EXPIRE_DUPS_FIRST
setopt HIST_REDUCE_BLANKS

# Shell options.
setopt AUTOCD
setopt NOBEEP
setopt NUMERIC_GLOB_SORT
ZVM_CURSOR_STYLE_ENABLED=false
export ZSH_AUTOSUGGEST_BUFFER_MAX_SIZE=20

# Load modular configuration files & plugins (must load before compinit).
source "$ZDOTDIR/fzf.zsh"
source "$ZDOTDIR/plugins.zsh"
[[ -f "$ZDOTDIR/.secrets.d/secrets.zsh" ]] && source "$ZDOTDIR/.secrets.d/secrets.zsh"

# Completion configuration.
autoload -Uz compinit
compinit
zinit cdreplay -q
_comp_options+=(globdots)

# Load GNU ls colors when dircolors is available.
command -v dircolors >/dev/null 2>&1 && eval "$(dircolors -b)"

zstyle ':completion:*' menu select=2
zstyle ':completion:*' auto-description 'specify: %d'
zstyle ':completion:*' matcher-list '' 'm:{a-z}={A-Z}' 'm:{a-zA-Z}={A-Za-z}' 'r:|[._-]=* r:|=* l:|=*'
zstyle ':completion:*' completer _expand _complete _correct _approximate
zstyle ':completion:*' format 'Completing %d'
zstyle ':completion:*' group-name ''
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"
zstyle ':completion:*' list-prompt '%SAt %p: Hit TAB for more, or the character to insert%s'
zstyle ':completion:*' select-prompt '%SScrolling active: current selection at %p%s'
zstyle ':completion:*' use-compctl false
zstyle ':completion:*' verbose true

# fzf-tab configuration (deduplicated).
zstyle ':fzf-tab:*' use-fzf-default-opts yes
zstyle ':fzf-tab:complete:cd:*' fzf-preview 'eza --icons=always --color=always $realpath'
zstyle ':fzf-tab:complete:*' fzf-flags '--height=60% --layout=reverse --border'

# Use Vim key bindings.
bindkey -v

# Keep Home, End, and Delete keys working.
bindkey "\e[1~" beginning-of-line
bindkey "\e[H"  beginning-of-line
bindkey "\e[7~" beginning-of-line
bindkey "\e[4~" end-of-line
bindkey "\e[F"  end-of-line
bindkey "\e[8~" end-of-line
bindkey "\e[3~" delete-char

# Set key bindings & fzf shell integration after zsh-vi-mode initializes.
zvm_after_init() {
  if [[ -f "/opt/homebrew/opt/fzf/shell/key-bindings.zsh" ]]; then
    source "/opt/homebrew/opt/fzf/shell/key-bindings.zsh"
    source "/opt/homebrew/opt/fzf/shell/completion.zsh"
  fi
  bindkey '^[[1;5C' forward-word                    # Ctrl+Right: move forward one word
  bindkey '^[[1;5D' backward-word                   # Ctrl+Left: move backward one word
  bindkey '^F'      _fzf_file_no_hidden             # Ctrl+F: open the fzf file picker
  bindkey '^\'      autosuggest-toggle              # Ctrl+\: toggle autosuggestions
  bindkey '^[[A'    history-substring-search-up     # Up: search history
  bindkey '^[[B'    history-substring-search-down   # Down: search history
}

# Load aliases (must load after compinit so compdef eza=ls works).
source "$ZDOTDIR/aliases.zsh"

# Configure Node Version Manager.
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && source "$NVM_DIR/nvm.sh"
[ -s "$NVM_DIR/bash_completion" ] && source "$NVM_DIR/bash_completion"

# Load Zoxide for fast directory navigation.
eval "$(zoxide init zsh)"

# Rename tmux windows when the directory changes.
if [ -n "$TMUX" ]; then
  autoload -Uz add-zsh-hook
  tmux_rename_window() {
    tmux rename-window "$(~/.tmux/scripts/window-name.sh "$PWD")" 2>/dev/null
  }
  add-zsh-hook chpwd tmux_rename_window
  tmux_rename_window # Run on shell startup.
fi

# Set the terminal title to the current directory.
precmd() {
  print -Pn "\e]2;${PWD/#$HOME/~}\a"
}

# Enable bracketed paste handling.
autoload -Uz bracketed-paste-magic
zle -N bracketed-paste bracketed-paste-magic

# Load local settings if present.
[ -f "$ZDOTDIR/.zshrc.local" ] && . "$ZDOTDIR/.zshrc.local"

# Limit nested function calls to 100 levels.
FUNCNEST=100

# Let Starship handle the virtual environment name in the prompt.
export VIRTUAL_ENV_DISABLE_PROMPT=1

# Initialize Starship for zsh.
eval "$(starship init zsh)"

# Define a function to run Claude with leader settings and system prompt.
lead() {
  claude --settings ~/.claude/leader-settings.json \
         --append-system-prompt "$(cat ~/.claude/leader.md)" "$@"
}