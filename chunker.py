"""
Projeto Lente — Chunker Obsidian-Ready (v3 — Topologia do Manifold)

Transforma a saída do parser PDF em notas Markdown estruturadas para
consumo simultâneo por:
  1. RAG (busca semântica + BM25)
  2. Humano no Obsidian (frontmatter ontológico, tabelas nativas, nomes legíveis)
  3. Graph View do Obsidian (topologia via wikilinks explícitos)

Módulos:
  1. Higienização de Texto (Dehifenização + Linhas Órfãs)
  2. Costura de Drop Caps
  3. Detector de Vazamento de Colunas (Anti-Contaminação)
  4. Formatação de Tabelas Markdown Nativas
  5. Classificador Ontológico (5 classes)
  6. Gerador de Nomes Amigáveis (Slug)
  7. Rodapé Topológico (Fio de Ariadne)
  8. Router Mestre (Hub Hierárquico)
  9. Orquestrador Principal (Two-Pass)
"""

import re
import json
import unicodedata
import hashlib
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

from parser.pdf import extract_content


# ==============================================================================
# Módulo 1: Higienização de Texto (Cirurgia Fina)
# ==============================================================================

def _dehyphenate(texto: str) -> str:
    """Remove hifenização de quebra de linha (ex: 'ele- trico' -> 'eletrico').

    Detecta padrões onde uma palavra foi cortada por hífen no final da linha
    (artefato de diagramação em colunas) e reconstrói a palavra original.
    """
    # Padrão: palavra- \n continuação (com espaços opcionais)
    # Ex: "ele-\ntrico" ou "ele- trico" -> "eletrico"
    texto = re.sub(r'(\w)- (\w)', r'\1\2', texto)
    texto = re.sub(r'(\w)-\n(\w)', r'\1\2', texto)
    return texto


def _limpar_linhas_orfas(texto: str) -> str:
    """Remove linhas numéricas órfãs (números de página, rodapés) e marcadores editoriais."""
    linhas: List[str] = texto.split('\n')
    linhas_limpas: List[str] = []

    for linha in linhas:
        stripped: str = linha.strip()
        # Descarta linhas que são apenas números (paginação)
        if stripped.isdigit():
            continue
        # Descarta linhas de copyright/rodapé editorial
        if stripped.startswith('©') or 'Copyright' in stripped:
            continue
        linhas_limpas.append(linha)

    return '\n'.join(linhas_limpas)


# ==============================================================================
# Módulo 2: Costura de Drop Caps (Letras Capitulares)
# ==============================================================================

def stitch_drop_caps(blocos: List[str]) -> List[str]:
    """Reconstrói palavras quebradas por drop caps (Letras Capitulares).

    O PyMuPDF extrai letras capitulares como blocos separados.
    Ex: bloco["U"] + bloco["ma falta..."] -> bloco["Uma falta..."]

    Aplica strip() agressivo antes de testar, eliminando espaços ocultos
    (tabs, espaços não-quebrantes, etc.) que poderiam mascarar o caractere.
    """
    blocos_costurados: List[str] = []
    skip_next: bool = False

    for i in range(len(blocos)):
        if skip_next:
            skip_next = False
            continue

        # Strip agressivo: remove espaços, tabs, \r, \n, nbsp, etc.
        bloco_limpo: str = blocos[i].strip()

        # A Regra: 1 único caractere, é letra (alfabético), e tem um próximo bloco
        if len(bloco_limpo) == 1 and bloco_limpo.isalpha() and i + 1 < len(blocos):
            proximo_bloco: str = blocos[i + 1].strip()

            # Remove qualquer quebra de linha órfã que ficou colada no início
            proximo_bloco = proximo_bloco.lstrip('\n\r')

            # Une sem espaço: "U" + "ma falta elétrica" -> "Uma falta elétrica"
            bloco_reconstruido: str = bloco_limpo + proximo_bloco
            blocos_costurados.append(bloco_reconstruido)
            skip_next = True
        else:
            blocos_costurados.append(bloco_limpo)

    return blocos_costurados


# ==============================================================================
# Módulo 3: Detector de Vazamento de Colunas (Anti-Contaminação)
# ==============================================================================

