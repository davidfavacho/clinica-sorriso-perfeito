#!/bin/bash

set -u

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$ROOT_DIR/.venv/bin/python"
PAINEL_PID=""
SITE_PID=""

if [ ! -x "$PYTHON" ] || [ ! -f "$ROOT_DIR/backend/manage.py" ]; then
    echo "ERRO: ambiente virtual ou backend não encontrado."
    exit 1
fi

if lsof -nP -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
    echo "ERRO: a porta 8000 já está em uso."
    lsof -nP -iTCP:8000 -sTCP:LISTEN
    exit 1
fi

iniciar_frontend() {
    local PORTA="$1"
    local DIRETORIO="$2"
    local ARQUIVO="$3"
    local NOME="$4"
    local HTTP_CODE=""

    if lsof -nP -iTCP:"$PORTA" -sTCP:LISTEN >/dev/null 2>&1; then
        HTTP_CODE="$(curl -s -o /dev/null -w "%{http_code}" \
            --max-time 3 "http://127.0.0.1:$PORTA/$ARQUIVO" || true)"

        if [ "$HTTP_CODE" != "200" ]; then
            echo "ERRO: porta $PORTA ocupada, mas não confirmou $NOME."
            lsof -nP -iTCP:"$PORTA" -sTCP:LISTEN
            exit 1
        fi

        echo "$NOME já ativo. Reutilizando a porta $PORTA."
        return 0
    fi

    echo "Iniciando $NOME na porta $PORTA..."
    cd "$DIRETORIO" || exit 1
    "$PYTHON" -m http.server "$PORTA" --bind 127.0.0.1 &

    if [ "$PORTA" = "5501" ]; then
        SITE_PID=$!
    else
        PAINEL_PID=$!
    fi

    sleep 1

    if ! curl -fsS --max-time 3 \
        "http://127.0.0.1:$PORTA/$ARQUIVO" >/dev/null; then
        echo "ERRO: não foi possível iniciar $NOME na porta $PORTA."
        exit 1
    fi
}

cleanup() {
    echo ""
    echo "Encerrando os serviços iniciados pelo inicializador..."

    if [ -n "$SITE_PID" ]; then
        kill "$SITE_PID" 2>/dev/null || true
        wait "$SITE_PID" 2>/dev/null || true
    fi

    if [ -n "$PAINEL_PID" ]; then
        kill "$PAINEL_PID" 2>/dev/null || true
        wait "$PAINEL_PID" 2>/dev/null || true
    fi

    echo "Finalizado. Servidores reutilizados permanecem intactos."
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

iniciar_frontend 5501 "$ROOT_DIR/usuario" "index.html" "Site público"
iniciar_frontend 5502 "$ROOT_DIR" "admin/login.html" "Painel administrativo"

cd "$ROOT_DIR" || exit 1

echo ""
echo "Site:   http://127.0.0.1:5501/"
echo "Painel: http://127.0.0.1:5502/admin/login.html"
echo "API:    http://127.0.0.1:8000/api/"
echo "Pressione Ctrl+C para encerrar os serviços iniciados."
echo ""

"$PYTHON" backend/manage.py runserver 127.0.0.1:8000 --noreload
