"""
Projeto Lente — Geometria Hiperbólica (Manifold de Lorentz)

Biblioteca de utilidade matemática pura para operações no hiperboloide.
Implementa as primitivas geodésicas do espaço de Lorentz necessárias
para combater oversquashing em pipelines RAG estrito (somente leitura).

Princípio: Geometria mínima. Zero background processes.
"""

import math
import torch

# ─────────────────────────────────────────────────────────────────────────────
# Constantes do Manifold
# ─────────────────────────────────────────────────────────────────────────────
EPSILON: float = 1e-7
DTYPE = torch.float64  # Float64 é estritamente obrigatório para estabilidade em Lorentz


# ─────────────────────────────────────────────────────────────────────────────
# Primitivas de Estabilidade Numérica
# ─────────────────────────────────────────────────────────────────────────────
@torch.no_grad()
def safe_acosh(x: torch.Tensor) -> torch.Tensor:
    """
    Arccosh com expansão de Taylor para evitar gradientes nulos e NaN perto de x=1.

    Nas bordas do cone de luz, torch.acosh colapsa numericamente.
    A expansão sqrt(2δ) é usada como fallback estável quando δ < EPSILON.

    Args:
        x (torch.Tensor): Entrada a ser estabilizada.

    Returns:
        torch.Tensor: Valores mitigados de instabilidade numérica.
    """
    delta: torch.Tensor = x - 1.0
    mask: torch.Tensor = delta < EPSILON
    val_std: torch.Tensor = torch.acosh(x.clamp(min=1.0 + EPSILON))
    val_taylor: torch.Tensor = torch.sqrt((2.0 * delta.clamp(min=0.0) + 1e-15))
    return torch.where(mask, val_taylor, val_std)


# ─────────────────────────────────────────────────────────────────────────────
# Produto Interno de Minkowski
# ─────────────────────────────────────────────────────────────────────────────
@torch.no_grad()
def minkowski_inner(x: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
    """
    Produto interno de Lorentz: <x,y>_L = -x₀y₀ + Σᵢ xᵢyᵢ

    A assinatura (-,+,+,...,+) define a métrica pseudo-riemanniana
    que separa a coordenada temporal das espaciais.

    Args:
        x (torch.Tensor): Ponto de origem Tensor[..., D].
        y (torch.Tensor): Ponto de destino Tensor[..., D].

    Returns:
        torch.Tensor: Produto interno com assinatura de Minkowski.
    """
    x0, x_spatial = x[..., :1], x[..., 1:]
    y0, y_spatial = y[..., :1], y[..., 1:]
    return -x0 * y0 + (x_spatial * y_spatial).sum(dim=-1, keepdim=True)


# ─────────────────────────────────────────────────────────────────────────────
# Projeção no Hiperboloide
# ─────────────────────────────────────────────────────────────────────────────
@torch.no_grad()
def proj(x: torch.Tensor, K: float = 1.0) -> torch.Tensor:
    """
    Projeção canônica no hiperboloide H^n.

    Garante que qualquer vetor obedeça à restrição x₀² - Σxᵢ² = 1/K,
    derivando e corrigindo a coordenada temporal x₀ a partir das
    componentes espaciais.

    Args:
        x (torch.Tensor): Vetor onde [..., 1:] contém as componentes espaciais.
        K (float): Curvatura absoluta do manifold. Default=1.0.

    Returns:
        torch.Tensor: Vetor projetado sobre a folha do hiperboloide.
    """
    x_spatial = x[..., 1:]
    spatial_sq = (x_spatial ** 2).sum(dim=-1, keepdim=True)
    x0 = torch.sqrt((1.0 / K) + spatial_sq).clamp(min=1e-15)
    return torch.cat([x0, x_spatial], dim=-1)


# ─────────────────────────────────────────────────────────────────────────────
# Origem do Manifold
# ─────────────────────────────────────────────────────────────────────────────
@torch.no_grad()
def origin_point(intrinsic_dim: int, K: float = 1.0) -> torch.Tensor:
    """
    Ponto de origem do manifold de Lorentz.

    Retorna o vértice do hiperboloide (1/√K, 0, ..., 0), que serve
    como referência absoluta para cálculos de distância geodésica.

    Args:
        intrinsic_dim (int): Dimensões intrínsecas do espaço de embedding
                             (ex: 128 → vetor resultante de tamanho 129).
        K (float): Curvatura absoluta. Default=1.0.

    Returns:
        torch.Tensor: Vetor origem de dimensão (intrinsic_dim + 1,).
    """
    o = torch.zeros(intrinsic_dim + 1, dtype=DTYPE)
    o[0] = 1.0 / math.sqrt(K)
    return o


# ─────────────────────────────────────────────────────────────────────────────
# Distância Geodésica
# ─────────────────────────────────────────────────────────────────────────────
@torch.no_grad()
def distance(x: torch.Tensor, y: torch.Tensor, K: float = 1.0) -> torch.Tensor:
    """
    Distância geodésica d_L no hiperboloide de Lorentz.

    Calcula a distância intrínseca entre dois pontos via
    d(x,y) = acosh(-K·<x,y>_L) / √K, usando safe_acosh para
    estabilidade numérica nas bordas do cone de luz.

    Args:
        x (torch.Tensor): Ponto(s) de origem.
        y (torch.Tensor): Ponto(s) de destino.
        K (float): Curvatura absoluta. Default=1.0.

    Returns:
        torch.Tensor: Distância(s) geodésica(s) em float64.
    """
    inner = minkowski_inner(x, y).squeeze(-1)
    arg = (-K * inner).clamp(min=1.0 + EPSILON, max=1e5)
    d = safe_acosh(arg) / math.sqrt(K)
    return torch.nan_to_num(d, nan=0.0, posinf=0.0, neginf=0.0)


# ─────────────────────────────────────────────────────────────────────────────
# Centroide Hiperbólico (Fréchet Mean)
# ─────────────────────────────────────────────────────────────────────────────
@torch.no_grad()
def hyperbolic_centroid(points: torch.Tensor, K: float = 1.0) -> torch.Tensor:
    """
    Calcula o centroide hiperbólico (Fréchet Mean aproximada) no modelo de Lorentz.
    
    A média é obtida calculando a média aritmética no espaço ambiente de Minkowski
    e depois projetando o ponto resultante de volta ao hiperboloide de Lorentz.

    Args:
        points (torch.Tensor): Tensor de pontos no formato [N, D] ou [..., N, D].
        K (float): Curvatura absoluta. Default=1.0.

    Returns:
        torch.Tensor: Ponto centroide projetado no hiperboloide.
    """
    mean_point = points.mean(dim=-2)
    return proj(mean_point, K)