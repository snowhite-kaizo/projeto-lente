import math
import re
from typing import Optional, Dict, Any

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "validar_circuito_nbr5410",
        "description": "Valida um circuito elétrico (fase-neutro ou fase-fase) de acordo com a norma NBR 5410. Calcula corrente, fator de correção térmico e de agrupamento, seleciona o disjuntor adequado e garante que a seção transversal do cabo (Método B1, Cobre, PVC) respeita a capacidade de corrente e o limite de queda de tensão (4%).",
        "parameters": {
            "type": "object",
            "properties": {
                "potencia_w": {"type": "number", "description": "Potência do circuito em Watts"},
                "tensao_v": {"type": "number", "description": "Tensão da instalação em Volts (ex: 127, 220)"},
                "comprimento_m": {"type": "number", "description": "Comprimento do circuito em metros (distância até a carga)"},
                "fator_potencia": {"type": "number", "description": "Fator de potência (ex: 0.95 ou 1.0)"},
                "temp_ambiente_c": {"type": "number", "description": "Temperatura ambiente em Celsius (ex: 30, 40)"},
                "num_circuitos_agrupados": {"type": "number", "description": "Número total de circuitos agrupados no mesmo conduíte"}
            },
            "required": ["potencia_w", "tensao_v", "comprimento_m", "fator_potencia", "temp_ambiente_c"]
        }
    }
}

METADATA = {
    "id": "calc_nbr5410",
    "uri": "plugins/nbr5410.py",
    "hierarquia": ["Motor de Cálculo Determinístico", "Dimensionamento de Circuito (NBR 5410)"],
    "tipo": "rule",
    "class": "Rule",
    "classes": ["Rule"],
    "tags": ["calculo", "dimensionamento", "eletrica"]
}

def match_and_extract(query: str) -> Optional[Dict[str, Any]]:
    """Extrai parâmetros numéricos de potência, tensão, comprimento e agrupamento da query do usuário."""
    query_lower = query.lower()
    palavras_chave = ["calcul", "dimension", "bitol", "disjuntor", "cabo", "fio"]
    tem_intencao = any(p in query_lower for p in palavras_chave)
    if not tem_intencao:
        return None
        
    pot_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:k)?w", query_lower)
    pot = None
    if pot_match:
        val = float(pot_match.group(1).replace(",", "."))
        if "kw" in pot_match.group(0):
            val *= 1000
        pot = val
        
    tensao_match = re.search(r"(\d+)\s*v", query_lower)
    tensao = int(tensao_match.group(1)) if tensao_match else None
    
    comp_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:m|metros|metro)", query_lower)
    comp = float(comp_match.group(1).replace(",", ".")) if comp_match else None
    
    fp_match = re.search(r"(?:fp|fator de potencia|fator de potência)(?:\s*[:=]\s*|\s+)(\d+(?:[.,]\d+)?)", query_lower)
    fp = float(fp_match.group(1).replace(",", ".")) if fp_match else 1.0
    
    temp_match = re.search(r"(\d+)\s*(?:°|o)?\s*(?:c|graus)", query_lower)
    temp = float(temp_match.group(1)) if temp_match else 30.0

    agrup_match = re.search(r"(\d+)\s*(?:circuito|cabo|fio)s?\s*(?:agrupado|junto|no mesmo|no condu|no eletroduto)", query_lower)
    if not agrup_match:
        agrup_match = re.search(r"(?:agrupamento de|agrupado em|agrupados em|juntos em|com)\s*(\d+)\s*(?:circuito|cabo|fio)?s?", query_lower)
    
    num_circ = int(agrup_match.group(1)) if agrup_match else 1
    
    if pot is not None and tensao is not None and comp is not None:
        return {
            "potencia_w": pot,
            "tensao_v": tensao,
            "comprimento_m": comp,
            "fator_potencia": fp,
            "temp_ambiente_c": temp,
            "num_circuitos_agrupados": num_circ
        }
    return None

# Tabela simplificada NBR 5410 (Tabela 36) - Método B1 (Eletroduto embutido em alvenaria), Cobre, PVC
TABELA_36_B1_PVC = [
    (1.5, 17.5),
    (2.5, 24.0),
    (4.0, 32.0),
    (6.0, 41.0),
    (10.0, 57.0),
    (16.0, 76.0),
    (25.0, 101.0),
    (35.0, 125.0),
    (50.0, 151.0),
]

# Disjuntores DIN padrão (Curva B ou C)
DISJUNTORES_PADRAO = [10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125]

def fator_correcao_temperatura_pvc(temp_c: float) -> float:
    """Retorna FCT para isolação PVC. Base: 30 graus = 1.0"""
    if temp_c <= 30: return 1.0
    elif temp_c <= 35: return 0.94
    elif temp_c <= 40: return 0.87
    elif temp_c <= 45: return 0.79
    elif temp_c <= 50: return 0.71
    elif temp_c <= 55: return 0.61
    else: return 0.50

def obter_fca_tabela42(n: int) -> float:
    """Retorna o FCA (Fator de Correção de Agrupamento) para condutos fechados (Tabela 42)."""
    if n <= 1: return 1.00
    elif n == 2: return 0.80
    elif n == 3: return 0.70
    elif n == 4: return 0.65
    elif n == 5: return 0.60
    elif n == 6: return 0.57
    elif n == 7: return 0.54
    elif n == 8: return 0.52
    elif n == 9: return 0.50
    elif 10 <= n <= 12: return 0.45
    elif 13 <= n <= 16: return 0.40
    elif 17 <= n <= 20: return 0.35
    else: return 0.30

