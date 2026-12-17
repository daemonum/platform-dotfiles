# >> ZINIT
export XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
ZINIT_HOME="$XDG_DATA_HOME/zinit/zinit.git"

if [[ ! -d "$ZINIT_HOME" ]]; then
  echo "Installing Zinit..."
  git clone --depth=1 https://github.com/zdharma-continuum/zinit.git "$ZINIT_HOME"
fi

source "${ZINIT_HOME}/zinit.zsh"

# >> ZSH PLUGINS
zinit light zsh-users/zsh-completions
zinit light Aloxaf/fzf-tab
zinit light zsh-users/zsh-autosuggestions
zinit light zsh-users/zsh-history-substring-search
zinit light jeffreytse/zsh-vi-mode
zinit light zdharma-continuum/fast-syntax-highlighting

# Bold = installed/known command (red bold = not found, plugin default)
for s in command builtin alias function precommand hashed-command; do
  FAST_HIGHLIGHT_STYLES[${FAST_THEME_NAME}unknown-token]='fg=red'
  FAST_HIGHLIGHT_STYLES[${FAST_THEME_NAME}$s]='bold'
done

# >> OH-MY-ZSH SNIPPETS
zinit snippet OMZP::git
ZSH_TMUX_FIXTERM=false
zinit snippet OMZP::tmux
zinit snippet OMZP::extract
zinit snippet OMZP::colored-man-pages