# Padrões que indicam início de uma nova seção/contexto dentro do mesmo bloco
_PADROES_RUPTURA: List[re.Pattern[str]] = [
    re.compile(r'^Exemplos?:', re.IGNORECASE),
    re.compile(r'^Nota:', re.IGNORECASE),
    re.compile(r'^Observa(?:ção|ções):', re.IGNORECASE),
    re.compile(r'^NOTA\b', re.IGNORECASE),
    re.compile(r'^Tabela\s+\d+', re.IGNORECASE),
    re.compile(r'^Figura\s+\d+', re.IGNORECASE),
]


def _eh_inicio_novo_contexto(linha: str) -> bool:
    """Verifica se uma linha representa o início de uma nova seção ou contexto."""
    stripped: str = linha.strip()
    for padrao in _PADROES_RUPTURA:
        if padrao.match(stripped):
            return True
    return False


def _frase_termina_naturalmente(linha: str) -> bool:
    """Verifica se a linha termina com pontuação de encerramento de frase."""
    stripped: str = linha.rstrip()
    if not stripped:
        return True
    return stripped[-1] in '.;:!?)'


def segmentar_bloco(texto: str) -> List[str]:
    """Segmenta um bloco de texto que pode conter vazamento de colunas.

    Analisa o fluxo gramatical linha a linha. Se detecta uma ruptura abrupta
    de contexto (ex: uma frase que não terminou + linha iniciando com 'Exemplos:'),
    corta o bloco em sub-chunks limpos.

    Retorna uma lista de strings (sub-chunks). Se não houver vazamento,
    retorna o bloco original como único elemento da lista.
    """
    linhas: List[str] = texto.split('\n')
    segmentos: List[str] = []
    buffer_atual: List[str] = []

    for i, linha in enumerate(linhas):
        stripped: str = linha.strip()

        # Ignora linhas completamente vazias (preserva como separadores)
        if not stripped:
            buffer_atual.append(linha)
            continue

        # Detecta início de novo contexto
        if _eh_inicio_novo_contexto(stripped) and buffer_atual:
            # Verifica se a linha anterior terminou naturalmente
            linhas_anteriores: List[str] = [l for l in buffer_atual if l.strip()]
            if linhas_anteriores and not _frase_termina_naturalmente(linhas_anteriores[-1]):
                # Ruptura abrupta detectada: corta aqui
                segmento: str = '\n'.join(buffer_atual).strip()
                if segmento:
                    segmentos.append(segmento)
                buffer_atual = [linha]
                continue

        buffer_atual.append(linha)

    # Esvazia o buffer final
    segmento_final: str = '\n'.join(buffer_atual).strip()
    if segmento_final:
        segmentos.append(segmento_final)

    return segmentos if segmentos else [texto]


# ==============================================================================
# Módulo 4: Formatação de Tabelas Markdown Nativas
# ==============================================================================

def format_table_markdown(matriz: List[List[Any]]) -> Tuple[str, str]:
    """Converte uma matriz para dupla representação Obsidian-friendly.

    Retorna (contexto_semantico, tabela_markdown):
      - contexto_semantico: Texto linearizado para indexação BERT/BM25.
      - tabela_markdown: Tabela Markdown pura com pipes e separadores,
        renderizável nativamente no Obsidian.
    """
    if not matriz or len(matriz) < 2:
        return "", ""

    # Limpa quebras de linha perdidas dentro das células
    matriz_limpa: List[List[str]] = [
        [str(celula).replace('\n', ' ').strip() if celula else ""
         for celula in linha]
        for linha in matriz
    ]
    cabecalho: List[str] = matriz_limpa[0]
    num_colunas: int = len(cabecalho)

    # --- 1. Payload Semântico (BERT/BM25) ---
    # Texto linear descritivo para que o embedding capture a semântica
    contexto_semantico: str = f"Tabela: {' | '.join(cabecalho)}\n"
    for idx, linha in enumerate(matriz_limpa[1:], start=1):
        partes: List[str] = [
            f"{cabecalho[c]}: {val}"
            for c, val in enumerate(linha) if c < num_colunas and val
        ]
        if partes:
            contexto_semantico += f"Linha {idx}: {', '.join(partes)}.\n"

    # --- 2. Tabela Markdown Pura (Obsidian) ---
    md_table: str = "| " + " | ".join(cabecalho) + " |\n"
    md_table += "| " + " | ".join(["---"] * num_colunas) + " |\n"
    for linha in matriz_limpa[1:]:
        # Garante que a linha tenha o mesmo número de colunas do cabeçalho
        linha_completa: List[str] = (linha + [""] * num_colunas)[:num_colunas]
        md_table += "| " + " | ".join(linha_completa) + " |\n"

    return contexto_semantico.strip(), md_table.strip()


