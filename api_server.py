"""
Projeto Lente — Servidor Ponte OpenAI-Compatible
================================================

Expõe o RAG hiperbólico como um endpoint `/v1/chat/completions`
compatível com o formato OpenAI, permitindo que o plugin
Copilot do Obsidian converse com o Sistema Lente.

Uso:
    python api_server.py

O servidor sobe em http://127.0.0.1:8400 por padrão.
No Obsidian Copilot, configure como:
    Provider: 3rd party (openai format)
    Base URL: http://127.0.0.1:8400/v1
    Model:    lente-hyperbolic
"""

import os
import sys
import json
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional, Dict, Any
import importlib
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

# Sanitiza: o .env legado do Ancile define GROQ_BASE_URL com path duplicado.
# A lib Groq já usa https://api.groq.com como default e appenda /openai/v1.
# Se GROQ_BASE_URL estiver setada, causa URL duplicada (404).
os.environ.pop("GROQ_BASE_URL", None)

# Garante que os módulos raiz sejam encontrados
sys.path.insert(0, str(Path(__file__).resolve().parent))

from search import HyperbolicSearch
from query.context import build_prompt
from config import API_HOST, API_PORT, API_MODEL_NAME, GROQ_MODEL, LOCAL_MODEL, VAULT_PATH
from actuators.actuator_fs import ActuatorFS

actuator = ActuatorFS(VAULT_PATH)

# ─────────────────────────────────────────────────────────────────────────────
# Configurações Dinâmicas e Carregamento Dinâmico de Plugins de Cálculo
# ─────────────────────────────────────────────────────────────────────────────

class SettingsModel(BaseModel):
    top_k: int = 5
    k_rrf: int = 60
    temperature: float = 0.3
    groq_model: str = GROQ_MODEL

current_settings = SettingsModel()

_CALC_PLUGINS_TOOLS: List[Dict[str, Any]] = []
_CALC_PLUGINS_MAP: Dict[str, Any] = {} # func_name -> execute function

def load_calculation_plugins():
    global _CALC_PLUGINS_TOOLS, _CALC_PLUGINS_MAP
    _CALC_PLUGINS_TOOLS = []
    _CALC_PLUGINS_MAP = {}
    
    plugins_dir = Path(__file__).resolve().parent / "plugins"
    if not plugins_dir.exists():
        return
        
    project_root = Path(__file__).resolve().parent
    if str(project_root) not in sys.path:
        sys.path.append(str(project_root))
        
    for f in plugins_dir.glob("*.py"):
        if f.name == "__init__.py":
            continue
        module_name = f"plugins.{f.stem}"
        try:
            if module_name in sys.modules:
                importlib.reload(sys.modules[module_name])
                module = sys.modules[module_name]
            else:
                module = importlib.import_module(module_name)
                
            if hasattr(module, "TOOL_SCHEMA") and hasattr(module, "execute"):
                schema = getattr(module, "TOOL_SCHEMA")
                func_name = schema["function"]["name"]
                _CALC_PLUGINS_TOOLS.append(schema)
                _CALC_PLUGINS_MAP[func_name] = getattr(module, "execute")
                print(f"🔌 [PLUGIN TOOL] Registrado como ferramenta LLM: {func_name} ({module_name})")
        except Exception as e:
            print(f"[!] Falha ao registrar plugin como tool {module_name}: {e}")

load_calculation_plugins()

# ─────────────────────────────────────────────────────────────────────────────
# Modelos Pydantic (Schema OpenAI)
# ─────────────────────────────────────────────────────────────────────────────

from typing import List, Optional, Any

class ChatMessage(BaseModel):
    role: str
    content: Any  # Copilot might send lists or strings
    
    model_config = {"extra": "ignore"}

class ChatCompletionRequest(BaseModel):
    model: str = API_MODEL_NAME
    messages: List[ChatMessage]
    stream: Optional[bool] = False
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    stream_options: Optional[dict] = None  # LangChain envia {"include_usage": true}
    
    model_config = {"extra": "ignore"}


class ModelData(BaseModel):
    id: str
    object: str = "model"
    created: int
    owned_by: str = "projeto-lente"
    permission: list = []
    root: str
    parent: Optional[str] = None


class ModelList(BaseModel):
    object: str = "list"
    data: List[ModelData]


# ─────────────────────────────────────────────────────────────────────────────
# Estado Global (carregado uma vez no startup)
# ─────────────────────────────────────────────────────────────────────────────

