#!/bin/bash
# serve_zonos.sh: her voice (ZONOS, port 1919) with the volume's own start script. Leaves a running one alone.
mkdir -p /root/dd/log
(exec 3<>/dev/tcp/127.0.0.1/1919) 2>/dev/null && { echo "already up"; exit 0; }
LD_LIBRARY_PATH=/root/rt/lib:$LD_LIBRARY_PATH nohup bash /workspace/tela/bin/date/zonos_start.sh > /root/dd/log/zonos.log 2>&1 < /dev/null &
for i in $(seq 600); do (exec 3<>/dev/tcp/127.0.0.1/1919) 2>/dev/null && { echo "ready"; exit 0; }; sleep 1; done
echo "not ready"; tail -5 /root/dd/log/zonos.log; exit 1
