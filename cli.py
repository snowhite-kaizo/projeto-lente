#!/usr/bin/env python3
"""
Projeto Lente — Interface de Linha de Comando (CLI)
===================================================

Comandos suportados:
  projeto ingest <caminho_pdf>   - Divide e indexa o documento no manifold
  projeto query "<pergunta>"     - Realiza a busca híbrida e responde via LLM
  projeto list                   - Lista os documentos indexados no banco

Uso:
  python cli.py ingest data/pdfs/norma.pdf
  python cli.py query "bitola para chuveiro 7500W em 220V"
  python cli.py list
"""

import sys
import os
import sqlite3
from pathlib import Path

# Garante que os módulos locais sejam encontrados
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config

def cmd_ingest(filepath_str: str):
    """Executa o processamento do chunker e depois o pipeline de indexação."""
    filepath = Path(filepath_str)
    if not filepath.exists():
        print(f"❌ Erro: Arquivo ou pasta '{filepath_str}' não existe.")
        sys.exit(1)
        
    if filepath.is_dir():
        print(f"📂 Processando diretório (Vault): {filepath.resolve()}...")
        all_md_files = []
        for root, dirs, files in os.walk(filepath):
            # Ignora pastas ocultas (como .obsidian, .git) e _Assets
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != '_Assets' and d != 'data']
            for file in files:
                if file.endswith('.md') and not file.startswith('Router_Mestre'):
                    if file == '_relatorio_vault.md':
                        continue
                    all_md_files.append(Path(root) / file)
                    
        print(f"🔍 Encontrados {len(all_md_files)} arquivos Markdown no Vault.")
        if not all_md_files:
            print("⚠️ Nenhum arquivo Markdown encontrado.")
            return

        sucessos = 0
        from chunker import process_document
        from parser.md import extract_content
        
        for idx, md_file in enumerate(all_md_files, 1):
            print(f"[{idx}/{len(all_md_files)}] Chunkenizando: {md_file.name}...")
            try:
                dados_extraidos = extract_content(str(md_file))
                if dados_extraidos:
                    process_document(dados_extraidos)
                    sucessos += 1
            except Exception as e:
                print(f"❌ Erro ao processar {md_file.name}: {e}")
                
        print(f"✅ Chunker finalizado para {sucessos}/{len(all_md_files)} arquivos.")
        
        # Executa o pipeline de indexação
        try:
            from pipeline import run_ingestion
            print("\n⚡ Iniciando indexação semântica e topológica no Manifold...")
            run_ingestion()
        except Exception as e:
            print(f"❌ Erro na fase de indexação: {e}")
            sys.exit(1)
            
        return
        
    print(f"📄 Processando arquivo: {filepath.name}...")
    
    # 1. Executa o parser e o chunker
    try:
        from chunker import process_document
        
        ext = filepath.suffix.lower()
        if ext == ".pdf":
            from parser.pdf import extract_content
            formato = "PDF"
        elif ext == ".md":
            from parser.md import extract_content
            formato = "Markdown"
        else:
            print(f"❌ Erro: Formato '{ext}' não suportado. Use apenas .pdf ou .md.")
            sys.exit(1)
            
        print(f"🔍 Extraindo e dividindo em chunks ({formato})...")
        dados_extraidos = extract_content(filepath_str)
        if not dados_extraidos:
            print(f"❌ Falha na extração de texto do arquivo {formato}.")
            sys.exit(1)
            
        process_document(dados_extraidos)
    except Exception as e:
        print(f"❌ Erro na fase de chunking: {e}")
        sys.exit(1)
        
    # 2. Executa o pipeline de ingestão (embedding e inserção no SQLite)
    try:
        from pipeline import run_ingestion
        print("\n⚡ Iniciando indexação semântica e topológica no Manifold...")
        run_ingestion()
    except Exception as e:
        print(f"❌ Erro na fase de indexação: {e}")
        sys.exit(1)

def cmd_query(pergunta: str):
    """Executa a busca RAG e obtém a resposta do LLM."""
    try:
        from query.chat import LensChat
        chat = LensChat()
        chat.perguntar(pergunta)
    except Exception as e:
        print(f"❌ Erro ao processar consulta: {e}")
        sys.exit(1)

def cmd_list():
    """Lista todos os documentos ingeridos e o total de chunks associados."""
    if not Path(config.INDEX_DB).exists():
        print("⚠️ Banco de dados index.db não existe. Nenhuma lente indexada ainda.")
        return
        
    try:
        conn = sqlite3.connect(config.INDEX_DB)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT d.nome, d.formato, d.data_ingestao, COUNT(c.id) as total_chunks
            FROM docs d
            LEFT JOIN chunks c ON d.nome = c.uri
            GROUP BY d.nome
            ORDER BY d.data_ingestao DESC
        """)
        rows = cursor.fetchall()
        conn.close()
        
        if not rows:
            print("ℹ️ Nenhum documento registrado no banco de dados.")
            return
            
        print("\n👁️  LENTES CADASTRADAS NO MANIFOLD:")
        print("-" * 80)
        print(f"{'Nome do Arquivo':<40} | {'Formato':<8} | {'Total Chunks':<12} | {'Data de Ingestão':<20}")
        print("-" * 80)
        for row in rows:
            # Simplifica nome se for caminho absoluto
            nome = Path(row["nome"]).name
            data = row["data_ingestao"].split(".")[0] if row["data_ingestao"] else "N/A"
            print(f"{nome:<40} | {row['formato']:<8} | {row['total_chunks']:<12} | {data:<20}")
        print("-" * 80 + "\n")
        
    except Exception as e:
        print(f"❌ Erro ao acessar o banco de dados: {e}")
        sys.exit(1)

def print_help():
    print("Uso:")
    print("  python cli.py ingest <caminho_pdf>")
    print("  python cli.py query \"<sua pergunta>\"")
    print("  python cli.py list")
    sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print_help()
        
    comando = sys.argv[1].lower()
    
    if comando == "ingest":
        if len(sys.argv) < 3:
            print("Erro: Especifique o caminho do arquivo PDF.")
            print("Exemplo: python cli.py ingest data/pdfs/norma.pdf")
            sys.exit(1)
        cmd_ingest(sys.argv[2])
        
    elif comando == "query":
        if len(sys.argv) < 3:
            print("Erro: Especifique a sua pergunta entre aspas.")
            print("Exemplo: python cli.py query \"bitola para chuveiro 7500W\"")
            sys.exit(1)
        cmd_query(sys.argv[2])
        
    elif comando == "list":
        cmd_list()
        
    else:
        print(f"❌ Comando '{comando}' desconhecido.")
        print_help()