# ==============================================================================
# Módulo 5: Classificador Ontológico (Taxonomia de 5 Classes)
# ==============================================================================

# --- Carregamento da Ontologia Dinâmica ---

_ONTOLOGY = {}
_ONTOLOGY_PATH = Path(__file__).resolve().parent / "data" / "ontology.json"

try:
    if _ONTOLOGY_PATH.exists():
        with open(_ONTOLOGY_PATH, "r", encoding="utf-8") as f:
            _ONTOLOGY = json.load(f)
    else:
        print(f"⚠️ Arquivo de ontologia não encontrado em {_ONTOLOGY_PATH}. Usando fallbacks padrão.")
except Exception as e:
    print(f"⚠️ Erro ao carregar {_ONTOLOGY_PATH}: {e}. Usando fallbacks padrão.")

def _obter_padrao_combinado(classe_alvo: str, default_regex: str) -> re.Pattern[str]:
    patterns = []
    # Busca na seção generic
    generic_val = _ONTOLOGY.get("generic", {}).get(classe_alvo)
    if generic_val:
        patterns.append(generic_val)
    # Busca em todas as chaves de domains
    for domain_name, domain_dict in _ONTOLOGY.get("domains", {}).items():
        val = domain_dict.get(classe_alvo)
        if val:
            patterns.append(val)
            
    if not patterns:
        return re.compile(default_regex, re.IGNORECASE)
    
    # Une todos usando OR (|)
    combined = "|".join(f"(?:{p})" for p in patterns)
    return re.compile(combined, re.IGNORECASE)

# Fallbacks padrão caso o JSON falhe ou esteja vazio
_DEFAULT_RULE = r'\b(Deve\b|Dimensionamento|Obrigat[óo]ri[oa]|Tabela\s+\d+|Prescri[çc][ãa]o|Requisito|Proibid[oa]|N[ãa]o\s+[eé]\s+permitid[oa]|Imp[õo]e\b|M[íi]nimo|M[áa]ximo|Limite\b)'
_DEFAULT_PROCESS = r'\b(Manuten[çc][ãa]o|Manobra|Instala[çc][ãa]o|Ensaio|Verifica[çc][ãa]o|Inspe[çc][ãa]o)'
_DEFAULT_EVENT = r'\b(Falta\s+el[ée]trica|Curto[\s-]?circuito|Sobretens[ãa]o|Surto\b|Sobrecorrente|Descarga\s+atmosf[ée]rica|Sobrecarga|Choque\s+el[ée]trico|Incêndio)'
_DEFAULT_OBJECT = r'\b(Disjuntor|Condutor(?:es)?|Tomada|Eletroduto|Interruptor|Quadro\s+de\s+distribui[çc][ãa]o|Barramento|Transformador|Cabo\b|Fus[íi]vel|Chave\s+seccionadora|DR\b|DPS\b|IDR\b|DDR\b|Contator|Rel[eé]\b)'
_DEFAULT_SUBJECT = r'\b(Concession[áa]ria|Profissional\s+qualificado|Usu[áa]rio|Consumidor|Projetista|BA[1-5]\b|Pessoa\s+(?:advertida|qualificada)|Instalador|Respons[áa]vel\s+t[ée]cnico)'
_DEFAULT_NORMAS = r'\b(NBR|ISO|IEC|ASME|IEEE|NR|EN|DIN|ASTM)\s*([a-zA-Z0-9./-]+)\b'

_REGEX_RULE = _obter_padrao_combinado("Rule", _DEFAULT_RULE)
_REGEX_PROCESS = _obter_padrao_combinado("Process", _DEFAULT_PROCESS)
_REGEX_EVENT = _obter_padrao_combinado("Event", _DEFAULT_EVENT)
_REGEX_OBJECT = _obter_padrao_combinado("Object", _DEFAULT_OBJECT)
_REGEX_SUBJECT = _obter_padrao_combinado("Subject", _DEFAULT_SUBJECT)

_NORMAS_PATTERN = _ONTOLOGY.get("norms", {}).get("standard_patterns", _DEFAULT_NORMAS)
_REGEX_NORMAS = re.compile(_NORMAS_PATTERN, re.IGNORECASE)


