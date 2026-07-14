#!/bin/bash
# ─── Projeto Lente Launcher Script ───

PROJECT_DIR="/home/ottavio8/Desktop/projeto"
VENV_PYTHON="$PROJECT_DIR/venv/bin/python3"
API_SERVER="$PROJECT_DIR/api_server.py"
PORT=8400
DASHBOARD_URL="http://127.0.0.1:$PORT/dashboard/"

# Verifica se a porta está aberta usando socket nativo do Python (evita dependências)
python3 -c "import socket; s = socket.socket(); s.settimeout(0.5); s.connect(('127.0.0.1', $PORT))" 2>/dev/null
PORT_STATUS=$?

if [ $PORT_STATUS -eq 0 ]; then
    echo "Servidor Lente já está rodando na porta $PORT."
else
    echo "Iniciando Servidor Lente..."
    # Executa o servidor em background redirecionando logs para a raiz do projeto
    nohup "$VENV_PYTHON" "$API_SERVER" > "$PROJECT_DIR/lente_server.log" 2>&1 &
    
    # Aguarda até 10 segundos para o servidor subir
    for i in {1..10}; do
        python3 -c "import socket; s = socket.socket(); s.settimeout(0.5); s.connect(('127.0.0.1', $PORT))" 2>/dev/null
        if [ $? -eq 0 ]; then
            echo "Servidor Lente inicializado."
            break
        fi
        sleep 1
    done
fi

# Abre a interface do Dashboard no navegador padrão do sistema
echo "Abrindo o Dashboard em $DASHBOARD_URL..."
xdg-open "$DASHBOARD_URL" || sensible-browser "$DASHBOARD_URL" || x-www-browser "$DASHBOARD_URL"
