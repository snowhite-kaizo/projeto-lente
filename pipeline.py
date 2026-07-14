import re
import yaml
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List
from manifold.embedder import BertEmbedder
from manifold.index import ManifoldIndex


def parse_chunk_md(filepath: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Lê o arquivo Markdown e separa o cabeçalho (frontmatter YAML) do corpo do texto.

    Utiliza PyYAML para parsing robusto do frontmatter rico gerado pelo chunker v2,
    que inclui campos de lista (tags, aliases) e strings (class).

    Args:
        filepath: Caminho para o arquivo .md do chunk.

    Returns:
        Tupla (metadata_dict, body_text) ou (None, None) se o frontmatter for inválido.
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        content: str = f.read()

    # Extrai o bloco entre os delimitadores '---'
    match: Optional[re.Match[str]] = re.match(
        r"---\n(.*?)\n---\n(.*)", content, re.DOTALL
    )
    if not match:
        return None, None

    frontmatter_raw: str = match.group(1)
    body: str = match.group(2).strip()

    # PyYAML parseia corretamente listas, strings e estruturas aninhadas
    try:
        metadata: Dict[str, Any] = yaml.safe_load(frontmatter_raw)
    except yaml.YAMLError:
        return None, None

    if not isinstance(metadata, dict):
        return None, None

    # Garante que 'hierarquia' seja sempre uma lista
    if 'hierarquia' in metadata and not isinstance(metadata['hierarquia'], list):
        metadata['hierarquia'] = []

    return metadata, body

def run_ingestion(chunks_dir: str = "data/chunks") -> None:
    """
    O Orquestrador da Ingestão.
    Lê os chunks físicos e os materializa no banco de dados topológico.

    Args:
        chunks_dir: Caminho para o diretório contendo os arquivos .md dos chunks.
    """
    import config
    if chunks_dir == "data/chunks":
        chunks_dir = config.CHUNKS_DIR
    chunks_path = Path(chunks_dir)
    # Exclui notas Router Mestre (hub topológico, não são chunks de conteúdo)
    md_files = [f for f in chunks_path.glob("*.md") if not f.name.startswith("Router_Mestre")]
    
    if not md_files:
        print(f"⚠️ Nenhum arquivo .md encontrado na pasta '{chunks_dir}'. Execute o chunker primeiro.")
        return

    print(f"🚀 Iniciando indexação de {len(md_files)} chunks no Manifold...\n")
    
    # Instancia o Banco e o Motor BERT (sem daemons, apenas carrega em memória)
    db = ManifoldIndex()
    embedder = BertEmbedder()
    
    for md_file in md_files:
        meta, body = parse_chunk_md(md_file)
        if not meta: 
            print(f"  [!] Ignorando {md_file.name} (Frontmatter inválido)")
            continue
            
        # 1. Vetoriza o corpo do texto (Traduz português para Lorentz)
        # Nota: Se for tabela, o BERT vai ler as frases que geramos no <ContextoSemantico>
        vetor_hiperbolico = embedder.encode(body, meta['hierarquia'])
        
        # 2. Garante que o documento "pai" exista na tabela de documentos
        ext_format = Path(meta['uri']).suffix.upper().replace('.', '') or "PDF"
        db.inserir_documento(meta['uri'], meta['uri'], ext_format)
        
        # 3. Salva a geometria e a topologia no banco de dados
        db.inserir_chunk(
            chunk_id=meta['id'],
            uri=meta['uri'],
            vetor=vetor_hiperbolico,
            hierarquia=meta['hierarquia'],
            tipo=meta['tipo'],
            classe=meta.get('class', 'Concept'),
            classes=meta.get('classes', [meta.get('class', 'Concept')]),
            tags=meta.get('tags', []),
            texto=body
        )
        print(f"  + Vórtice ancorado: {meta['id']} | Tipo: {meta['tipo']} | Hierarquia: {meta['hierarquia']}")
        
    print(f"\n✅ Ingestão Hiperbólica Concluída! Banco SQLite atualizado.")

if __name__ == "__main__":
    run_ingestion()