def _extrair_tags(texto: str, classes: List[str], eh_tabela: bool) -> List[str]:
    """Extrai tags automáticas do conteúdo do chunk.

    Tags fixas:
      - #engenharia (sempre presente)
      - #tabela (se o chunk veio de uma tabela)

    Tags de classe:
      - #regra (se Rule in classes)
      - #evento (se Event in classes)
      - #processo (se Process in classes)
      - #componente (se Object in classes)

    Tags de Subject:
      - #envolve_pessoa (se _REGEX_SUBJECT matches)
      - #concessionaria, #ba4, etc. (slugified specific subject terms)

    Tags dinâmicas:
      - Referências normativas extraídas via regex (ex: #nbr5410, #nfc15-100)
    """
    tags: List[str] = ["engenharia"]

    if eh_tabela:
        tags.append("tabela")

    for classe in classes:
        if classe == "Rule":
            tags.append("regra")
        elif classe == "Event":
            tags.append("evento")
        elif classe == "Process":
            tags.append("processo")
        elif classe == "Object":
            tags.append("componente")

    # Subject rebaixado para tag
    if _REGEX_SUBJECT.search(texto):
        tags.append("envolve_pessoa")
        for match in _REGEX_SUBJECT.finditer(texto):
            term = match.group(0)
            if term:
                tags.append(_slugify(term, max_chars=30))

    # Extrai referências normativas
    normas_encontradas: set[str] = set()
    for match in _REGEX_NORMAS.finditer(texto):
        prefixo = match.group(1)
        numero = match.group(2)
        if prefixo and numero:
            # Normaliza: "NBR 5410" -> "nbr5410", "ISO 9001" -> "iso9001"
            tag_norma: str = f"{prefixo.lower()}{numero.lower().replace(' ', '')}"
            normas_encontradas.add(tag_norma)

    tags.extend(sorted(normas_encontradas))
    
    # Remove duplicados mantendo a ordem
    tags_unicas: List[str] = []
    for tag in tags:
        if tag not in tags_unicas:
            tags_unicas.append(tag)
            
    return tags_unicas


def _extrair_alias(texto: str) -> str:
    """Extrai a primeira frase significativa como alias (max 60 chars).

    Remove pontuação final e trunca de forma limpa na última palavra inteira.
    """
    # Pega a primeira frase (até o primeiro ponto, ponto-e-vírgula, ou quebra de linha)
    match: Optional[re.Match[str]] = re.match(r'([^.\n;!?]+)', texto.strip())
    if not match:
        return ""

    frase: str = match.group(1).strip()

    # Trunca em 60 chars na última palavra inteira
    if len(frase) > 60:
        frase = frase[:60].rsplit(' ', 1)[0]

    return frase


def _detectar_secoes(texto: str) -> List[str]:
    """Detecta numerações de seções técnicos (ex: '6.2.3.1') no início de linhas do texto."""
    secoes = []
    # Padrão: número de seção no início de linha
    pattern = re.compile(r'^(?:[#\s]*)\b(\d+(?:\.\d+){1,5})\b[\s\-:]*(.*)', re.MULTILINE)
    matches = pattern.finditer(texto)
    for match in matches:
        num = match.group(1).strip()
        rest = match.group(2).strip()
        if rest:
            # Pega as primeiras palavras até o primeiro ponto ou 50 caracteres
            titulo = re.split(r'[.;!?]', rest)[0].strip()
            if len(titulo) > 50:
                titulo = titulo[:50].rsplit(' ', 1)[0] + "..."
            secoes.append(f"{num} {titulo}")
        else:
            secoes.append(num)
    return secoes



def classificar_chunk(texto: str, eh_tabela: bool = False) -> Dict[str, Any]:
    """Classifica o chunk em uma das 5 classes ontológicas (multi-label).

    Ordem de prioridade para a classe primária:
      1. Rule   — Termos imperativos e normativos
      2. Process — Procedimentos deliberados (Manutenção, Manobra, Instalação, etc.)
      3. Event  — Ocorrências súbitas indesejadas (Falta, Curto-circuito, etc.)
      4. Object — Componentes físicos
      5. Concept — Fallback (definições e princípios)

    Returns:
        Dict com chaves: 'class', 'classes', 'tags', 'aliases'
    """
    classes_detectadas: List[str] = []

    if _REGEX_RULE.search(texto):
        classes_detectadas.append("Rule")
    if _REGEX_PROCESS.search(texto):
        classes_detectadas.append("Process")
    if _REGEX_EVENT.search(texto):
        classes_detectadas.append("Event")
    if _REGEX_OBJECT.search(texto):
        classes_detectadas.append("Object")
        
    if not classes_detectadas:
        classes_detectadas.append("Concept")

    # Classe primária: a de maior prioridade entre as detectadas
    prioridade = ["Rule", "Process", "Event", "Object", "Concept"]
    classe_primaria = next(c for c in prioridade if c in classes_detectadas)

    tags: List[str] = _extrair_tags(texto, classes_detectadas, eh_tabela)
    alias: str = _extrair_alias(texto)
    aliases: List[str] = [alias] if alias else []

    return {
        "class": classe_primaria,
        "classes": classes_detectadas,
        "tags": tags,
        "aliases": aliases,
    }


