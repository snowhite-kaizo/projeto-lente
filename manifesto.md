
# Projeto — Manifesto Técnico
**Versão:** 0.1 — Fundação  
**Status:** Planejamento  
**Origem:** Arquivamento do Ancile CogOS (Epoch 1)

---

## O que é este projeto

Um processador de documentos técnicos que transforma qualquer fonte de
conhecimento denso em memória consultável e cruzável com contexto real.

A metáfora central: uma **lente**. O documento técnico (NBR, lei, API,
manual) é a lente. O caso do usuário (projeto, processo, codebase) é o
objeto. O sistema mostra o objeto visto através da lente — não gera
conteúdo, não opina sem base, não inventa.

---

## O que o sistema faz

**Ingestão:** recebe qualquer documento técnico em qualquer formato
(PDF, DOCX, MD, TXT, XLSX) e o transforma em chunks `.md` estruturados,
navegáveis e recuperáveis. A estrutura do documento original é preservada
— uma seção de norma não é cortada no meio, uma tabela não é fragmentada.

**Indexação:** os chunks são vetorizados com BERT local e indexados em
SQLite com geometria hiperbólica mínima. A hierarquia do documento
(capítulo → seção → subseção → tabela) é preservada como estrutura
topológica, não achatada em vetor plano.

**Consulta:** o usuário pergunta em linguagem natural. O sistema recupera
os chunks mais relevantes por busca híbrida (semântica + lexical) e
monta o contexto para o LLM responder com citação de fonte precisa.

**Modo Lente:** o usuário traz seu contexto específico (arquivo de
projeto, trecho de contrato, código, planta). O sistema usa o corpus
técnico indexado como régua para analisar o caso concreto.

---

## O que o sistema não faz

- Não gera notas
- Não escreve no vault de forma autônoma
- Não tem daemon rodando em background
- Não modela o sistema operacional
- Não tem termodinâmica, Kuramoto, cristalização, decaimento de energia
- Não tem sensor de processos, inotify, manifold de serviços
- Não é um assistente geral — é um especialista em documentos técnicos

---

## Princípios de design

**Read-only por padrão.** O corpus entra, é processado uma vez, vira
chunks. O LLM consulta, não cria. Escrita só acontece na ingestão,
nunca durante a consulta.

**Zero processos em background.** `ingest` roda quando você adiciona
um documento. `query` roda quando você tem uma pergunta. Entre esses
momentos, nenhum processo está ativo.

**Hierarquia preservada.** Documentos técnicos têm estrutura
intencional. A NBR 5410 seção 6.2.3.1 não é intercambiável com a
seção 4.1.2. O chunker respeita essa hierarquia. O índice a preserva.
A busca a usa.

**Geometria mínima.** A projeção hiperbólica existe por uma razão
específica: evitar oversquashing da hierarquia técnica quando documentos
têm muitos níveis de aninhamento (capítulo > seção > subseção > item >
tabela > nota). Nada além disso. Sem física, sem oscilações, sem
termodinâmica.

**Citação obrigatória.** Toda resposta cita a seção de origem. Se o
sistema não encontrou base no corpus, diz isso. Não alucina normas.

---

## Arquitetura

```
CAMADA 1 — INGESTÃO (roda uma vez por documento)
┌─────────────────────────────────────────────────────┐
│  parser/          detecta formato, extrai texto      │
│    ├── pdf.py     PyMuPDF, preserva estrutura        │
│    ├── docx.py    python-docx                        │
│    ├── xlsx.py    openpyxl, preserva cabeçalhos      │
│    ├── md.py      passthrough com validação          │
│    └── txt.py     detecção de estrutura por padrão   │
│                                                      │
│  chunker.py       divide por hierarquia semântica    │
│    ├── respeita seções numeradas (1.2.3)             │
│    ├── preserva tabelas inteiras                     │
│    └── emite chunks .md com frontmatter de origem   │
│                                                      │
│  pipeline.py      orquestra parser + chunker         │
│    └── entrada: arquivo → saída: pasta de chunks    │
└─────────────────────────────────────────────────────┘

CAMADA 2 — MANIFOLD (roda após ingestão)
┌─────────────────────────────────────────────────────┐
│  embedder.py      BERT local → vetor hiperbólico     │
│    └── paraphrase-multilingual-MiniLM-L12-v2        │
│                                                      │
│  index.py         SQLite WAL                         │
│    ├── tabela chunks: id, uri, vetor, hierarquia     │
│    └── tabela docs: id, nome, formato, data          │
│                                                      │
│  search.py        busca híbrida                      │
│    ├── fase 1: BERT semântico → top-20               │
│    └── fase 2: BM25 lexical → reranqueia → top-5    │
└─────────────────────────────────────────────────────┘

CAMADA 3 — CONSULTA (roda por demanda)
┌─────────────────────────────────────────────────────┐
│  context.py       monta prompt com chunks + contexto │
│  chat.py          loop de conversa, histórico leve   │
│  albert.py        interface Albert (launcher Linux)  │
└─────────────────────────────────────────────────────┘

RAIZ
┌─────────────────────────────────────────────────────┐
│  cli.py           interface de linha de comando      │
│    ├── projeto ingest arquivo.pdf                   │
│    ├── projeto query "pergunta"                     │
│    └── projeto list                                 │
│  config.py        caminhos, modelo, limites          │
└─────────────────────────────────────────────────────┘
```

