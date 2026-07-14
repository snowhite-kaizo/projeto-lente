import re
import math
from typing import Optional, Dict, Any

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "dimensionar_eletrodutos",
        "description": "Calcula o diâmetro comercial do eletroduto necessário (PVC rígido/corrugado) com base na bitola nominal do cabo (mm²) e na quantidade de condutores de acordo com a taxa de ocupação máxima da NBR 5410.",
        "parameters": {
            "type": "object",
            "properties": {
                "bitola_cabo": {"type": "number", "description": "Seção transversal nominal do cabo em mm² (ex: 1.5, 2.5, 4.0, 6.0, 10.0)"},
                "qtd_cabos": {"type": "integer", "description": "Número de cabos/condutores a serem passados no mesmo eletroduto (ex: 3 para Fase + Neutro + Terra)"}
            },
            "required": ["bitola_cabo", "qtd_cabos"]
        }
    }
}

METADATA = {
    "id": "calc_dimensionamento_eletrodutos",
    "uri": "plugins/dimensionamento_eletrodutos.py",
    "hierarquia": ["Motor de Cálculo Determinístico", "Dimensionamento de Eletroduto (NBR 5410)"],
    "tipo": "rule",
    "class": "Rule",
    "classes": ["Rule"],
    "tags": ["calculo", "dimensionamento", "eletrica"]
}

# Diâmetros externos médios de cabos de PVC flexíveis/sólidos (750V/1kV) com isolação
CABOS_PVC_DIAMETROS = {
    1.5: 3.0,
    2.5: 3.7,
    4.0: 4.2,
    6.0: 4.8,
    10.0: 6.3,
    16.0: 7.5,
    25.0: 9.5,
    35.0: 10.8,
    50.0: 12.8,
}

# Diâmetros comerciais de eletrodutos PVC rígido/corrugado (classe média NBR 15465)
ELETRODUTOS_PVC = [
    # (Nome Comercial, Nome em Polegadas, Diâmetro Interno em mm, Área Interna em mm²)
    ("20 mm", "1/2\"", 16.2, 206.12),
    ("25 mm", "3/4\"", 20.4, 326.85),
    ("32 mm", "1\"", 26.6, 555.72),
    ("40 mm", "1 1/4\"", 34.0, 907.92),
    ("50 mm", "1 1/2\"", 42.4, 1411.96),
    ("60 mm", "2\"", 52.6, 2173.01),
]

def match_and_extract(query: str) -> Optional[Dict[str, Any]]:
    query_lower = query.lower()
    
    # Palavras-chave de intenção
    palavras_chave = ["eletroduto", "conduite", "conduíte", "conduito"]
    tem_intencao = any(p in query_lower for p in palavras_chave)
    if not tem_intencao:
        return None
        
    # Extrai bitola do cabo (ex: "4mm²", "2.5 mm", "10mm")
    bitola_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:mm|milimetro|milímetro)", query_lower)
    bitola = None
    if bitola_match:
        bitola = float(bitola_match.group(1).replace(",", "."))
        
    # Extrai quantidade de cabos/fios (ex: "3 cabos", "4 fios", "6 condutores")
    qtd_match = re.search(r"(\d+)\s*(?:cabo|fio|condutor|via)", query_lower)
    qtd = None
    if qtd_match:
        qtd = int(qtd_match.group(1))
    else:
        # Se não achar a palavra "cabos/fios", procura por números anteriores à bitola
        # ex: "eletroduto para 3 de 4mm"
        pre_match = re.search(r"(\d+)\s*(?:de|para)\s*(\d+(?:[.,]\d+)?)\s*(?:mm|milimetro|milímetro)", query_lower)
        if pre_match:
            qtd = int(pre_match.group(1))
            bitola = float(pre_match.group(2).replace(",", "."))
            
    # Default se faltar a quantidade de cabos: assume 3 condutores (fase + neutro + terra)
    if bitola is not None:
        if qtd is None:
            qtd = 3
        return {"bitola_cabo": bitola, "qtd_cabos": qtd}
    return None

