import re
from typing import Optional, Dict, Any

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "calcular_fator_agrupamento",
        "description": "Calcula o Fator de Correção de Agrupamento (FCA) conforme a Tabela 42 da NBR 5410 com base no número de circuitos agrupados.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_circuitos": {"type": "integer", "description": "Número total de circuitos agrupados no mesmo conduíte"}
            },
            "required": ["num_circuitos"]
        }
    }
}

METADATA = {
    "id": "calc_fator_agrupamento",
    "uri": "plugins/fator_agrupamento.py",
    "hierarquia": ["Motor de Cálculo Determinístico", "Fator de Agrupamento (NBR 5410)"],
    "tipo": "rule",
    "class": "Rule",
    "classes": ["Rule"],
    "tags": ["calculo", "dimensionamento", "eletrica"]
}

def match_and_extract(query: str) -> Optional[Dict[str, Any]]:
    query_lower = query.lower()
    
    # Palavras-chave indicando intenção de fator de agrupamento
    palavras_chave = ["agrupamento", "agrupar", "agrupados", "fca", "conduite", "conduíte", "eletroduto", "juntos"]
    tem_intencao = any(p in query_lower for p in palavras_chave)
    if not tem_intencao:
        return None
        
    # Busca por número de circuitos (ex: "4 circuitos", "3 cabos", "2 condutos")
    circ_match = re.search(r"(\d+)\s*(?:circuito|cabo|fio)", query_lower)
    circ = None
    if circ_match:
        circ = int(circ_match.group(1))
    else:
        # Se a palavra agrupamento ou agrupar estiver explícita, procura qualquer número
        if "agrupamento" in query_lower or "agrupar" in query_lower:
            num_match = re.search(r"\b(\d+)\b", query_lower)
            if num_match:
                circ = int(num_match.group(1))
                
    if circ is not None and 1 <= circ <= 30:
        return {"num_circuitos": circ}
    return None

def execute(args: dict, context=None) -> str:
    try:
        n = int(args.get("num_circuitos"))
        
        # Tabela 42 da NBR 5410 para agrupamento em feixe (conduto fechado)
        n_faixa = str(n)
        if n == 1:
            fca = 1.00
        elif n == 2:
            fca = 0.80
        elif n == 3:
            fca = 0.70
        elif n == 4:
            fca = 0.65
        elif n == 5:
            fca = 0.60
        elif n == 6:
            fca = 0.57
        elif n == 7:
            fca = 0.54
        elif n == 8:
            fca = 0.52
        elif n == 9:
            fca = 0.50
        elif 10 <= n <= 12:
            fca = 0.45
            n_faixa = "10 a 12"
        elif 13 <= n <= 16:
            fca = 0.40
            n_faixa = "13 a 16"
        elif 17 <= n <= 20:
            fca = 0.35
            n_faixa = "17 a 20"
        else:
            fca = 0.30
            n_faixa = "mais de 20"
            
        # Gera relatório explicativo
        resultado = (
            f"--- RELATÓRIO TÉCNICO DE AGRUPAMENTO (NBR 5410 - TABELA 42) ---\n"
            f"1. Parâmetros de Entrada:\n"
            f"   - Número de circuitos agrupados no mesmo conduto: {n}\n"
            f"2. Fator de Correção de Agrupamento (FCA) Determinado:\n"
            f"   - FCA = {fca:.2f} (Para {n_faixa} circuitos em feixe em conduto fechado)\n"
            f"3. Análise Prática:\n"
            f"   - Com {n} circuitos juntos, a capacidade térmica individual de condução dos cabos é reduzida para {fca * 100:.0f}% do seu valor nominal.\n"
            f"   - Exemplo: Se um cabo suporta 24A sozinho, sob agrupamento de {n} circuitos passará a suportar no máximo {24 * fca:.2f}A.\n"
            f"   - Recomendação de Obra: Evite passar muitos circuitos pelo mesmo eletroduto para não ter que usar cabos muito mais grossos (subir bitola).\n"
        )
        return resultado
    except Exception as e:
        return f"Erro ao calcular fator de agrupamento: {e}"