def execute(args: dict, context=None) -> str:
    """Executa o cálculo determinístico baseado em física e regras NBR 5410 com correções térmicas e de agrupamento."""
    try:
        P = float(args.get("potencia_w"))
        V = float(args.get("tensao_v"))
        L = float(args.get("comprimento_m"))
        FP = float(args.get("fator_potencia", 1.0))
        Temp = float(args.get("temp_ambiente_c", 30.0))
        N_circ = int(args.get("num_circuitos_agrupados", 1))
        
        # Validações básicas
        if V <= 0 or FP <= 0:
            return "Erro: Tensão e Fator de Potência devem ser maiores que zero."
            
        # 1. Corrente de Projeto (Ib)
        Ib = P / (V * FP)
        
        # 2. Fatores de Correção
        fct = fator_correcao_temperatura_pvc(Temp)
        fca = obter_fca_tabela42(N_circ)
        Ib_corrigida = Ib / (fct * fca)
        
        # 3. Escolha inicial da Seção Nominal baseada na Capacidade de Corrente (Iz)
        secao_escolhida = None
        Iz_cabo = None
        
        for secao, Iz in TABELA_36_B1_PVC:
            if Iz >= Ib_corrigida:
                secao_escolhida = secao
                Iz_cabo = Iz
                break
                
        if not secao_escolhida:
            return f"Erro: Corrente corrigida de {Ib_corrigida:.2f}A excede a tabela máxima mapeada (50mm²)."
            
        # 4. Determinação do Disjuntor (In)
        # Regra de coordenação: Ib <= In <= Iz * fct * fca
        disjuntor_escolhido = None
        for In in DISJUNTORES_PADRAO:
            if In >= Ib and In <= (Iz_cabo * fct * fca):
                disjuntor_escolhido = In
                break
                
        # Caso o disjuntor caia num "buraco" onde In > Iz_cabo * fct * fca, aumentamos o cabo
        while not disjuntor_escolhido:
            # Sobe uma bitola
            idx = [s for s, i in TABELA_36_B1_PVC].index(secao_escolhida)
            if idx + 1 < len(TABELA_36_B1_PVC):
                secao_escolhida, Iz_cabo = TABELA_36_B1_PVC[idx + 1]
                for In in DISJUNTORES_PADRAO:
                    if In >= Ib and In <= (Iz_cabo * fct * fca):
                        disjuntor_escolhido = In
                        break
            else:
                return "Erro: Impossível coordenar disjuntor com o condutor máximo mapeado sob estes fatores."
                
        # 5. Verificação de Queda de Tensão
        # Rho (Resistividade do Cobre) a 70°C ~= 0.0211 ohm.mm²/m
        rho_cobre = 0.0211
        queda_percentual = 100.0 # inicia alto
        
        while queda_percentual > 4.0:
            # Fórmula queda de tensão monofásica / bifásica = 2 * rho * L * I / S
            delta_v = (2 * rho_cobre * L * Ib) / secao_escolhida
            queda_percentual = (delta_v / V) * 100.0
            
            if queda_percentual > 4.0:
                # Sobe a bitola para compensar a queda de tensão
                idx = [s for s, i in TABELA_36_B1_PVC].index(secao_escolhida)
                if idx + 1 < len(TABELA_36_B1_PVC):
                    secao_escolhida, Iz_cabo = TABELA_36_B1_PVC[idx + 1]
                else:
                    return f"Erro: Queda de tensão muito alta ({queda_percentual:.1f}%) mesmo com cabo de 50mm²."

        # Relatório Final em String estruturada
        resultado = (
            f"--- RELATÓRIO TÉCNICO DE DIMENSIONAMENTO (NBR 5410) ---\n"
            f"1. Parâmetros de Entrada:\n"
            f"   - Potência: {P:.2f} W | Tensão: {V:.2f} V | Distância: {L:.2f} m\n"
            f"   - Fator de Potência: {FP:.2f} | Temperatura Ambiente: {Temp}°C\n"
            f"   - Circuitos Agrupados no Conduíte: {N_circ} (FCA = {fca:.2f})\n"
            f"2. Corrente Nominal de Projeto (Ib): {Ib:.2f} A\n"
            f"   - Fator de Correção Térmico (FCT): {fct:.2f}\n"
            f"   - Corrente Corrigida de Dimensionamento (Ib / [FCT * FCA]): {Ib_corrigida:.2f} A\n"
            f"3. Dimensionamento do Condutor (Método B1, Cobre, PVC):\n"
            f"   - Seção Transversal Adotada: {secao_escolhida} mm²\n"
            f"   - Capacidade de Condução Nominal (Iz): {Iz_cabo} A\n"
            f"   - Capacidade Corrigida sob Agrupamento (Iz * FCT * FCA): {Iz_cabo * fct * fca:.2f} A\n"
            f"4. Dimensionamento do Disjuntor de Proteção (In):\n"
            f"   - Disjuntor Termomagnético (Curva B/C): {disjuntor_escolhido} A\n"
            f"   - Coordenação (Ib <= In <= Iz_corrigido): {Ib:.2f}A <= {disjuntor_escolhido}A <= {Iz_cabo * fct * fca:.2f}A (OK)\n"
            f"5. Verificação de Queda de Tensão:\n"
            f"   - Queda de Tensão Calculada: {queda_percentual:.2f}%\n"
            f"   - Limite Máximo Permitido: 4.0% (OK)\n"
        )
        return resultado
        
    except Exception as e:
        return f"Erro catastrófico no motor de cálculo: {e}"
