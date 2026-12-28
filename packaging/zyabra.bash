# bash completion for zyabra

_zyabra() {
  local cur prev
  COMPREPLY=()
  cur="${COMP_WORDS[COMP_CWORD]}"
  prev="${COMP_WORDS[COMP_CWORD-1]}"

  if [[ "$prev" == "--key" ]]; then
    COMPREPLY=( $(compgen -W "0x2C 0x71 99 2sh" -- "$cur") )
    return
  fi

  if [[ "$cur" == -* ]]; then
    COMPREPLY=( $(compgen -W "--key --help -h" -- "$cur") )
    return
  fi

  COMPREPLY=( $(compgen -W "help --key --help -h" -- "$cur") )
}

complete -F _zyabra zyabra
