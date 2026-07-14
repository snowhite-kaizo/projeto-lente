import os
import sys
from pathlib import Path
from typing import Optional

# Garante que os módulos raiz sejam encontrados
sys.path.append(str(Path(__file__).resolve().parent.parent))

import config
from search import HyperbolicSearch
from query.context import build_prompt
import ollama
from groq import Groq


class LensChat:
    """
    Interface de conversação do Sistema Lente.
    Orquestra a busca híbrida (Semântica + BM25) e gera respostas
    via Groq API (primário) com fallback automático para Ollama (local).
    """

    def __init__(self, local_model: str = config.LOCAL_MODEL, groq_model: str = config.GROQ_MODEL) -> None:
        self.search_engine: HyperbolicSearch = HyperbolicSearch()
        self.local_model: str = local_model
        self.groq_model: str = groq_model
        
        # Puxa a chave da API das variáveis de ambiente (nunca fixe chaves no código!)
        self.groq_api_key: Optional[str] = os.environ.get("GROQ_API_KEY")
        self.groq_client: Optional[Groq] = None
        
        if self.groq_api_key:
            self.groq_client = Groq(api_key=self.groq_api_key)
            print(f"👁️ Sistema Lente iniciado (Primário: Groq {self.groq_model} | Fallback: Ollama {self.local_model}).")
        else:
            print(f"👁️ Sistema Lente iniciado (Apenas Local: Ollama {self.local_model}). Dica: Defina a variável GROQ_API_KEY para usar a nuvem em altíssima velocidade.")


    def perguntar(self, pergunta_usuario: str) -> None:
        """
        Executa o pipeline completo: busca híbrida → montagem de prompt → geração de resposta.

        Args:
            pergunta_usuario: A dúvida do usuário em linguagem natural.
        """
        print("\n" + "="*50)
        print(f"👤 Usuário: {pergunta_usuario}")
        print("="*50)

        # 1. Recuperação no Manifold Hiperbólico (Motor Híbrido RRF)
        resultados = self.search_engine.search(pergunta_usuario, top_k=5)
        
        if not resultados:
            print("🤖 Lente: O banco hiperbólico está vazio. Impossível ancorar a resposta.")
            return

        # 2. Montagem do Roteiro (Prompt Blindado)
        prompt: str = build_prompt(pergunta_usuario, resultados)
        
        print("🤖 Lente: (Consultando o hiperboloide e formatando a resposta...)\n")
        
        sucesso_nuvem: bool = False
        
        # 3. Tentativa 1: Groq API (Ultra Fast + High IQ)
        if self.groq_client:
            try:
                stream = self.groq_client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt}],
                    model=self.groq_model,
                    stream=True,
                )
                for chunk in stream:
                    # O Groq envia o texto na chave delta.content
                    if chunk.choices[0].delta.content is not None:
                        print(chunk.choices[0].delta.content, end='', flush=True)
                
                print() # Pula linha ao finalizar
                sucesso_nuvem = True
            except Exception as e:
                print(f"\n[!] Falha de comunicação com o Groq: {e}\n[!] Acionando motor local (Ollama) como fallback...\n")
        
        # 4. Tentativa 2: Ollama Local (Fallback Offline)
        if not sucesso_nuvem:
            try:
                stream = ollama.generate(model=self.local_model, prompt=prompt, stream=True)
                for chunk in stream:
                    print(chunk['response'], end='', flush=True)
                print()
            except Exception as e:
                print(f"\n❌ Erro Crítico: O motor Primário (Groq) e o Fallback (Ollama) falharam. Detalhe: {e}")
                return
            
        # 5. Print de auditoria (para vermos no que ele se baseou)
        print("\n" + "-"*50)
        print("📑 FONTES CONSULTADAS:")
        for i, res in enumerate(resultados, 1):
            hierarquia = " > ".join(res['meta']['hierarquia'])
            print(f"  {i}. {res['meta']['uri']} ({hierarquia}) | RRF Score: {res['distancia']:.4f}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
         print('Uso: GROQ_API_KEY="sua_chave" python query/chat.py "sua pergunta aqui"')
         sys.exit(1)
         
    duvida = sys.argv[1]
    chat = LensChat()
    chat.perguntar(duvida)