# ==============================================================================
# Módulo 6: Gerador de Nomes Amigáveis (Slug)
# ==============================================================================

def _slugify(texto: str, max_chars: int = 30) -> str:
    """Converte texto em slug filesystem-safe.

    Pipeline:
      1. Normaliza Unicode (NFKD) para decompor acentos
      2. Remove diacríticos (categoria Mn)
      3. Converte para minúsculas
      4. Substitui espaços/pontuação por underscore
      5. Remove caracteres não-alfanuméricos
      6. Trunca na última palavra inteira dentro de max_chars
      7. Remove underscores duplicados e trailing
    """
    # Decompõe acentos: "ção" -> "ca~o" -> "cao"
    normalizado: str = unicodedata.normalize('NFKD', texto)
    sem_acentos: str = ''.join(
        c for c in normalizado if unicodedata.category(c) != 'Mn'
    )

    slug: str = sem_acentos.lower()
    # Substitui qualquer sequência de não-alfanuméricos por underscore
    slug = re.sub(r'[^a-z0-9]+', '_', slug)
    # Remove underscores de borda
    slug = slug.strip('_')

    # Trunca na última palavra inteira dentro do limite
    if len(slug) > max_chars:
        slug = slug[:max_chars].rsplit('_', 1)[0]

    return slug


def _gerar_nome_arquivo(
    texto: str,
    uri: str,
    num_pag: int,
    seg_idx: int,
    nomes_usados: set[str],
) -> str:
    """Gera um nome de arquivo único e legível para o chunk.

    Estratégia:
      1. Tenta extrair slug dos primeiros ~30 chars do texto limpo
      2. Se o slug estiver vazio ou já usado, appenda _p{pag}_s{seg}
      3. Prefixo 'chunk_' com o slug da URI para evitar colisões entre PDFs

    Args:
        texto: Conteúdo textual do chunk.
        uri: Nome do arquivo PDF de origem.
        num_pag: Número da página.
        seg_idx: Índice do segmento na página.
        nomes_usados: Set mutável de nomes já atribuídos nesta execução.

    Returns:
        Nome do arquivo sem extensão (ex: 'chunk_01_definicoes_definicao_falta_eletrica').
    """
    slug: str = _slugify(texto, max_chars=30)
    uri_slug: str = _slugify(re.sub(r'\.[a-zA-Z0-9]+$', '', uri), max_chars=30)

    if not slug or len(slug) < 3:
        # Fallback para hash determinístico se o texto não gerar slug útil
        hash_input: str = f"{uri}_p{num_pag}_s{seg_idx}"
        slug = hashlib.md5(hash_input.encode()).hexdigest()[:8]

    # Novo formato de nome: {uri_slug}_p{num_pag}_{slug}
    nome_base: str = f"{uri_slug}_p{num_pag}_{slug}"

    # Resolve colisões
    nome_final: str = nome_base
    if nome_final in nomes_usados:
        nome_final = f"{nome_base}_s{seg_idx}"

    # Último recurso: adiciona hash curto se ainda colidir
    contador: int = 2
    while nome_final in nomes_usados:
        hash_extra: str = hashlib.md5(
            f"{uri}_p{num_pag}_s{seg_idx}_{contador}".encode()
        ).hexdigest()[:4]
        nome_final = f"{nome_base}_{hash_extra}"
        contador += 1

    nomes_usados.add(nome_final)
    return nome_final


# ==============================================================================
# Módulo 7: Rodapé Topológico (Fio de Ariadne)
# ==============================================================================

