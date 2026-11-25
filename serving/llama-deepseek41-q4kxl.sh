#!/bin/sh
# DeepSeek V4.1 Flash, UD-Q4_K_XL weights with the Q5_K engram table; see the script it calls.
exec "$(dirname "$0")/llama-deepseek41-engram-q5k.sh" UD-Q4_K_XL 00009 "$@"
