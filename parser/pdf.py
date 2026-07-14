import fitz  # PyMuPDF
import sys
from pathlib import Path

def extract_content(pdf_path):
    """
    Lê o PDF e retorna um dicionário estruturado com blocos de texto e tabelas.
    """
    print(f"📚 Processando: {pdf_path}")
    
    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        print(f"Erro ao abrir o PDF: {e}")
        return None
    
    documento_estruturado = {
        "metadata": {"origem": str(pdf_path), "paginas_totais": len(doc)},
        "paginas": []
    }
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        pagina_dados = {
            "numero": page_num + 1,
            "blocos_texto": [],
            "tabelas": []
        }
        
        # 1. Extração de Blocos (Filtrando lixo e quebras excessivas)
        blocks = page.get_text("blocks")
        for b in blocks:
            if b[6] == 0:  # Apenas blocos de texto
                texto_limpo = b[4].strip().replace('\n', ' ')
                if texto_limpo:
                    pagina_dados["blocos_texto"].append(texto_limpo)
        
        # 2. Extração de Tabelas (Com filtro de sanidade)
        tables = page.find_tables()
        if tables.tables:
            for table in tables.tables:
                matriz = table.extract()
                if not matriz or not matriz[0]: continue
                
                cabecalho = str(matriz[0])
                # Ignora falsos positivos (caixas de texto com bordas)
                if cabecalho.count(' ') > 15 or matriz[0][0] is None:
                    continue
                
                pagina_dados["tabelas"].append(matriz)
                
        documento_estruturado["paginas"].append(pagina_dados)

    doc.close()
    return documento_estruturado

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python parser/pdf.py <caminho_para_o_pdf>")
        sys.exit(1)
    
    pdf_alvo = Path(sys.argv[1]).resolve()
    if not pdf_alvo.exists() or not pdf_alvo.is_file():
        print(f"Erro: Arquivo '{pdf_alvo}' não encontrado.")
        sys.exit(1)
        
    dados = extract_content(str(pdf_alvo))
    
    # Imprime um resumo do dicionário gerado para confirmar o funcionamento
    if dados:
        total_blocos = sum(len(p["blocos_texto"]) for p in dados["paginas"])
        total_tabelas = sum(len(p["tabelas"]) for p in dados["paginas"])
        print(f"✅ Estrutura gerada: {total_blocos} blocos de texto e {total_tabelas} tabelas extraídas.")

if __name__ == "__main__":
    # O caminho entra de forma dinâmica pelo terminal
    if len(sys.argv) < 2:
        print("Uso: python parser/pdf.py <caminho_para_o_pdf>")
        sys.exit(1)
    
    # Pathlib resolve o caminho absoluto de forma segura, independente do SO
    pdf_alvo = Path(sys.argv[1]).resolve()
    
    if not pdf_alvo.exists() or not pdf_alvo.is_file():
        print(f"Erro: O arquivo '{pdf_alvo}' não foi encontrado no sistema.")
        sys.exit(1)
        
    extract_content(str(pdf_alvo))