def execute(args: dict, context=None) -> str:
    try:
        bitola = float(args.get("bitola_cabo"))
        qtd = int(args.get("qtd_cabos"))
        
        # Encontra o diâmetro externo típico do cabo mais próximo da bitola pedida
        if bitola in CABOS_PVC_DIAMETROS:
            de_cabo = CABOS_PVC_DIAMETROS[bitola]
        else:
            chaves = sorted(CABOS_PVC_DIAMETROS.keys())
            if bitola < chaves[0]:
                de_cabo = CABOS_PVC_DIAMETROS[chaves[0]]
            elif bitola > chaves[-1]:
                # Aproximação linear simples
                de_cabo = 12.8 + (bitola - 50.0) * 0.15
            else:
                closest = min(chaves, key=lambda x: abs(x - bitola))
                de_cabo = CABOS_PVC_DIAMETROS[closest]
                
        # Área de seção transversal externa do cabo (incluindo isolação)
        area_cabo = math.pi * (de_cabo ** 2) / 4.0
        area_total_cabos = area_cabo * qtd
        
        # Taxa de ocupação NBR 5410 (item 6.2.1.1.2)
        if qtd == 1:
            taxa_max = 0.53
            taxa_lbl = "53% (1 condutor)"
        elif qtd == 2:
            taxa_max = 0.31
            taxa_lbl = "31% (2 condutores)"
        else:
            taxa_max = 0.40
            taxa_lbl = f"40% ({qtd} ou mais condutores)"
            
        area_conduite_req = area_total_cabos / taxa_max
        
        # Encontra o menor eletroduto que satisfaz a área mínima requerida
        eletroduto_escolhido = None
        for nome, polegada, di, area_int in ELETRODUTOS_PVC:
            if area_int >= area_conduite_req:
                eletroduto_escolhido = (nome, polegada, di, area_int)
                break
                
        if not eletroduto_escolhido:
            return (
                f"Erro: A área requerida para {qtd} cabos de {bitola}mm² "
                f"({area_conduite_req:.2f} mm²) excede o eletroduto comercial máximo de 60mm (2\")."
            )
            
        nome_el, pol_el, di_el, area_el = eletroduto_escolhido
        taxa_real = (area_total_cabos / area_el) * 100.0
        
        resultado = (
            f"--- RELATÓRIO TÉCNICO DE OCUPAÇÃO DE ELETRODUTO (NBR 5410) ---\n"
            f"1. Parâmetros de Entrada:\n"
            f"   - Cabos: {qtd} x {bitola:.1f} mm² (Isolação PVC típica)\n"
            f"   - Diâmetro Externo Estimado por Cabo: {de_cabo:.2f} mm\n"
            f"   - Área Externa Unitária (com isolação): {area_cabo:.2f} mm²\n"
            f"   - Área Total dos Cabos: {area_total_cabos:.2f} mm²\n"
            f"2. Limites da Norma NBR 5410:\n"
            f"   - Taxa de Ocupação Máxima Permitida: {taxa_lbl}\n"
            f"   - Área Interna Mínima Necessária no Eletroduto: {area_conduite_req:.2f} mm²\n"
            f"3. Dimensionamento do Eletroduto Comercial Recomendado:\n"
            f"   - Eletroduto Recomendado: {nome_el} ({pol_el})\n"
            f"   - Diâmetro Interno Útil: {di_el:.1f} mm\n"
            f"   - Área Interna Total do Eletroduto: {area_el:.1f} mm²\n"
            f"   - Taxa de Ocupação Real Calculada: {taxa_real:.2f}% (OK)\n"
            f"4. Recomendações de Obra:\n"
            f"   - Deixe sempre espaço livre para facilitar a passagem (puxada) dos cabos e evitar aquecimento.\n"
            f"   - Use curvas de raio longo e evite mais do que 3 curvas de 90° entre caixas de passagem.\n"
        )
        return resultado
    except Exception as e:
        return f"Erro catastrófico no motor de dimensionamento de eletrodutos: {e}"