search_engine: Optional[HyperbolicSearch] = None
groq_client = None


# ─────────────────────────────────────────────────────────────────────────────
# Lifespan (carrega recursos no boot, libera no shutdown)
# ─────────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Carrega o motor de busca e o cliente Groq uma vez no boot."""
    global search_engine, groq_client

    print("\n" + "=" * 60)
    print("👁️  PROJETO LENTE — Servidor Ponte para Obsidian Copilot")
    print("=" * 60)

    # 1. Motor de busca hiperbólico
    try:
        search_engine = HyperbolicSearch()
        print("✅ Motor Híbrido (Semântico + BM25) carregado.")
    except FileNotFoundError:
        print("⚠️  Banco de dados não encontrado. Rode a ingestão primeiro (python pipeline.py).")
        print("⚠️  O servidor vai subir, mas as respostas não terão contexto RAG.")

    # 2. Cliente Groq (se a chave existir)
    groq_api_key = os.environ.get("GROQ_API_KEY")
    if groq_api_key:
        try:
            from groq import Groq
            groq_client = Groq(api_key=groq_api_key)
            print(f"✅ Groq API conectada (modelo: {GROQ_MODEL}).")
        except Exception as e:
            print(f"⚠️  Falha ao inicializar Groq: {e}")
    else:
        print(f"ℹ️  GROQ_API_KEY não definida. Usando apenas Ollama local ({LOCAL_MODEL}).")

    print(f"\n🌐 Servidor pronto em http://{API_HOST}:{API_PORT}/v1")
    print(f"📎 Configure no Obsidian Copilot:")
    print(f"   Provider: 3rd party (openai format)")
    print(f"   Base URL: http://{API_HOST}:{API_PORT}/v1")
    print(f"   Model:    {API_MODEL_NAME}")
    print("=" * 60 + "\n")

    yield  # Servidor roda aqui

    # Shutdown (cleanup se necessário)
    print("\n🛑 Servidor Lente encerrado.")


# ─────────────────────────────────────────────────────────────────────────────
# Inicialização do App
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Projeto Lente — Ponte Obsidian",
    description="API OpenAI-compatible que ancora respostas no RAG hiperbólico.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS aberto — necessário porque o Obsidian (Electron) faz requests cross-origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # Obrigatório False com wildcard (spec CORS / Electron)
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    body = await request.body()
    print(f"\n[!] Erro de Validação Pydantic 422!")
    print(f"Detalhes do erro: {exc.errors()}")
    print(f"Corpo da requisição recebida: {body.decode()}")
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors(), "body": body.decode()},
    )


# ─────────────────────────────────────────────────────────────────────────────
# Funções de Geração LLM
# ─────────────────────────────────────────────────────────────────────────────

def execute_tool_call(tool_name: str, arguments: dict) -> str:
    """Executa a chamada da ferramenta localmente usando o ActuatorFS."""
    try:
        if tool_name == "create_note":
            filename = arguments.get("filename")
            content = arguments.get("content")
            folder = arguments.get("folder", "")
            
            if actuator.find_note(filename):
                return f"Erro: A nota '{filename}' já existe no vault. Use edit_note para modificá-la."
                
            path_str = actuator.materialize(filename=filename, content=content, folder=folder)
            return f"Nota criada com sucesso em: {path_str}"
            
        elif tool_name == "edit_note":
            filename = arguments.get("filename")
            content = arguments.get("content")
            
            if not actuator.find_note(filename):
                return f"Erro: A nota '{filename}' não existe para ser editada."
                
            path_str = actuator.materialize(filename=filename, content=content)
            return f"Nota editada com sucesso em: {path_str}"
            
        elif tool_name == "read_note":
            filename = arguments.get("filename")
            content = actuator.read_note(filename)
            if content is None:
                return f"Erro: A nota '{filename}' não foi encontrada."
            return content
            
        elif tool_name == "delete_note":
            filename = arguments.get("filename")
            success = actuator.delete_note(filename)
            if success:
                return f"Nota '{filename}' excluída com sucesso."
            else:
                return f"Erro ao excluir nota '{filename}' (não encontrada ou erro de I/O)."
                
        elif tool_name == "list_notes":
            folder = arguments.get("folder", "")
            notes = actuator.list_notes(folder)
            return json.dumps(notes, indent=2, ensure_ascii=False)
            
        elif tool_name == "inject_link":
            source = arguments.get("source_note")
            target = arguments.get("target_note")
            
            success = actuator.inject_reverse_connection(source, f"- [[{target}]]")
            if success:
                return f"Link de [[{target}]] injetado com sucesso em [[{source}]]."
            else:
                return f"Erro ao injetar link. Verifique se a nota de origem existe."
                
        elif tool_name in _CALC_PLUGINS_MAP:
            print(f"⚡ [PLUGIN] Executando plugin de cálculo: {tool_name} com {arguments}")
            return _CALC_PLUGINS_MAP[tool_name](arguments)
            
        else:
            return f"Erro: Ferramenta desconhecida '{tool_name}'"
    except Exception as e:
        return f"Erro de execução da ferramenta {tool_name}: {str(e)}"


