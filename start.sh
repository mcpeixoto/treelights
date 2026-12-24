#!/usr/bin/env bash
# Start or restart the tree app, detached. "./start.sh stop" stops it. The log is app.log.
cd "$(dirname "$0")" || exit 1
if [ -f .app.pid ]; then
  pid=$(cat .app.pid)
  # only stop it if that process really is the tree app
  if ps -p "$pid" -o command= | grep -q treelights; then kill "$pid"; for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep .5; done; fi
  rm -f .app.pid
fi
if [ "$1" = stop ]; then echo "Stopped."; exit 0; fi
echo "Starting. The first time can take a minute."
nohup .venv/bin/python -u -m treelights > app.log 2>&1 < /dev/null &
echo $! > .app.pid
# a Mac would fall asleep and stop the show
if command -v caffeinate > /dev/null; then nohup caffeinate -is -w "$(cat .app.pid)" > /dev/null 2>&1 & fi
# the first start is slow; wait until the page is there, or the program has stopped
for _ in $(seq 60); do
  grep -q "tablet:" app.log && break
  kill -0 "$(cat .app.pid)" 2>/dev/null || break
  sleep 1
done
cat app.log
