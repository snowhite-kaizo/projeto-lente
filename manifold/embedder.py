import torch
import numpy as np
from sentence_transformers import SentenceTransformer
from manifold.hyperbolic import proj, DTYPE


class BertEmbedder:
    """
    O Tradutor Semântico.
    Converte texto em linguagem natural para coordenadas no espaço Hiperbólico de Lorentz.
    Utiliza o modelo multilingual MiniLM-L12-v2 para gerar embeddings de 384 dimensões,
    que são então projetados no hiperboloide via coordenada temporal x₀.
    """

    def __init__(self, model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2") -> None:
        print(f"🧠 Carregando BERT Local: {model_name}...")
        
        # Mapeia para GPU se existir, senão usa CPU (perfeito para execução local)
        self.device: str = "cuda" if torch.cuda.is_available() else "cpu"
        self.model: SentenceTransformer = SentenceTransformer(model_name, device=self.device)
        
        print(f"⚡ Modelo ancorado na memória ({self.device.upper()}).")

    @torch.no_grad()
    def encode(self, text: str, hierarquia: list = None, K: float = 1.0) -> np.ndarray:
        """
        Vetoriza o texto e projeta no hiperboloide.

        Args:
            text: Texto em linguagem natural para vetorização.
            hierarquia: Lista opcional de strings descrevendo a topologia da árvore documental.
            K: Curvatura absoluta do manifold de Lorentz. Default=1.0.

        Returns:
            Vetor numpy de 385 dimensões (384 espaciais + 1 temporal)
            projetado na folha do hiperboloide H^n.
        """
        # 1. Gera o embedding plano original do BERT (D = 384)
        euclidean_emb: np.ndarray = self.model.encode(text, convert_to_numpy=True)
        
        # 2. Se houver hierarquia, integra as coordenadas de árvore hiperbólica de forma determinística
        if hierarquia:
            import hashlib
            D = euclidean_emb.shape[0]
            v_hier = np.zeros(D, dtype=np.float64)
            alpha = 0.15  # Força do deslocamento topológico
            gamma = 0.6   # Fator de decaimento radial por profundidade
            for j, level in enumerate(hierarquia):
                h_hash = int(hashlib.sha256(level.encode('utf-8')).hexdigest(), 16) % (2**32)
                rng = np.random.default_rng(h_hash)
                direction = rng.standard_normal(D)
                norm = np.linalg.norm(direction)
                if norm > 0:
                    direction = direction / norm
                v_hier += alpha * (gamma ** j) * direction
            euclidean_emb = euclidean_emb + v_hier

        # 3. Prepara para a Geometria de Lorentz (Adiciona a coordenada x0 temporal)
        spatial_tensor: torch.Tensor = torch.tensor(euclidean_emb, dtype=DTYPE, device=self.device)
        time_coord: torch.Tensor = torch.zeros(1, dtype=DTYPE, device=self.device)
        
        # Concatena: [0.0, x_1, x_2, ..., x_384]
        raw_lorentz: torch.Tensor = torch.cat([time_coord, spatial_tensor], dim=0)
        
        # 4. Projeção Hiperbólica
        # A função proj calcula e ajusta o x0 estritamente para que o vetor 
        # obedeça à curvatura K do hiperboloide.
        hyperbolic_tensor: torch.Tensor = proj(raw_lorentz, K=K)
        
        return hyperbolic_tensor.cpu().numpy()


if __name__ == "__main__":
    # Teste de sanidade do pipeline de vetorização
    embedder = BertEmbedder()
    teste_str = "Tabela 36: Capacidade de condução de corrente para cabos de cobre."
    
    vetor = embedder.encode(teste_str)
    print("\n✅ Sucesso!")
    print(f"Tamanho do Vetor: {vetor.shape[0]} dimensões (384 espaciais + 1 hiperbólica)")
    print(f"Coordenada Raiz (x0): {vetor[0]:.4f}")