def _generate_ollama(prompt: str, history: List[ChatMessage], temperature: float) -> Optional[str]:
    """Gera resposta completa via Ollama local. Retorna None se falhar."""
    try:
        import ollama
        response = ollama.generate(model=LOCAL_MODEL, prompt=prompt)
        return response["response"]
    except Exception as e:
        print(f"[!] Ollama falhou: {e}")
        return None


def _generate_ollama_stream(prompt: str, history: List[ChatMessage], temperature: float):
    """Gera resposta em streaming via Ollama local. Yield tokens."""
    try:
        import ollama
        stream = ollama.generate(model=LOCAL_MODEL, prompt=prompt, stream=True)
        for chunk in stream:
            yield chunk["response"]
    except Exception as e:
        print(f"[!] Ollama stream falhou: {e}")
        return


def _run_agent_loop(prompt: str, history: List[ChatMessage], temperature: float, stream: bool = False):
    """
    Executa o loop de agente Groq suportando Tool Calling.
    Se stream=True, retorna um gerador para o chunk final da resposta do assistente.
    Se stream=False, retorna a string final da resposta.
    """
    if not groq_client:
        if stream:
            return _generate_ollama_stream(prompt, history, temperature)
        else:
            return _generate_ollama(prompt, history, temperature)

    messages = []
    # Separa as diretrizes de sistema da pergunta do usuário para que o Groq entenda o formato das tools nativamente
    if "=== PERGUNTA ===" in prompt:
        parts = prompt.split("=== PERGUNTA ===", 1)
        system_content = parts[0].strip()
        user_content = "=== PERGUNTA ===\n" + parts[1].strip()
        
        messages.append({"role": "system", "content": system_content})
        for msg in history[:-1]:
            if msg.role != "system":
                messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_content})
    else:
        for msg in history[:-1]:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": prompt})

    tools_def = [
        {
            "type": "function",
            "function": {
                "name": "create_note",
                "description": "Cria uma nova nota markdown no Obsidian Vault. Se a nota já existir, gerará erro (use edit_note para alterar).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string", "description": "Nome da nota (com ou sem .md)"},
                        "content": {"type": "string", "description": "Conteúdo em markdown do corpo da nota"},
                        "folder": {"type": "string", "description": "Subpasta opcional dentro do Vault (ex: '03_Areas/Filosofia')"}
                    },
                    "required": ["filename", "content"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "edit_note",
                "description": "Substitui completamente o corpo de uma nota existente por um novo conteúdo, preservando o YAML Frontmatter.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string", "description": "Nome da nota existente (com ou sem .md)"},
                        "content": {"type": "string", "description": "Novo conteúdo em markdown do corpo da nota"}
                    },
                    "required": ["filename", "content"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "read_note",
                "description": "Lê o conteúdo completo de uma nota do Vault (Frontmatter + corpo).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string", "description": "Nome da nota (com ou sem .md)"}
                    },
                    "required": ["filename"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "delete_note",
                "description": "Exclui permanentemente uma nota do Vault.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string", "description": "Nome da nota (com ou sem .md)"}
                    },
                    "required": ["filename"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "list_notes",
                "description": "Lista todas as notas markdown em uma subpasta específica ou em todo o Vault.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "folder": {"type": "string", "description": "Pasta opcional (ex: '03_Areas/Xadrez')"}
                    }
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "inject_link",
                "description": "Cria uma conexão bidirecional inserindo o wikilink da target_note nas Conexões da source_note.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "source_note": {"type": "string", "description": "Nota que receberá o link em suas Conexões"},
                        "target_note": {"type": "string", "description": "Nome da nota que será referenciada"}
                    },
                    "required": ["source_note", "target_note"]
                }
            }
        }
    ] + _CALC_PLUGINS_TOOLS

    try:
        while True:
            response = groq_client.chat.completions.create(
                messages=messages,
                model=GROQ_MODEL,
                temperature=temperature,
                tools=tools_def,
                tool_choice="auto"
            )
            
            response_message = response.choices[0].message
            tool_calls = response_message.tool_calls
            
            if not tool_calls:
                if stream:
                    return groq_client.chat.completions.create(
                        messages=messages,
                        model=GROQ_MODEL,
                        temperature=temperature,
                        stream=True
                    )
                else:
                    return response_message.content

            # Adiciona a resposta de chamada de ferramenta
            assistant_msg = {
                "role": "assistant",
                "content": response_message.content,
            }
            if tool_calls:
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments
                        }
                    } for tc in tool_calls
                ]
            messages.append(assistant_msg)

            for tool_call in tool_calls:
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)
                print(f"🛠️ [AGENTE] Executando chamada: {function_name}({function_args})")
                
                tool_result = execute_tool_call(function_name, function_args)
                
                messages.append({
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": function_name,
                    "content": tool_result
                })

    except Exception as e:
        print(f"[!] Erro no loop de agente Groq: {e}")
        if stream:
            return _generate_ollama_stream(prompt, history, temperature)
        else:
            return _generate_ollama(prompt, history, temperature)


