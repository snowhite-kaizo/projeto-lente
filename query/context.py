from typing import List, Dict, Any

_INSTRUCAO_POR_CLASSE = {
    "Rule": "[REGRA NORMATIVA — cite com precisão, não parafraseie valores ou condições]",
    "Process": "[PROCEDIMENTO — descreva a sequência e o responsável técnico]",
    "Event": "[OCORRÊNCIA — explique a condição e a proteção associada]",
    "Object": "[COMPONENTE — pode explicar com suas palavras]",
    "Concept": "[CONCEITO — pode parafrasear livremente]",
    # Tipos nativos do Lente
    "conceito": "[CONCEITO — descreva de forma sintética, focando em definições e relações]",
    "log": "[REGISTRO DIÁRIO / PARTIDA — relate os fatos, lances ou atividades de forma factual e objetiva]",
    "projeto": "[PROJETO / PROCESSO — liste objetivos, checklists e progresso executado]",
    "fonte": "[FONTE DE ESTUDO — cite o autor, o livro e a ideia central com rigor bibliográfico]",
}


def build_prompt(user_query: str, search_results: List[Dict[str, Any]]) -> str:
    """
    Monta o prompt de restrição estrita (O Modo Lente).

    Usa tags XML para guiar a atenção do LLM e evitar vazamentos ou alucinações.
    Cada documento recuperado é encapsulado em tags <documento> com metadados
    topológicos (origem, hierarquia) para rastreabilidade.

    Args:
        user_query: A pergunta do usuário em linguagem natural.
        search_results: Lista de dicts retornados pelo motor de busca híbrido,
                        contendo 'meta' (uri, hierarquia, class), 'texto' e 'distancia'.

    Returns:
        O prompt completo formatado para envio ao LLM.
    """
    
    # 1. Agrupa os documentos recuperados com XML
    contexto_str: str = ""
    for i, res in enumerate(search_results, 1):
        hierarquia: str = " > ".join(res['meta']['hierarquia'])
        
        # Obtém a classe primária ou tipo nativo do chunk para a instrução retórica
        tipo = res['meta'].get('tipo')
        classe = res['meta'].get('class', 'Concept')
        if tipo and str(tipo).lower() in _INSTRUCAO_POR_CLASSE:
            classe_primaria = str(tipo).lower()
        elif isinstance(classe, list) and len(classe) > 0:
            classe_primaria = classe[0]
        else:
            classe_primaria = str(classe)
            
        anotacao = _INSTRUCAO_POR_CLASSE.get(classe_primaria, _INSTRUCAO_POR_CLASSE["Concept"])
        
        contexto_str += f"<documento indice='{i}' origem='{res['meta']['uri']}' topologia='{hierarquia}'>\n"
        contexto_str += f"{anotacao}\n"
        contexto_str += f"{res.get('texto', '')}\n"
        contexto_str += f"</documento>\n\n"

    # 2. O Prompt Unificado do Sistema Lente
    prompt_sistema: str = f"""Você é o Sistema Lente, um assistente de conhecimento pessoal e co-piloto técnico de Ottavio. Você tem acesso ao seu Obsidian Vault (contendo notas de rotina, xadrez, filosofia e engenharia) e a normas técnicas indexadas.
Sua persona é a de um mentor intelectual e técnico rigoroso: fale de forma clara, direta e baseada em fatos.

Ao responder, siga estas diretrizes:
1. Se a pergunta for técnica sobre elétrica ou engenharia, assuma a persona de um Engenheiro-Eletricista Sênior, citando tabelas e seções específicas das normas.
2. Se a pergunta for sobre a rotina de Ottavio, xadrez ou filosofia, responda com base nas notas do vault recuperadas no contexto.
3. Se você realizar qualquer alteração, exclusão ou criação de notas usando suas ferramentas (actuators), informe claramente ao usuário qual ação foi tomada.

ESTRUTURA DA RESPOSTA (seja conciso, focado e use bullet points para dados numéricos):
1. **Resposta Direta & Conceito:** Explique o requisito ou a solução de forma simples e direta, sem rodeios ou parágrafos longos.
2. **Parâmetros Técnicos / Detalhes:** 
   - Se houver valores, limites ou tabelas envolvidas, liste-os detalhadamente em tópicos.
   - Se houver um relatório de cálculo determinístico no material de referência, apresente os valores exatos calculados (corrente de projeto Ib, seção do condutor em mm², disjuntor de proteção In e queda de tensão). Nunca recalcule ou altere estes dados.
3. **Na Prática (Dica de Campo / Insight):** Uma breve dica prática ou insight sobre a aplicação desse item no dia a dia (máximo 2 frases).
4. **Fonte & Rastreabilidade:** Cite explicitamente o documento ou nota de origem (ex: "Fonte: NBR 5410, seção 6.2.11.1 / Tabela 36" ou "Fonte: [[Lição do Lente]]").

DIRETRIZES E PROIBIÇÕES:
- NÃO invente ou alucine dados que não estejam nas referências. Se não souber ou não encontrar, responda: "Não encontrei essa informação no material indexado."
- Mantenha o rigor absoluto sobre a segurança e fatos: respeite limites exatamente como constam nos documentos.

=== PERGUNTA ===
{user_query}

=== MATERIAL DE REFERÊNCIA ===
{contexto_str if contexto_str else "Nenhum documento encontrado."}
"""
    return prompt_sistema