#!/bin/bash
# serve_image.sh: tela serve with the H3 Image model on port 8767, so the text encoder stays loaded between stills (tela render
# loads it for every picture: about 39 of its 50 s). Leaves a running one alone.
mkdir -p /root/dd/log
# a fresh pod: the run-time goes to the local disk and the models are linked where tela looks for them
[ -d /root/rt ] || cp -a /workspace/tela/rt /root/rt; mkdir -p /root/.tela; ln -sfn /workspace/tela/models /root/.tela/models
curl -s -m 3 localhost:8767/health | tr -d ' ' | grep -q '"ready":true' && { echo "already up"; exit 0; }
export PATH=/root/rt/bin:$PATH LD_LIBRARY_PATH=/root/rt/lib NO_COLOR=1 TELA_OVERWRITE=1
FLAGS="--checkpoint minimax_h3_image_pruned_int8_convrot.safetensors --quant dit=int8 --lora none --image-vae /workspace/tela/models/vae/minimax_h3_image_vae_fp16.safetensors --preview off"
setsid nohup /workspace/tela/inst/v6/bin/tela serve --port 8767 $FLAGS > /root/dd/log/image.log 2>&1 < /dev/null &
for i in $(seq 1500); do curl -s localhost:8767/health | tr -d ' ' | grep -q '"ready":true' && { echo "ready"; exit 0; }; sleep 0.2; done
echo "not ready"; tail -5 /root/dd/log/image.log; exit 1