def _gerar_rodape_topologico(
    chunk_id: str,
    idx: int,
    todos_ids: List[str],
    router_id: str,
) -> str:
    """Gera o rodapé de navegação topológica para um chunk.

    Injeta wikilinks que refletem a estrutura física (sequencial) do PDF,
    permitindo ao Graph View do Obsidian renderizar a cadeia documental.

    Formato:
      > **Topologia:** ⬅️ [[anterior]] | ⬆️ [[Router_Mestre]] | ➡️ [[próximo]]

    Edge cases:
      - Primeiro chunk: sem link anterior
      - Último chunk: sem link próximo
    """
    partes: List[str] = []

    # Link anterior
    if idx > 0:
        partes.append(f"⬅️ [[{todos_ids[idx - 1]}]]")
    else:
        partes.append("⬅️ ·")  # Início da cadeia

    # Link para o Router Mestre (hub)
    partes.append(f"⬆️ [[{router_id}]]")

    # Link próximo
    if idx < len(todos_ids) - 1:
        partes.append(f"➡️ [[{todos_ids[idx + 1]}]]")
    else:
        partes.append("➡️ ·")  # Fim da cadeia

    return f"\n\n---\n> **Topologia:** {' | '.join(partes)}"


# ==============================================================================
# Módulo 8: Router Mestre (Hub Hierárquico)
# ==============================================================================

def _gerar_router_mestre(
    router_id: str,
    uri: str,
    chunks_info: List[Dict[str, Any]],
    output_dir: str,
) -> None:
    """Gera a nota Router Mestre — hub central do grafo topológico.

    Esta nota é o ponto de convergência no Graph View do Obsidian.
    Cada chunk do documento aponta para ela (via ⬆️) e ela aponta
    para todos os chunks (via lista de wikilinks).

    Estrutura do arquivo gerado:
    ```yaml
    ---
    id: Router_Mestre_documento
    uri: documento.pdf
    tipo: router
    class: Index
    tags:
      - router
      - engenharia
    ---
    ```
    # 📋 Router Mestre: documento.pdf
    ## Chunks (N notas)
    1. [[chunk_id_1]] — `Rule` — Página X
    2. [[chunk_id_2]] — `Concept` — Página Y
    ...
    """
    # Frontmatter do Router
    frontmatter_linhas: List[str] = [
        "---",
        f"id: {router_id}",
        f"uri: {uri}",
        "tipo: router",
        "class: Index",
        "tags:",
        "  - router",
        "  - engenharia",
        "---",
    ]
    frontmatter: str = '\n'.join(frontmatter_linhas)

    # Corpo com lista hierárquica
    corpo_linhas: List[str] = [
        f"# 📋 Router Mestre: {uri}",
        "",
        f"**Total de chunks:** {len(chunks_info)}",
        "",
        "## Índice Topológico",
        "",
    ]

    for i, info in enumerate(chunks_info, start=1):
        classe: str = info.get('class', 'Concept')
        hierarquia: str = ' > '.join(info.get('hierarquia', []))
        tipo: str = info.get('tipo', 'texto')
        icone: str = "📊" if tipo == "tabela" else "📄"
        corpo_linhas.append(
            f"{i}. {icone} [[{info['id']}]] — `{classe}` — {hierarquia}"
        )

    conteudo: str = f"{frontmatter}\n{'\n'.join(corpo_linhas)}\n"
    filepath: Path = Path(output_dir) / f"{router_id}.md"
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(conteudo)

    print(f"🗺️  Router Mestre gerado: {filepath.name} ({len(chunks_info)} links)")


# ==============================================================================
# Módulo 9: Orquestrador Principal (Two-Pass)
# ==============================================================================

def _serializar_frontmatter(
    chunk_id: str,
    uri: str,
    tipo: str,
    hierarquia: List[str],
    ontologia: Dict[str, Any],
) -> str:
    """Gera o bloco YAML Frontmatter completo para um chunk .md.

    Formato gerado (compatível com Obsidian e PyYAML):
    ```yaml
    ---
    id: chunk_definicao_falta_eletrica
    uri: 01_definicoes.pdf
    tipo: texto
    hierarquia: ["Pagina 8"]
    class: Concept
    classes:
      - Concept
    tags:
      - engenharia
      - nbr5410
    aliases:
      - "Propaga ao longo de um sistema elétrico"
    ---
    ```
    """
    linhas: List[str] = [
        "---",
        f"id: {chunk_id}",
        f"uri: {uri}",
        f"tipo: {tipo}",
        f"hierarquia: {hierarquia}",
        f"class: {ontologia['class']}",
    ]

    # classes como lista YAML multi-linha
    if "classes" in ontologia:
        linhas.append("classes:")
        for cls in ontologia["classes"]:
            linhas.append(f"  - {cls}")

    # Tags como lista YAML multi-linha
    linhas.append("tags:")
    for tag in ontologia["tags"]:
        linhas.append(f"  - {tag}")

    # Aliases como lista YAML multi-linha
    if ontologia["aliases"]:
        linhas.append("aliases:")
        for alias in ontologia["aliases"]:
            linhas.append(f'  - "{alias}"')

    linhas.append("---")
    return '\n'.join(linhas)


