#!/bin/bash
# serve_pih3.sh <steps 2|4>: tela serve with the pi-H3 adapter on port 8765 (the tool's fast engine). Leaves a running one alone.
S=${1:-4}; mkdir -p /root/dd/log
[ -d /root/rt ] || cp -a /workspace/tela/rt /root/rt; mkdir -p /root/.tela; ln -sfn /workspace/tela/models /root/.tela/models   # a fresh pod
curl -s -m 3 localhost:8765/health | tr -d ' ' | grep -q '"ready":true' && { echo "already up"; exit 0; }
[ "$S" = 4 ] && AD=/workspace/tela/models/loras/pi_h3_1_5_4step_dwd_adapter_int8_convrot.safetensors || AD=pi_h3_1_5_2step_dwd_adapter_int8_convrot.safetensors
[ -f "$AD" ] || [ "$S" = 2 ] || { echo "4-step adapter is not on this card: starting with 2 steps"; S=2; AD=pi_h3_1_5_2step_dwd_adapter_int8_convrot.safetensors; }
export PATH=/root/rt/bin:$PATH LD_LIBRARY_PATH=/root/rt/lib NO_COLOR=1 TELA_OVERWRITE=1
FLAGS="--checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=nvfp4 --quant attn=fp4 --spark on --cuda-graph on --sampler piflow --steps $S --shift 12/3 --lora none --dwd-adapter $AD --cfg 1.0 --audio generate --preview off"
setsid nohup /workspace/tela/inst/v6/bin/tela serve --port 8765 $FLAGS > /root/dd/log/pih3.log 2>&1 < /dev/null &
for i in $(seq 1500); do curl -s localhost:8765/health | tr -d ' ' | grep -q '"ready":true' && { echo "ready ($S steps)"; exit 0; }; sleep 0.2; done
echo "not ready"; tail -5 /root/dd/log/pih3.log; exit 1
