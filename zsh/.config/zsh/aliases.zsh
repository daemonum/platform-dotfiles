# =========================================================
# >> COMMON COMMANDS
# =========================================================

alias cat='bat'
alias d='docker'
alias b='brew'
alias tf='terraform'
alias a='ansible'
alias ap='ansible-playbook'
alias n='nvim'
alias c='clear'

# =========================================================
# >> DIRECTORY NAVIGATION
# =========================================================

alias cd='z'
alias -- -='cd -'

lf() { 
    tmp=$(mktemp)
    command lf -last-dir-path="$tmp" "$@"
    if [ -f "$tmp" ]; then
        dir=$(cat "$tmp")
        rm -f "$tmp"
        [ -d "$dir" ] && [ "$dir" != "$(pwd)" ] && cd "$dir"
    fi
}

# =========================================================
# >> FILE AND DIRECTORY LISTING
# =========================================================

alias l='eza --icons=always --group-directories-first -F -X -1'
alias ls='eza --icons=always --group-directories-first'
alias lt='eza --icons=always --group-directories-first -F -X -1 --tree'
alias la='eza --icons=always --group-directories-first -a -F -X -1'
alias lat='eza --icons=always --group-directories-first -a -F -X -1 --tree'
alias ll='eza --icons=always --group-directories-first -F -X -1 -l'
alias llt='eza --icons=always --group-directories-first --tree -F -X -1 -l'
alias lla='eza --icons=always --group-directories-first -a -F -X -1 -l'
alias llat='eza --icons=always --group-directories-first -a --tree -F -X -1 -l'
compdef eza=ls

# =========================================================
# >> SEARCHING AND COMPARING
# =========================================================

alias grep='rg --color=auto'
alias diff='diff --color=auto'
alias df='df -h'

# =========================================================
# >> GIT ALIASES
# =========================================================

alias glog='PAGER="less -F -X" git log'                              
alias gadog='PAGER="less -F -X" git log --all --decorate --oneline --graph'

# =========================================================
# >> KUBERNETES ALIASES
# =========================================================

alias k='kubectl'
alias h='helm'
alias kctx='kubectl config use-context'
alias kns='kubectl config set-context --current --namespace'

# Facilitator mode (read-only planner, guarded Bash) is now the default for every claude session.
# plain starts a normal session with the role off and without your user settings.
# Keep plain-settings.json in sync with the base parts of settings.json.
plain() {
    local settings="$HOME/.claude/plain-settings.json"
    if [[ ! -r "$settings" ]]; then
        print -u2 "plain: missing $settings; run: stow -R claude"
        return 1
    fi
    claude --setting-sources project,local --settings "$settings" \
        --append-system-prompt "The FACILITATOR role in CLAUDE.md does not apply in this session. You are a normal assistant." "$@"
}

# architect is kept for habit; facilitator is the default, so it just starts claude.
architect() {
    claude "$@"
}
