# Projeto Lente 👁️

> **Hyperbolic RAG (Retrieval-Augmented Generation) for Hierarchical Technical Standards & Regulatory Compliance.**

O **Projeto Lente** é um mecanismo RAG híbrido e topológico construído especificamente para processar e consultar documentos com estruturas hierárquicas profundas e regras numéricas rígidas, como as normas brasileiras da ABNT (ex: **NBR 5410** — Instalações Elétricas de Baixa Tensão).

A metáfora central é a de uma **lente**: o documento técnico atua como uma lente que amplia, valida e analisa um caso de uso real trazido pelo usuário, respondendo de forma concisa, rigorosa e com rastreabilidade absoluta de fontes.

---

## 🧠 Fundamentos Matemáticos: Por que RAG Hiperbólico?

### 1. O Problema do *Oversquashing* no Espaço Euclidiano
Documentos técnicos estruturados (Capítulo $\rightarrow$ Seção $\rightarrow$ Subseção $\rightarrow$ Tabela $\rightarrow$ Nota) comportam-se como **árvores ramificadas (hierarquias)**. 
No espaço euclidiano tradicional:
* O volume do espaço cresce polinomialmente com a dimensão $N$ ($V \propto r^N$).
* O número de nós de uma árvore cresce exponencialmente com a profundidade ($N \propto b^d$).

Ao tentar mapear uma hierarquia com alta profundidade em vetores euclidianos, os nós filhos são comprimidos contra a raiz. Esse fenômeno é conhecido como **oversquashing**, reduzindo drasticamente a capacidade de o modelo discriminar a proximidade semântica de seções aninhadas.

### 2. A Geometria de Lorentz (Hiperboloide)
No espaço hiperbólico, o volume cresce exponencialmente em relação ao raio ($V \propto \sinh^{N-1}(r)$). Isso permite embutir estruturas em árvore com perda de distorção quase nula. 

O Projeto Lente projeta os embeddings do modelo de linguagem (BERT local) em um **Hiperboloide de Lorentz**, definido pela restrição:

$$\langle x, x \rangle_L = -1, \quad x_0 > 0$$

onde o produto interno de Minkowski $\langle \cdot, \cdot \rangle_L$ é definido por:

$$\langle u, v \rangle_L = -u_0 v_0 + \sum_{i=1}^n u_i v_i$$

A distância geodésica entre dois pontos $u, v$ na superfície do hiperboloide é dada por:

$$d_L(u, v) = \text{arccosh}(-\langle u, v \rangle_L)$$

### 3. Estabilidade Numérica (`safe_acosh`)
Para evitar erros numéricos de ponto flutuante próximos à fronteira de luz ($\langle u, v \rangle_L \rightarrow -1$), o motor calcula a geodésica usando uma expansão de Taylor estável para valores próximos a $1$:

$$\text{se } x < 1 + 10^{-15}: \quad \text{arccosh}(x) \approx \sqrt{2(x - 1)}$$

### 4. Topo-Offsets baseados em Árvore
Antes de projetar os embeddings euclidianos clássicos para o espaço lorentziano, o sistema aplica um deslocamento determinístico no eixo temporal (coordenada $x_0$) com base no nível hierárquico (profundidade) da nota na árvore do documento original, garantindo que a proximidade estrutural física guie a distância geométrica final.

---

## 🏗️ Arquitetura de Software

```
                             [ PDF/MD Técnico ]
                                     │ (PyMuPDF Layout Parser)
                                     ▼
                               [ Chunker v3 ] ──► [ Markdown Chunks ] (Obsidian Vault)
                                     │
                                     ▼
                            [ Embedder BERT ]
                                     │ (Projeção Lorentz + Topo-Offsets)
                                     ▼
                            [ Manifold SQLite ] ──► (Armazena geometria e FTS5 Lexical)
                                     │
            ┌────────────────────────┴────────────────────────┐
            ▼                                                 ▼
    (Busca Semântica Hiperbólica)                     (Busca Lexical BM25)
            │                                                 │
            └────────────────────────┬────────────────────────┘
                                     ▼
                        [ Reciprocal Rank Fusion ]
                                     │
                                     ▼
                          [ LLM RAG Prompt Engine ] ◄── [ Motores Físicos/Plugins ]
                                     │
                                     ▼
                           [ Interface Obsidian ]
```

### Camadas do Sistema

1. **Camada de Ingestão (`parser/`, `chunker.py`, `pipeline.py`):**
   * Extração limpa preservando tabelas estruturadas e costurando drop-caps quebrados.
   * Segmentação baseada em limites semânticos reais, gerando arquivos Markdown enriquecidos com frontmatter YAML e rodapés topológicos (links "Ariadne" ligando o chunk anterior e posterior).
   
