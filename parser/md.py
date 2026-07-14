import re
import sys
from pathlib import Path

def extract_content(md_path):
    """
    Lê o arquivo Markdown e retorna um dicionário estruturado com blocos de texto e tabelas.
    Mantém compatibilidade com a estrutura de saída do parser de PDF.
    """
    print(f"📄 Processando Markdown: {md_path}")
    
    try:
        with open(md_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        print(f"❌ Erro ao abrir o arquivo Markdown: {e}")
        return None
        
    # 1. Remove o YAML Frontmatter no início do arquivo
    frontmatter_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if frontmatter_match:
        content = content[frontmatter_match.end():]
        
    lines = content.splitlines()
    blocos_texto = []
    tabelas = []
    
    in_table = False
    current_table = []
    current_text_block = []
    
    def flush_text():
        nonlocal current_text_block
        if current_text_block:
            text = "\n".join(current_text_block).strip()
            if text:
                # Divide por parágrafos duplos (\n\n) para ter blocos de texto bem divididos
                paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
                blocos_texto.extend(paragraphs)
            current_text_block = []

    def flush_table():
        nonlocal current_table, in_table
        if current_table:
            parsed_rows = []
            for line in current_table:
                # Limpa pipes externos e divide as células
                row_content = line.strip()
                if row_content.startswith("|"):
                    row_content = row_content[1:]
                if row_content.endswith("|"):
                    row_content = row_content[:-1]
                cells = [c.strip() for c in row_content.split("|")]
                parsed_rows.append(cells)
                
            is_valid_table = False
            if len(parsed_rows) >= 2:
                # Verifica se a segunda linha é a de traços separadores (ex: |---|---|)
                sep_row = current_table[1].strip()
                if sep_row.startswith("|"):
                    sep_row = sep_row[1:]
                if sep_row.endswith("|"):
                    sep_row = sep_row[:-1]
                # Se contém apenas traços, dois pontos, espaços ou barras verticais
                if re.match(r"^[-\s:|]+$", sep_row):
                    is_valid_table = True
                    
            if is_valid_table:
                header = parsed_rows[0]
                # Pula o separador (índice 1) e pega as linhas de dados
                data_rows = parsed_rows[2:]
                tabelas.append([header] + data_rows)
            else:
                # Caso não seja tabela válida, devolve para o buffer de texto
                for line in current_table:
                    current_text_block.append(line)
                    
            current_table = []
            in_table = False

    for line in lines:
        stripped = line.strip()
        # Se a linha começa com pipe, indica que faz parte de uma tabela markdown
        if stripped.startswith("|"):
            if not in_table:
                flush_text()
                in_table = True
            current_table.append(line)
        else:
            if in_table:
                flush_table()
            current_text_block.append(line)
            
    # Limpa os buffers restantes ao chegar no fim do arquivo
    if in_table:
        flush_table()
    flush_text()
    
    documento_estruturado = {
        "metadata": {
            "origem": str(md_path),
            "paginas_totais": 1
        },
        "paginas": [
            {
                "numero": 1,
                "blocos_texto": blocos_texto,
                "tabelas": tabelas
            }
        ]
    }
    
    return documento_estruturado

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python parser/md.py <caminho_para_o_arquivo_md>")
        sys.exit(1)
        
    md_alvo = Path(sys.argv[1]).resolve()
    if not md_alvo.exists() or not md_alvo.is_file():
        print(f"Erro: Arquivo '{md_alvo}' não encontrado.")
        sys.exit(1)
        
    dados = extract_content(str(md_alvo))
    if dados:
        total_blocos = len(dados["paginas"][0]["blocos_texto"])
        total_tabelas = len(dados["paginas"][0]["tabelas"])
        print(f"✅ Estrutura Markdown gerada com sucesso:")
        print(f"   - {total_blocos} blocos de texto extraídos.")
        print(f"   - {total_tabelas} tabelas extraídas.")
