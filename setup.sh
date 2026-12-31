
#!/usr/bin/env bash
set -e
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
nohup ollama serve > /tmp/ollama.log 2>&1 &
sleep 3
ollama pull qwen2.5:3b
export MODEL_NAME=qwen2.5:3b
python3 server.py