# ─────────────────────────────────────────────────────────────────────────────
# Pipeline RAG Central
# ─────────────────────────────────────────────────────────────────────────────

def _run_rag_pipeline(user_query: str) -> str:
    """
    Executa a busca híbrida no manifold e monta o prompt blindado.
    Retorna o prompt completo para o LLM.
    """
    if not search_engine:
        # Se o banco não existe, retorna um prompt sem contexto
        return (
            f"Você é o Sistema Lente, um especialista rigoroso em normas técnicas.\n"
            f"O banco de dados hiperbólico está vazio — nenhum documento foi indexado ainda.\n"
            f"Responda à pergunta do usuário informando que não há corpus disponível.\n\n"
            f"Pergunta: {user_query}"
        )

    resultados = search_engine.search(user_query, top_k=current_settings.top_k)

    if not resultados:
        return (
            f"Você é o Sistema Lente, um especialista rigoroso em normas técnicas.\n"
            f"A busca no manifold hiperbólico não retornou resultados relevantes.\n"
            f"Informe ao usuário que não encontrou base no corpus indexado.\n\n"
            f"Pergunta: {user_query}"
        )

    prompt = build_prompt(user_query, resultados)

    # Log de auditoria no servidor
    print(f"\n📑 RAG executado para: '{user_query}'")
    for i, res in enumerate(resultados, 1):
        hierarquia = " > ".join(res['meta']['hierarquia'])
        print(f"   {i}. {res['meta']['uri']} ({hierarquia}) | RRF: {res['distancia']:.4f}")

    return prompt


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de formato OpenAI
# ─────────────────────────────────────────────────────────────────────────────

def _make_completion_id() -> str:
    return f"chatcmpl-lente-{uuid.uuid4().hex[:12]}"


def _make_response(content: str, completion_id: str) -> dict:
    """Monta um objeto ChatCompletion completo no formato OpenAI."""
    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": int(time.time()),
        "model": API_MODEL_NAME,
        "system_fingerprint": "fp_lente",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "logprobs": None,
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        },
    }


def _make_stream_chunk(content: str, completion_id: str, finish: bool = False) -> str:
    """Monta um chunk SSE no formato OpenAI chat.completion.chunk."""
    chunk = {
        "id": completion_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": API_MODEL_NAME,
        "system_fingerprint": "fp_lente",
        "choices": [
            {
                "index": 0,
                "delta": {} if finish else {"content": content},
                "logprobs": None,
                "finish_reason": "stop" if finish else None,
            }
        ],
    }
    return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"


def _make_usage_chunk(completion_id: str) -> str:
    """Monta o chunk de usage final para stream_options.include_usage=true."""
    chunk = {
        "id": completion_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": API_MODEL_NAME,
        "system_fingerprint": "fp_lente",
        "choices": [],
        "usage": {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        },
    }
    return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    """Healthcheck simples."""
    return {
        "status": "ok",
        "engine": "loaded" if search_engine else "no_index",
        "groq": "connected" if groq_client else "unavailable",
    }


