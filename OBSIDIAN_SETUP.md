# Configuração do Obsidian Copilot com o Projeto Lente

## Pré-requisitos

1. **Obsidian** instalado
2. **Plugin Copilot** instalado no Obsidian (Settings → Community Plugins → Browse → "Copilot")
3. **Projeto Lente** com pelo menos um documento ingerido (`python pipeline.py`)
4. (Opcional) **GROQ_API_KEY** definida como variável de ambiente para usar o modelo na nuvem

---

## Passo 1 — Subir o Servidor

No terminal, dentro da pasta do projeto:

```bash
# Com Groq (recomendado — velocidade e qualidade superiores)
GROQ_API_KEY="sua_chave_aqui" python api_server.py

# Sem Groq (usa apenas Ollama local)
python api_server.py
```

Você deve ver:

```
👁️  PROJETO LENTE — Servidor Ponte para Obsidian Copilot
✅ Motor Híbrido (Semântico + BM25) carregado.
✅ Groq API conectada (modelo: llama-3.3-70b-versatile).

🌐 Servidor pronto em http://127.0.0.1:8400/v1
```

---

## Passo 2 — Configurar o Copilot no Obsidian

1. Abra o **Obsidian**
2. Vá em **Settings** → **Copilot** → aba **Model**
3. Na seção **Custom Models**, clique em **Add Custom Model**
4. Preencha:

| Campo | Valor |
|---|---|
| **Model Name** | `lente-hyperbolic` |
| **Provider** | `3rd party (openai format)` |
| **Base URL** | `http://127.0.0.1:8400/v1` |
| **API Key** | `lente` (qualquer valor — o servidor não valida) |

5. Clique em **Add Model**

---

## Passo 3 — Usar

1. Abra o **painel do Copilot** no Obsidian (ícone no sidebar ou `Ctrl+Shift+P` → "Copilot")
2. No seletor de modelo, escolha **lente-hyperbolic**
3. Faça sua pergunta técnica normalmente

**Exemplo:**
> "Qual a bitola mínima de cabo para um chuveiro de 7500W em 220V segundo a NBR 5410?"

A resposta será gerada pelo LLM **ancorada nos documentos indexados no manifold hiperbólico** — com citação de seção e origem.

---

## Verificação Rápida

Você pode testar se o servidor está funcionando sem o Obsidian:

```bash
# Healthcheck
curl http://127.0.0.1:8400/health

# Listar modelos
curl http://127.0.0.1:8400/v1/models

# Pergunta de teste
curl -X POST http://127.0.0.1:8400/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "lente-hyperbolic",
    "messages": [{"role": "user", "content": "o que diz a NBR 5410 sobre proteção contra choques?"}],
    "stream": false
  }'
```

---

## Solução de Problemas

| Problema | Solução |
|---|---|
| Copilot não encontra o modelo | Verifique se o servidor está rodando (`curl http://127.0.0.1:8400/health`) |
| "Network Error" no Copilot | Confirme que o Base URL inclui `/v1` no final |
| Respostas sem contexto técnico | Rode a ingestão primeiro: `python pipeline.py` |
| Groq não conecta | Verifique se a variável `GROQ_API_KEY` está definida corretamente |
| Porta 8400 ocupada | Edite `API_PORT` em `config.py` e atualize o Base URL no Copilot |
