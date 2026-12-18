#!/bin/sh
# Installe le vérificateur automatique sur le serveur (lancé avec sudo, depuis le dossier qui contient ce script).
set -eu
ICI=$(cd "$(dirname "$0")" && pwd)
LLAMA_TAG=b13435
LLAMA_SHA=019514439e3397a7c83686c3529132bfe75787e6fd9893214a1416b84763f045
MODELE_SHA=7485fe6f11af
SENS_SHA=06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439
V=/opt/argoveil-verif
dpkg -s libgomp1 >/dev/null 2>&1 || apt-get install -y -q libgomp1   # llama-server en a besoin
id argoveil-verif >/dev/null 2>&1 || useradd --system --home /var/lib/argoveil-verif --shell /usr/sbin/nologin argoveil-verif
install -d -m 755 $V $V/llama $V/modele
install -d -m 700 -o argoveil-verif -g argoveil-verif /var/lib/argoveil-verif
install -m 644 "$ICI/verif_vps.py" $V/verif_vps.py
if [ ! -x $V/llama/llama-server ]; then
  curl -fsSL -o $V/llama.tgz "https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA_TAG/llama-$LLAMA_TAG-bin-ubuntu-x64.tar.gz"
  echo "$LLAMA_SHA  $V/llama.tgz" | sha256sum -c -
  tar -xzf $V/llama.tgz -C $V/llama --strip-components=1   # archive : llama-b13435/...
  rm -f $V/llama.tgz
fi
if [ ! -f $V/modele/Qwen3-4B-Q4_K_M.gguf ]; then
  curl -fsSL -o $V/modele/partiel.gguf "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf"
  sha256sum $V/modele/partiel.gguf | grep -q "^$MODELE_SHA" || { echo "empreinte du modèle fausse"; exit 1; }
  mv $V/modele/partiel.gguf $V/modele/Qwen3-4B-Q4_K_M.gguf
fi
if [ ! -f $V/modele/Qwen3-Embedding-0.6B-Q8_0.gguf ]; then
  curl -fsSL -o $V/modele/partiel_sens.gguf "https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/main/Qwen3-Embedding-0.6B-Q8_0.gguf"
  echo "$SENS_SHA  $V/modele/partiel_sens.gguf" | sha256sum -c -
  mv $V/modele/partiel_sens.gguf $V/modele/Qwen3-Embedding-0.6B-Q8_0.gguf
fi
# sous le compte du vérificateur, jamais root : un lien posé là par ce compte ne peut pas faire écrire root ailleurs (pas de chown)
runuser -u argoveil-verif -- sh -c '[ -s /var/lib/argoveil-verif/reglages.json ] || echo "{}" > /var/lib/argoveil-verif/reglages.json'
install -m 644 "$ICI/argoveil-verif.service" "$ICI/argoveil-verif.timer" /etc/systemd/system/
systemctl daemon-reload
echo "installé ; invitation et démarrage : voir README_VERIF.md"