@app.get("/v1/models", response_model=ModelList)
@app.get("/models", response_model=ModelList)
def list_models():
    """Lista os modelos disponíveis (necessário para o Copilot detectar)."""
    return ModelList(
        object="list",
        data=[
            ModelData(
                id=API_MODEL_NAME,
                object="model",
                created=int(time.time()),
                owned_by="projeto-lente",
                permission=[],
                root=API_MODEL_NAME,
                parent=None,
            )
        ],
    )


@app.post("/v1/chat/completions")
@app.post("/chat/completions")
async def chat_completions(request: ChatCompletionRequest, raw_request: Request):
    """
    Endpoint principal — compatível com o formato OpenAI ChatCompletion.

    Fluxo:
    1. Extrai a última mensagem do usuário
    2. Executa a busca híbrida no manifold hiperbólico
    3. Monta o prompt blindado (Modo Lente/Ancile)
    4. Roda o loop de agent calling recursivo
    5. Retorna no formato OpenAI (streaming ou síncrono)
    """
    # Diagnóstico: loga o request do Copilot
    ua = raw_request.headers.get("user-agent", "N/A")
    print(f"\n[LENTE] POST /chat/completions | stream={request.stream} | model={request.model} | UA={ua}")

    # Extrai a pergunta mais recente do usuário
    user_messages = [m for m in request.messages if m.role == "user"]
    if not user_messages:
        return JSONResponse(
            status_code=400,
            content={"error": {"message": "Nenhuma mensagem de usuário encontrada.", "type": "invalid_request"}},
        )

    user_content = user_messages[-1].content
    if isinstance(user_content, list):
        user_query = " ".join([c.get("text", "") for c in user_content if isinstance(c, dict) and "text" in c])
    else:
        user_query = str(user_content)
        
    completion_id = _make_completion_id()
    temperature = request.temperature or current_settings.temperature

    # ─── Modo Streaming (SSE) ───
    include_usage = False
    if request.stream_options and request.stream_options.get("include_usage"):
        include_usage = True

    if request.stream:
        async def event_generator():
            # Chunk inicial IMEDIATO: role — envia antes do RAG para manter o socket vivo
            role_chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": API_MODEL_NAME,
                "system_fingerprint": "fp_lente",
                "choices": [{"index": 0, "delta": {"role": "assistant"}, "logprobs": None, "finish_reason": None}],
            }
            yield f"data: {json.dumps(role_chunk, ensure_ascii=False)}\n\n"

            import asyncio
            rag_prompt_local = await asyncio.to_thread(_run_rag_pipeline, user_query)
            temp_local = request.temperature or current_settings.temperature

            try:
                # Executa o loop do agente
                agent_res = await asyncio.to_thread(_run_agent_loop, rag_prompt_local, request.messages, temp_local, stream=True)
                
                # Trata as diferentes possibilidades de retorno
                if hasattr(agent_res, "__iter__"):
                    for chunk in agent_res:
                        if chunk.choices[0].delta.content is not None:
                            yield _make_stream_chunk(chunk.choices[0].delta.content, completion_id)
                elif hasattr(agent_res, "__aiter__"):
                    async for chunk in agent_res:
                        if chunk.choices[0].delta.content is not None:
                            yield _make_stream_chunk(chunk.choices[0].delta.content, completion_id)
                elif isinstance(agent_res, str):
                    yield _make_stream_chunk(agent_res, completion_id)
                else:
                    for token in agent_res:
                        yield _make_stream_chunk(token, completion_id)

                # Chunk final (finish_reason: stop)
                yield _make_stream_chunk("", completion_id, finish=True)

                # Usage chunk (se solicitado pelo Copilot via stream_options)
                if include_usage:
                    yield _make_usage_chunk(completion_id)

                yield "data: [DONE]\n\n"
            except (ConnectionError, OSError, BrokenPipeError):
                print("[LENTE] Cliente desconectou durante streaming (normal).")
                return
            except Exception as e:
                print(f"[!] Erro no event_generator: {e}")
                yield _make_stream_chunk(f"Erro no streaming: {e}", completion_id)
                yield "data: [DONE]\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # ─── Modo Síncrono ───
    rag_prompt = _run_rag_pipeline(user_query)
    content = _run_agent_loop(rag_prompt, request.messages, temperature, stream=False)

    if content is None:
        content = "❌ Erro Crítico: Groq e Ollama falharam. Verifique as conexões."

    return JSONResponse(content=_make_response(content, completion_id))


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints Adicionais do Dashboard
# ─────────────────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    top_k: Optional[int] = None

