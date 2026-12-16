#!/bin/bash
# serve_h3.sh: tela serve with normal H3 (no pi-H3 adapter) on port 8766 (walks and endings). Leaves a running one alone.
mkdir -p /root/dd/log
[ -d /root/rt ] || cp -a /workspace/tela/rt /root/rt; mkdir -p /root/.tela; ln -sfn /workspace/tela/models /root/.tela/models   # a fresh pod
curl -s -m 3 localhost:8766/health | tr -d ' ' | grep -q '"ready":true' && { echo "already up"; exit 0; }
export PATH=/root/rt/bin:$PATH LD_LIBRARY_PATH=/root/rt/lib NO_COLOR=1 TELA_OVERWRITE=1
FLAGS="--checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=nvfp4 --quant attn=fp4 --quant vae-video-dec=int8 --spark on --cuda-graph on --sampler euler --steps 20 --shift 12/3 --lora none --cfg 1.0 --audio generate --preview off"
setsid nohup /workspace/tela/inst/v6/bin/tela serve --port 8766 $FLAGS > /root/dd/log/h3.log 2>&1 < /dev/null &
for i in $(seq 3000); do curl -s localhost:8766/health | tr -d ' ' | grep -q '"ready":true' && { echo "ready"; exit 0; }; sleep 0.2; done
echo "not ready"; tail -5 /root/dd/log/h3.log; exit 1
