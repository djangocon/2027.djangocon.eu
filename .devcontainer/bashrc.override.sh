HISTFILE=~/.bash_history
PROMPT_COMMAND="history -a; $PROMPT_COMMAND"

source /entrypoint

set +o errexit
set +o pipefail
set +o nounset

eval "$(ssh-agent -s)"