---

## Estrutura de diretórios

```
projeto/
├── MANIFESTO.md          ← este arquivo
├── config.py
├── cli.py
├── parser/
│   ├── __init__.py
│   ├── pdf.py
│   ├── docx.py
│   ├── xlsx.py
│   ├── md.py
│   └── txt.py
├── chunker.py
├── pipeline.py
├── manifold/
│   ├── __init__.py
│   ├── embedder.py       ← reciclado do Ancile (sensor_bert.py)
│   ├── hyperbolic.py     ← extraído do physics_engine.py (só proj + distance)
│   └── index.py
├── search.py
├── query/
│   ├── __init__.py
│   ├── context.py
│   └── chat.py
├── interface/
│   └── albert.py         ← reciclado do Ancile (simplificado)
├── plugins/
│   └── nbr5410.py        ← reciclado do Ancile (nbr5410_validator.py)
└── data/
    ├── chunks/           ← chunks .md gerados pela ingestão
    └── index.db          ← SQLite do manifold
```

---

## O que é reciclado do Ancile

| Arquivo Ancile | Destino no Projeto | O que muda |
|---|---|---|
| `sensors/sensor_bert.py` | `manifold/embedder.py` | Remove dependência de `core.config`, torna standalone |
| `core/physics_engine.py` | `manifold/hyperbolic.py` | Extrai apenas `proj()` e `distance()`. Remove Kuramoto, einstein_midpoint, tudo mais |
| `actuators/native/nbr5410_validator.py` | `plugins/nbr5410.py` | Remove `TOOL_SCHEMA` de LLM, transforma em função consultável diretamente |
| `interface/albert_plugin/__init__.py` | `interface/albert.py` | Remove tudo de daemon, termodinâmica, manifold. Mantém estrutura de plugin e lógica HTTP |

O que **não** é reciclado: daemon_topology, memory_db, api_server,
bootstrap, sensor_fs, sensor_proc, agent_cortex, tool_registry,
llm_router, fissao_rem, daemon_rem, xenoeconomy.

---

## Corpus inicial

A NBR 5410 (Instalações Elétricas de Baixa Tensão) é o documento de
referência para validação do sistema. Motivos:

- Estrutura hierárquica densa e previsível (ideal para testar o chunker)
- Tabelas críticas com dados numéricos (teste de preservação de tabelas)
- Domínio familiar ao desenvolvedor (valida qualidade das respostas)
- Resultado verificável (uma resposta sobre bitola de cabo é certa ou errada)

Expansão posterior: NBR 5419, NR-10, outros documentos técnicos por
domínio.

---

## Cronograma

### Mês 1 — MVP funcional
**Semanas 1-2:** parser PDF + chunker semântico para normas técnicas.
Entregável: NBR 5410 transformada em chunks `.md` navegáveis com
hierarquia preservada.

**Semanas 3-4:** manifold + busca híbrida + CLI básico.
Entregável: `projeto query "bitola para chuveiro 7500W em 220V"`
retorna resposta com citação de seção da NBR.

### Mês 2 — Qualidade e cobertura
Refinamento do chunker com documentos de outros domínios. BM25
calibrado. Mais parsers testados. Modo Lente básico (contexto do
usuário + corpus).

### Mês 3 — Modo Lente completo
Cruzamento estruturado entre contexto do usuário e corpus. Plugin
NBR 5410 como validador determinístico integrado à consulta.
Interface Albert polida.

### Mês 4 — Exploração
Visualização hiperbólica no Obsidian (se fizer sentido).
Expansão de corpus. Refinamento baseado em uso real acumulado.

---

## Decisão sobre geometria hiperbólica

A projeção hiperbólica é mantida com escopo estritamente definido:
preservar a hierarquia de documentos técnicos com muitos níveis de
aninhamento sem oversquashing.

O que isso significa na prática: a distância geodésica entre
"NBR 5410 > Seção 6 > 6.2 > 6.2.3 > Tabela 36" e
"NBR 5410 > Seção 6 > 6.2 > 6.2.3" deve ser menor do que a distância
entre documentos de seções diferentes. O espaço euclidiano achata essa
hierarquia. O hiperboloide a preserva.

Nada além disso. Sem energia, sem fase, sem oscilação, sem decaimento.

---

## Nota de arquivamento

O Ancile CogOS (Epoch 1) está arquivado em `ancile_archive/`.
A geometria hiperbólica, a estrutura de manifold e os experimentos
com termodinâmica cognitiva permanecem como referência para exploração
futura. O aprendizado foi real — a complexidade prematura foi o único
erro.