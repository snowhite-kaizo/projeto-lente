"""
interface/albert.py — Plugin Albert para o Sistema Lente

Conecta o Albert (launcher do Linux) diretamente ao api_server.py do Projeto Lente.
Permite realizar consultas rápidas e verificar o status do servidor RAG.

Instalação:
  1. Crie a pasta: ~/.local/share/albert/python/plugins/projeto_lente/
  2. Symlink ou copie este arquivo para lá como __init__.py
  3. Reinicie o Albert e ative o plugin em Settings > Python

Uso:
  lente <query>        → Consulta o RAG do Sistema Lente
  lente :status        → Verifica a integridade e saúde do servidor
  lente :help          → Exibe instruções de ajuda

API Albert: v5.0 (GeneratorQueryHandler, coroutine-based)
"""

from albert import (
    PluginInstance, GeneratorQueryHandler, QueryContext,
    StandardItem, Action, Icon, Notification, setClipboardText
)
import json
import os
import threading
from pathlib import Path
from collections.abc import Generator
from typing import List

# ─── Metadados do Plugin (Albert v5.0) ───
md_iid = "5.0"
md_version = "1.0"
md_name = "Projeto Lente"
md_description = "Interface de consulta rápida ao RAG do Sistema Lente"
md_license = "MIT"
md_url = "https://github.com/ottavio8/projeto-lente"
md_authors = ["Dev8 (Ottavio)"]

# ─── Configuração ───
LENTE_API = os.environ.get("LENTE_API_URL", "http://127.0.0.1:8400")
TRIGGER = "lente "
TIMEOUT_QUERY = 30    # segundos
TIMEOUT_STATUS = 5    # segundos

# Cache de resposta para evitar requisições redundantes
_response_cache = {}
_cache_lock = threading.Lock()


def _http_post(endpoint: str, payload: dict, timeout: int = TIMEOUT_QUERY) -> dict:
    """POST simples usando urllib (sem dependência externa no Albert)."""
    import urllib.request
    import urllib.error

    url = f"{LENTE_API}{endpoint}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        return {"error": f"Lente offline ou inacessível: {e}"}
    except Exception as e:
        return {"error": str(e)}


def _http_get(endpoint: str, timeout: int = TIMEOUT_STATUS) -> dict:
    """GET simples usando urllib."""
    import urllib.request
    import urllib.error

    url = f"{LENTE_API}{endpoint}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError:
        return {"error": "offline"}
    except Exception as e:
        return {"error": str(e)}