2. **Camada de Geometria (`manifold/`):**
   * **`embedder.py`:** Carrega o BERT local (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`) e aplica as projeções geométricas hiperbólicas.
   * **`index.py`:** SQLite configurado no modo WAL para armazenamento dos vetores binários e indexação textual FTS5.
   
3. **Mecanismo de Busca Híbrida (`search.py`):**
   * Fusão híbrida (RRF - *Reciprocal Rank Fusion*) combinando o ranking de menor distância hiperbólica e o ranking por correspondência léxica (BM25 FTS5).
   * **Motores Determinísticos (Plugins):** Se a busca identifica consultas quantitativas (ex: *"chuveiro 7500W em 220V com 15m"*), ela executa automaticamente scripts em Python (`plugins/`) de física de dimensionamento e injeta um relatório matemático exato com prioridade máxima no prompt do LLM.

4. **API de Consulta (`api_server.py` & `query/`):**
   * Servidor FastAPI que simula as rotas oficiais de chat da API do OpenAI, permitindo integração direta plug-and-play com ferramentas como o **Obsidian Copilot**.

---

## 🚀 Como Executar o Projeto

### Pré-requisitos
* Python 3.10 ou superior.

### 1. Clonar e Instalar Dependências
```bash
# Clone o repositório
git clone https://github.com/seu-usuario/projeto-lente.git
cd projeto-lente

# Crie e ative o ambiente virtual
python -m venv venv
source venv/bin/activate

# Instale os pacotes requeridos
pip install -r requirements.txt
```
*(Nota: Certifique-se de que os pacotes `pymupdf`, `pyyaml`, `numpy`, `torch`, `transformers` e `fastapi[all]` estão no seu `requirements.txt`)*

### 2. Configurar Variáveis de Ambiente
Copie o modelo do arquivo de ambiente:
```bash
cp .env.example .env
```
Abra o arquivo `.env` e configure suas credenciais (principalmente sua `GROQ_API_KEY` e o caminho do seu vault em `VAULT_PATH`).

### 3. Ingestão de Documentos (CLI)
Para povoar a base com um PDF normativo ou indexar recursivamente todo o seu Obsidian Vault:
```bash
# Ingerir um arquivo PDF individual
python cli.py ingest /caminho/do/seu/documento.pdf

# Ingerir e indexar recursivamente um Vault/diretório de notas Markdown
python cli.py ingest /caminho/do/seu/diretorio_vault/
```
O script fará o parsing, criará a cadeia de markdown linkada com frontmatter rico em `data/chunks` e atualizará o banco de dados semântico no manifold.

### 4. Consultas locais via Terminal
```bash
python cli.py query "Qual é o volume de proteção de um chuveiro?"
```

### 5. Iniciar o Servidor Ponte (Obsidian)
Para disponibilizar o modelo local de RAG e o Loop de Agente para o Obsidian:
```bash
python api_server.py
```
O servidor será aberto no endereço local `http://127.0.0.1:8400`.

---

## 🤖 Loop de Agente Autônomo (Sistema de Arquivos)

O Projeto Lente atua como um agente autônomo com controle seguro do sistema de arquivos através de chamadas de ferramentas (*tool-calling*) síncronas e em streaming:

* **Escrita Atômica:** Garante integridade de dados usando arquivos temporários e `os.replace` para evitar corrupção durante a escrita das notas.
* **Filtro de Membrana:** Higieniza e purifica a seção de conexões das notas markdown de forma topologicamente limpa (apenas wikilinks válidos formatados).
* **Metadados do Vault (Lente):** Gerencia metadados estruturais nativos como `tipo`, `dominio`, `maturidade` e conexões topológicas (`centralidade_grau`), eliminando campos legados e garantindo total compatibilidade com o ecossistema de templates do Obsidian.
* **Ações Suportadas:** O agente pode criar, ler, editar, listar e excluir notas do Vault de forma automática e em tempo real baseando-se no diálogo.

---

## 🔌 Integração com o Obsidian Copilot

Para usar o Projeto Lente como o cérebro de RAG do seu Vault do Obsidian:

1. Abra as configurações do plugin **Copilot** no Obsidian.
2. Defina os seguintes parâmetros na seção de provedores personalizados (3rd Party Provider - OpenAI format):
   * **Provider:** `3rd party (openai format)`
   * **Base URL:** `http://127.0.0.1:8400/v1`
   * **API Key:** *(Qualquer valor fictício, ex: `lente-key`)*
   * **Model:** `lente-hyperbolic`
3. Salve e abra o chat lateral. Qualquer pergunta enviada utilizará a busca híbrida lorentziana sobre a NBR 5410 com a persona do Engenheiro Mentor!

---

## 📜 Licença
Distribuído sob a licença MIT. Veja `LICENSE` para mais informações.
