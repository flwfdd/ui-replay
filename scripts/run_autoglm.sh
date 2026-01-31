#!/bin/bash
set -e

# Configuration
AUTOGLM_DIR="/Users/bytedance/code/tmp/Open-AutoGLM"
VENV_ACTIVATE="$AUTOGLM_DIR/.venv/bin/activate"
API_KEY="e63f631099ab1a5455f329eeeefc06ad.0TaDo2ZW9ODaKg1x"
BASE_URL="https://open.bigmodel.cn/api/paas/v4"
MODEL="autoglm-phone"
PROMPT="使用Chrome搜索FDUVIS"

# Check if AutoGLM directory exists
if [ ! -d "$AUTOGLM_DIR" ]; then
    echo "Error: AutoGLM directory not found at $AUTOGLM_DIR"
    exit 1
fi

# Activate virtual environment
if [ -f "$VENV_ACTIVATE" ]; then
    source "$VENV_ACTIVATE"
else
    echo "Error: Virtual environment not found at $VENV_ACTIVATE"
    exit 1
fi

# Change directory
cd "$AUTOGLM_DIR"

# Run AutoGLM
echo "Starting AutoGLM..."
python main.py \
    --base-url "$BASE_URL" \
    --model "$MODEL" \
    --apikey "$API_KEY" \
    "$PROMPT"