@app.post("/v1/search")
@app.post("/search")
async def search_endpoint(request: SearchRequest):
    """Executa apenas a busca híbrida (sem LLM) e retorna resultados brutos com scores."""
    if not search_engine:
        return JSONResponse(status_code=500, content={"error": "Buscador não inicializado."})
    
    top_k = request.top_k or current_settings.top_k
    try:
        search_engine.k_rrf = current_settings.k_rrf
        resultados = search_engine.search(request.query, top_k=top_k)
        
        serialized = []
        for r in resultados:
            serialized.append({
                "id": r["id"],
                "score": r["distancia"],
                "uri": r["meta"]["uri"],
                "hierarquia": r["meta"]["hierarquia"],
                "tipo": r["meta"]["tipo"],
                "classe": r["meta"].get("class", "Concept"),
                "texto": r["texto"]
            })
        return {"query": request.query, "results": serialized}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/v1/settings")
@app.get("/settings")
def get_settings():
    """Retorna os parâmetros de configuração ativos do RAG."""
    return {
        "top_k": current_settings.top_k,
        "k_rrf": current_settings.k_rrf,
        "temperature": current_settings.temperature,
        "groq_model": GROQ_MODEL,
        "vault_path": VAULT_PATH
    }

class SettingsUpdateRequest(BaseModel):
    top_k: Optional[int] = None
    k_rrf: Optional[int] = None
    temperature: Optional[float] = None
    groq_model: Optional[str] = None

@app.post("/v1/settings")
@app.post("/settings")
def update_settings(req: SettingsUpdateRequest):
    """Atualiza as configurações dinâmicas do RAG."""
    global current_settings, GROQ_MODEL
    if req.top_k is not None:
        current_settings.top_k = req.top_k
    if req.k_rrf is not None:
        current_settings.k_rrf = req.k_rrf
        if search_engine:
            search_engine.k_rrf = req.k_rrf
    if req.temperature is not None:
        current_settings.temperature = req.temperature
    if req.groq_model is not None:
        current_settings.groq_model = req.groq_model
        GROQ_MODEL = req.groq_model
        
    return {"status": "success", "settings": get_settings()}


class IngestRequest(BaseModel):
    path: Optional[str] = None

@app.post("/v1/ingest")
@app.post("/ingest")
async def ingest_endpoint(request: IngestRequest):
    """Aciona o pipeline.py para re-indexar o vault ou um arquivo específico."""
    import asyncio
    
    target_path = request.path or VAULT_PATH
    if not target_path:
        return JSONResponse(status_code=400, content={"error": "Nenhum caminho especificado."})
        
    try:
        cmd = ["python3", "cli.py", "ingest", target_path]
        print(f"🚀 [INGEST] Executando comando de ingestão: {' '.join(cmd)}")
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        stdout, stderr = await process.communicate()
        
        # Recarrega o motor de busca
        global search_engine
        try:
            search_engine = HyperbolicSearch()
        except Exception as e:
            print(f"[!] Falha ao recarregar buscador após ingestão: {e}")
            
        if process.returncode == 0:
            return {"status": "success", "output": stdout.decode("utf-8", errors="ignore")}
        else:
            return JSONResponse(
                status_code=500,
                content={"status": "error", "error": stderr.decode("utf-8", errors="ignore")}
            )
            
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# Servindo os arquivos estáticos do Dashboard
dashboard_dir = Path(__file__).resolve().parent / "interface" / "dashboard"
if dashboard_dir.exists():
    app.mount("/dashboard", StaticFiles(directory=str(dashboard_dir), html=True), name="dashboard")
    print(f"🎨 [DASHBOARD] Interface disponível em http://127.0.0.1:{API_PORT}/dashboard/")
else:
    print(f"⚠️ [DASHBOARD] Diretório de interface não encontrado em {dashboard_dir}")


# ─────────────────────────────────────────────────────────────────────────────
# Entrypoint
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api_server:app",
        host=API_HOST,
        port=API_PORT,
        reload=False,
        log_level="info",
    )
