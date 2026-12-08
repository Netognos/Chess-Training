#!/usr/bin/env bash
# usage: ./run_gen.sh GEN SAMPLES [PARENTS] [CHILDREN]  (resumable; logs to runs/gen_GEN.log)
cd "$(dirname "$0")"
nohup python3 -m chessml.evolve --gen "$1" --samples "$2" --parents "${3:-1}" --children "${4:-1}" >> "runs/gen_$1.log" 2>&1 &
echo "started gen $1 (pid $!)"
