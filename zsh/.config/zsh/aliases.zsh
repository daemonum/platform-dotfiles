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

# Claude as read-only architect (planner only, guarded Bash); plain claude stays a normal assistant.
architect() {
    local settings="$HOME/.claude/architect-settings.json" prompt="$HOME/.claude/architect.md"
    if [[ ! -r "$prompt" || ! -r "$settings" ]]; then
        print -u2 "architect: missing $prompt or $settings; run: stow -R claude"
        return 1
    fi
    if claude --help 2>&1 | grep -q -- --append-system-prompt-file; then
        claude --settings "$settings" --append-system-prompt-file "$prompt" "$@"
    else
        claude --settings "$settings" --append-system-prompt "$(<"$prompt")" "$@"
    fi
}