def process_document(
    dados_documento: Dict[str, Any],
    output_dir: str = "data/chunks",
) -> None:
    """Transforma o dicionário do parser em arquivos .md estruturados.

    Arquitetura Two-Pass:

      PASS 1 — Buffer (nenhuma escrita em disco):
        1. Costura de Drop Caps (stitch_drop_caps)
        2. Dehifenização (_dehyphenate)
        3. Limpeza de linhas órfãs (_limpar_linhas_orfas)
        4. Segmentação anti-vazamento (segmentar_bloco)
        5. Classificação ontológica (classificar_chunk)
        6. Geração de nome amigável (_gerar_nome_arquivo)
        7. Serialização do Frontmatter YAML
        → Todos os chunks ficam armazenados em `buffer[]`

      PASS 2 — Topologia + Escrita:
        8. Injeta rodapé topológico (Fio de Ariadne) em cada chunk
        9. Gera o Router Mestre (hub hierárquico)
        → Escrita atômica para disco
    """
    import config
    if output_dir == "data/chunks":
        output_dir = config.CHUNKS_DIR
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    origem = dados_documento["metadata"]["origem"]
    try:
        import config
        vault_path = Path(config.VAULT_PATH).resolve()
        orig_path = Path(origem).resolve()
        if orig_path.is_relative_to(vault_path):
            uri = str(orig_path.relative_to(vault_path))
        else:
            uri = orig_path.name
    except Exception:
        uri = Path(origem).name

    nomes_usados: set[str] = set()

    # ID do Router Mestre para este documento
    uri_slug: str = _slugify(re.sub(r'\.[a-zA-Z0-9]+$', '', uri), max_chars=40)
    router_id: str = f"Router_Mestre_{uri_slug}"

    print(f"⚙️ Iniciando chunking Obsidian-Ready (v3 — Topologia) para: {uri}")

    # ══════════════════════════════════════════════════════════════════════
    # PASS 1: Buffer — processa todos os chunks sem escrever em disco
    # ══════════════════════════════════════════════════════════════════════

    # Cada entrada do buffer é um dict com: id, frontmatter, corpo, tipo,
    # class, hierarquia (tudo necessário para o Pass 2)
    buffer: List[Dict[str, Any]] = []
    ultima_secao: Optional[str] = None

    for pagina in dados_documento["paginas"]:
        num_pag: int = pagina["numero"]

        # === TEXTO ===

        # Passo 1: Costura dos Drop Caps
        blocos_texto: List[str] = stitch_drop_caps(pagina["blocos_texto"])

        # Passo 2 & 3: Dehifenização + Limpeza de cada bloco individual
        blocos_limpos: List[str] = []
        for bloco in blocos_texto:
            bloco = _dehyphenate(bloco)
            bloco = _limpar_linhas_orfas(bloco)
            bloco = bloco.strip()
            if bloco:
                blocos_limpos.append(bloco)

        if not blocos_limpos:
            continue

        # Passo 4: Monta o texto completo e aplica segmentação anti-vazamento
        texto_completo: str = "\n\n".join(blocos_limpos)
        sub_chunks: List[str] = segmentar_bloco(texto_completo)

        # Passo 5-7: Classifica, nomeia e serializa cada sub-chunk
        for seg_idx, segmento in enumerate(sub_chunks):
            segmento = segmento.strip()
            if not segmento:
                continue

            # Detecta seções técnicas
            secoes_encontradas = _detectar_secoes(segmento)
            if secoes_encontradas:
                ultima_secao = secoes_encontradas[-1]

            # Hierarquia
            hierarquia: List[str] = [f"Pagina {num_pag}"]
            if ultima_secao:
                hierarquia.append(ultima_secao)
            if len(sub_chunks) > 1:
                hierarquia.append(f"Segmento {seg_idx + 1}")

            # Classificação ontológica
            ontologia: Dict[str, Any] = classificar_chunk(segmento, eh_tabela=False)

            # Nome amigável
            chunk_id: str = _gerar_nome_arquivo(
                segmento, uri, num_pag, seg_idx, nomes_usados
            )

            # Frontmatter
            frontmatter: str = _serializar_frontmatter(
                chunk_id=chunk_id,
                uri=uri,
                tipo="texto",
                hierarquia=hierarquia,
                ontologia=ontologia,
            )

            # Buffer (SEM escrita em disco)
            buffer.append({
                "id": chunk_id,
                "frontmatter": frontmatter,
                "corpo": segmento,
                "tipo": "texto",
                "class": ontologia["class"],
                "classes": ontologia["classes"],
                "hierarquia": hierarquia,
            })

        # === TABELAS ===

        for idx, tabela in enumerate(pagina["tabelas"]):
            contexto_sem, tab_md = format_table_markdown(tabela)
            if not tab_md:
                continue

            # Combina o texto semântico + tabela para o corpo do chunk
            corpo_tabela: str = f"{contexto_sem}\n\n{tab_md}"

            # Classificação ontológica (usa o texto semântico para heurística)
            ontologia = classificar_chunk(contexto_sem, eh_tabela=True)

            # Nome amigável baseado no cabeçalho da tabela
            texto_para_slug: str = contexto_sem.split('\n')[0] if contexto_sem else f"tabela_{idx}"
            chunk_id = _gerar_nome_arquivo(
                texto_para_slug, uri, num_pag, idx, nomes_usados
            )

            hierarquia = [f"Pagina {num_pag}"]
            if ultima_secao:
                hierarquia.append(ultima_secao)
            hierarquia.append(f"Tabela {idx + 1}")

            frontmatter = _serializar_frontmatter(
                chunk_id=chunk_id,
                uri=uri,
                tipo="tabela",
                hierarquia=hierarquia,
                ontologia=ontologia,
            )

            # Buffer (SEM escrita em disco)
            buffer.append({
                "id": chunk_id,
                "frontmatter": frontmatter,
                "corpo": corpo_tabela,
                "tipo": "tabela",
                "class": ontologia["class"],
                "classes": ontologia["classes"],
                "hierarquia": hierarquia,
            })

    # ══════════════════════════════════════════════════════════════════════
    # PASS 2: Topologia + Escrita atômica
    # ══════════════════════════════════════════════════════════════════════

    # Lista ordenada de todos os chunk_ids (ordem = topologia do PDF)
    todos_ids: List[str] = [entry["id"] for entry in buffer]

    print(f"🔗 Costurando topologia: {len(todos_ids)} chunks em cadeia")

    for idx, entry in enumerate(buffer):
        # Injeta o rodapé topológico (Fio de Ariadne)
        rodape: str = _gerar_rodape_topologico(
            chunk_id=entry["id"],
            idx=idx,
            todos_ids=todos_ids,
            router_id=router_id,
        )

        # Montagem final: frontmatter + corpo + rodapé topológico
        conteudo_final: str = f"{entry['frontmatter']}\n{entry['corpo']}{rodape}\n"
        filepath: Path = Path(output_dir) / f"{entry['id']}.md"
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(conteudo_final)

    # Gera o Router Mestre (hub hierárquico)
    if buffer:
        _gerar_router_mestre(
            router_id=router_id,
            uri=uri,
            chunks_info=buffer,
            output_dir=output_dir,
        )

    print(f"📦 Chunker v3 finalizado: {len(buffer)} notas + 1 Router Mestre em '{output_dir}'.")
    print(f"   Topologia: cadeia de {len(todos_ids)} wikilinks + hub '{router_id}'.")


# ==============================================================================
# CLI
# ==============================================================================

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Uso: python chunker.py <caminho_para_o_pdf>")
        sys.exit(1)

    alvo: str = sys.argv[1]

    try:
        # Executa o pipeline: Parser -> Chunker
        dados_extraidos: Optional[Dict[str, Any]] = extract_content(alvo)
        if dados_extraidos:
            process_document(dados_extraidos)
    except FileNotFoundError as e:
        print(f"❌ Arquivo não encontrado: {e}")
    except Exception as e:
        print(f"❌ Erro no chunking: {e}")