#!/bin/sh
# DeepSeek V4.1 Flash, UD-IQ3_S weights with the Q5_K engram table; see the script it calls.
exec "$(dirname "$0")/llama-deepseek41-engram-q5k.sh" UD-IQ3_S 00008 "$@"
