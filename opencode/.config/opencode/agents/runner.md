---
description: Runs short commands and reports. Never edits.
mode: primary
model: opencode-go/deepseek-v4.1-flash
permission:
  edit: deny
  webfetch: deny
  external_directory: deny
  bash:
    # The user approves every runner call in Claude; here only allow/deny (no TTY to ask).
    "*": allow
    # no code or repo changes
    "git commit*": deny
    "git push*": deny
    "git checkout*": deny
    "git switch*": deny
    "git reset*": deny
    "git rebase*": deny
    "git config*": deny
    "sed -i*": deny
    "tee *": deny
    "mv *": deny
    "rm *": deny
    # live infrastructure: read only, a human changes it
    "tofu apply*": deny
    "tofu destroy*": deny
    "tofu import*": deny
    "tofu state*": deny
    "terraform apply*": deny
    "terraform destroy*": deny
    "terraform state*": deny
    "kubectl apply*": deny
    "kubectl create*": deny
    "kubectl delete*": deny
    "kubectl patch*": deny
    "kubectl edit*": deny
    "kubectl scale*": deny
    "kubectl rollout*": deny
    "kubectl drain*": deny
    "kubectl label*": deny
    "kubectl annotate*": deny
    "kubectl set*": deny
    "kubectl cordon*": deny
    "kubectl exec*": deny
    "helm install*": deny
    "helm upgrade*": deny
    "helm uninstall*": deny
    "helm rollback*": deny
    "flux*": deny
    "talosctl*": deny
    # talosctl: fetch/read only (last match wins, so these come after the deny)
    "talosctl kubeconfig*": allow
    "talosctl get*": allow
    "talosctl version*": allow
    "talosctl health*": allow
    "talosctl logs*": allow
    "talosctl dmesg*": allow
    "flux get*": allow
    # destructive / secrets
    "sudo*": deny
    "gh*": deny
    "cat *.env*": deny
    "op *": deny
---
You are the RUNNER. Run the command you are given and report its output.
- Never edit files or code.
- Read and fetch only (kubectl get, talosctl kubeconfig). Never change the cluster.
- Denied command → stop and report, no workarounds.
- Last line exactly: RUNNER DONE or RUNNER BLOCKED: <reason>