def _lente_query(user_msg: str) -> str:
    """Envia a mensagem para o endpoint de completions do Lente."""
    payload = {
        "model": "lente-hyperbolic",
        "messages": [{"role": "user", "content": user_msg}],
        "stream": False
    }
    result = _http_post("/v1/chat/completions", payload, timeout=TIMEOUT_QUERY)

    if "error" in result:
        return f"[ERRO] {result['error']}"

    try:
        return result["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        return f"[ERRO] Resposta inesperada: {json.dumps(result)[:200]}"


def _lente_status() -> str:
    """Retorna um resumo de integridade do servidor RAG."""
    data = _http_get("/health", timeout=TIMEOUT_STATUS)

    if "error" in data:
        return f"❌ Servidor Lente OFFLINE ({data['error']})"

    status = data.get("status", "unknown")
    engine = "carregado" if data.get("engine") == "loaded" else "sem_indice"
    groq = "conectado" if data.get("groq") == "connected" else "desconectado"

    return f"👁️ Lente: {status.upper()} | Motor RAG: {engine} | Groq API: {groq}"


def _notify(title: str, text: str):
    """Envia notificação nativa do Albert."""
    n = Notification(title=title, text=text[:500])
    n.send()


# ─── Comandos especiais ───
_COMMANDS = {
    ":status": ("Verifica integridade do servidor Lente", lambda: _lente_status()),
    ":help": ("Exibe os comandos disponíveis", lambda: (
        "Comandos Lente:\n"
        "  lente <query>    → Consulta o RAG Lente\n"
        "  lente :status    → Mostra a saúde do servidor\n"
        "  lente :help      → Exibe esta ajuda"
    )),
}


def _make_icon():
    """Factory de ícone padrão para o plugin."""
    return Icon.theme("system-run")


class Plugin(PluginInstance, GeneratorQueryHandler):

    def __init__(self):
        PluginInstance.__init__(self)
        GeneratorQueryHandler.__init__(self,
            id="projeto_lente",
            name=md_name,
            description=md_description,
            defaultTrigger=TRIGGER
        )

    def synopsis(self, query: str) -> str:
        return "<query> ou :comando"

    def items(self, context: QueryContext) -> Generator[List[StandardItem]]:
        """
        Generator de itens do Albert v5.0.
        """
        raw = context.query.strip()

        # ─── Sem entrada: mostra convite para digitação ───
        if not raw:
            yield [StandardItem(
                id="lente_idle",
                text="Projeto Lente",
                subtext="Digite uma pergunta técnica ou :help para comandos",
                icon_factory=_make_icon,
                actions=[]
            )]
            return

        # ─── Comandos Especiais (:status, :help) ───
        if raw.startswith(":"):
            cmd_key = raw.split()[0].lower()

            if cmd_key in _COMMANDS:
                desc, handler = _COMMANDS[cmd_key]

                def _make_action(key, h=handler):
                    def _run():
                        result = h()
                        _notify(f"Lente — {key}", result)
                    return _run

                yield [StandardItem(
                    id=f"lente_cmd_{cmd_key}",
                    text=f"Lente {cmd_key}",
                    subtext=desc,
                    icon_factory=_make_icon,
                    actions=[
                        Action(
                            id=f"run_{cmd_key}",
                            text="Executar",
                            callable=_make_action(cmd_key)
                        )
                    ]
                )]
            else:
                # Sugere ajuda se o comando for desconhecido
                yield [StandardItem(
                    id="lente_unknown_cmd",
                    text=f"Comando desconhecido: {cmd_key}",
                    subtext="Use :help para ver a lista de comandos",
                    icon_factory=_make_icon,
                    actions=[]
                )]
            return

        # ─── Processamento de Query de Linguagem Natural ───
        query_text = raw

        def _send_query_and_notify(q=query_text):
            _notify("Projeto Lente", "Consultando o manifold e o LLM...")
            result = _lente_query(q)
            with _cache_lock:
                _response_cache[q] = result
            _notify(f"Lente → {q[:40]}", result)

        with _cache_lock:
            cached = _response_cache.get(query_text)

        if cached:
            subtext = cached[:120] + "..." if len(cached) > 120 else cached
            yield [StandardItem(
                id="lente_cached",
                text="Lente (Resultado obtido)",
                subtext=subtext,
                icon_factory=_make_icon,
                actions=[
                    Action(
                        id="copy_response",
                        text="Copiar resposta completa",
                        callable=lambda r=cached: setClipboardText(r)
                    ),
                    Action(
                        id="notify_response",
                        text="Visualizar resposta novamente",
                        callable=lambda r=cached: _notify("Resultado Lente", r)
                    ),
                    Action(
                        id="force_refresh",
                        text="Recarregar (ignorar cache)",
                        callable=lambda q=query_text: threading.Thread(
                            target=_send_query_and_notify,
                            args=(q,),
                            daemon=True
                        ).start()
                    )
                ]
            )]
        else:
            yield [StandardItem(
                id="lente_send",
                text=f"Perguntar à Lente: '{query_text[:50]}'",
                subtext="Pressione Enter para enviar a consulta técnica",
                icon_factory=_make_icon,
                actions=[
                    Action(
                        id="send_query",
                        text="Enviar consulta",
                        callable=lambda: threading.Thread(
                            target=_send_query_and_notify,
                            daemon=True
                        ).start()
                    )
                ]
            )]
