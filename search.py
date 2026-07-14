import sqlite3
import numpy as np
import torch
import json
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
import config


from manifold.embedder import BertEmbedder
from manifold.hyperbolic import distance, DTYPE

class HyperbolicSearch:
    """
    O Radar do Manifold (Motor Híbrido).
    Funde a inteligência da Geometria de Lorentz (Semântica) com a precisão do BM25 (Lexical)
    usando o algoritmo de Fusão de Ranqueamento Recíproco (RRF).
    """
    def __init__(self, db_path: Optional[str] = None) -> None:
        if db_path is None:
            db_path = config.INDEX_DB
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"Banco de dados não encontrado em {self.db_path}. Rode a ingestão primeiro.")
        
        self.embedder = BertEmbedder()
        self.k_rrf = 60  # Constante padrão da indústria para o RRF
        self._load_plugins()

    def _load_plugins(self) -> None:
        """Carrega dinamicamente todos os plugins de cálculo da pasta 'plugins'."""
        self.plugins = []
        import importlib
        import sys
        
        plugins_dir = Path(__file__).resolve().parent / "plugins"
        if not plugins_dir.exists():
            return
            
        # Garante que a pasta pai e a pasta plugins estão no sys.path
        project_root = Path(__file__).resolve().parent
        if str(project_root) not in sys.path:
            sys.path.append(str(project_root))
            
        for f in plugins_dir.glob("*.py"):
            if f.name == "__init__.py":
                continue
            module_name = f"plugins.{f.stem}"
            try:
                if module_name in sys.modules:
                    importlib.reload(sys.modules[module_name])
                    module = sys.modules[module_name]
                else:
                    module = importlib.import_module(module_name)
                
                if hasattr(module, "match_and_extract") and hasattr(module, "execute"):
                    self.plugins.append(module)
                    print(f"🔌 Plugin carregado dinamicamente: {module_name}")
            except Exception as e:
                print(f"[!] Falha ao carregar plugin {module_name}: {e}")

    def _get_vectors_from_db(self) -> List[Dict[str, Any]]:
        """Recupera apenas os IDs e vetores do banco SQLite para busca semântica."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT id, vetor FROM chunks")
        rows = cursor.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            results.append({
                "id": row[0],
                "vetor_np": np.frombuffer(row[1], dtype=np.float32)
            })
        return results

    def _rank_semantic(self, query_tensor: torch.Tensor, corpus_vectors: List[Dict[str, Any]]) -> Dict[str, int]:
        """Calcula a distância hiperbólica. Menor distância = rank melhor (1)."""
        if not corpus_vectors: 
            return {}
        
        vetores_db = [doc["vetor_np"] for doc in corpus_vectors]
        db_tensor = torch.tensor(np.array(vetores_db), dtype=DTYPE)
        
        distancias = distance(query_tensor, db_tensor).tolist()
        
        # Associa ID com a distância e ordena de forma ascendente
        id_dist = [(corpus_vectors[i]["id"], distancias[i]) for i in range(len(corpus_vectors))]
        id_dist.sort(key=lambda x: x[1])
        
        # Retorna o rank (1-based)
        return {item[0]: rank for rank, item in enumerate(id_dist, 1)}

    def _rank_fts5(self, query_text: str) -> Dict[str, int]:
        """Realiza busca lexical usando o SQLite FTS5 MATCH e retorna ranks (1-based)."""
        clean_query = re.sub(r'[^\w\s]', ' ', query_text).strip()
        if not clean_query:
            return {}
            
        terms = [f"{term}*" for term in clean_query.split() if term]
        if not terms:
            return {}
        fts_query = " OR ".join(terms)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT id, bm25(chunks_fts) as score FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY score ASC",
                (fts_query,)
            )
            rows = cursor.fetchall()
        except sqlite3.OperationalError as e:
            try:
                fts_query_simple = " OR ".join([term for term in clean_query.split() if term])
                cursor.execute(
                    "SELECT id, bm25(chunks_fts) as score FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY score ASC",
                    (fts_query_simple,)
                )
                rows = cursor.fetchall()
            except Exception:
                print(f"[!] Erro no FTS5 MATCH: {e}")
                rows = []
        finally:
            conn.close()
            
        return {row[0]: rank for rank, row in enumerate(rows, 1)}

    def _fuse_rrf(self, rank_sem: Dict[str, int], rank_lex: Dict[str, int]) -> Dict[str, float]:
        """Aplica a equação RRF em ambos os rankings."""
        all_ids = set(rank_sem.keys()) | set(rank_lex.keys())
        rrf_scores = {}
        for doc_id in all_ids:
            r_sem = rank_sem.get(doc_id, 1000)
            r_lex = rank_lex.get(doc_id, 1000)
            score = (1.0 / (self.k_rrf + r_sem)) + (1.0 / (self.k_rrf + r_lex))
            rrf_scores[doc_id] = score
        return rrf_scores

    def _fetch_chunks_by_ids(self, chunk_ids: List[str]) -> List[Dict[str, Any]]:
        """Recupera metadados e texto completo do banco apenas para os IDs selecionados."""
        if not chunk_ids:
            return []
            
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("PRAGMA table_info(chunks)")
        col_names = {row["name"] for row in cursor.fetchall()}
        
        base_cols = ["id", "uri", "vetor", "hierarquia", "tipo"]
        optional_cols = ["class", "classes", "tags", "texto"]
        select_cols = base_cols + [c for c in optional_cols if c in col_names]
        
        placeholders = ", ".join(["?"] * len(chunk_ids))
        cursor.execute(f"SELECT {', '.join(select_cols)} FROM chunks WHERE id IN ({placeholders})", chunk_ids)
        rows = cursor.fetchall()
        conn.close()
        
        has_class = "class" in col_names
        has_classes = "classes" in col_names
        has_tags = "tags" in col_names
        has_texto = "texto" in col_names
        
        results = []
        for row in rows:
            class_val = row["class"] if has_class and row["class"] is not None else "Concept"
            
            if has_classes:
                classes_raw = row["classes"]
                try:
                    classes_val = json.loads(classes_raw) if classes_raw is not None else [class_val]
                except Exception:
                    classes_val = [class_val]
            else:
                classes_val = [class_val]
                
            if has_tags:
                tags_raw = row["tags"]
                try:
                    tags_val = json.loads(tags_raw) if tags_raw is not None else []
                except Exception:
                    tags_val = []
            else:
                tags_val = []
                
            texto_val = row["texto"] if has_texto and row["texto"] is not None else None
            
            doc = {
                "id": row["id"],
                "meta": {
                    "uri": row["uri"],
                    "hierarquia": json.loads(row["hierarquia"]),
                    "tipo": row["tipo"],
                    "class": class_val,
                    "classes": classes_val,
                    "tags": tags_val
                },
                "texto": texto_val or "[Texto não encontrado]"
            }
            
            if not texto_val:
                chunk_path = Path(config.CHUNKS_DIR) / f"{doc['id']}.md"
                if chunk_path.exists():
                    try:
                        with open(chunk_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        match = re.match(r"---\n.*?\n---\n(.*)", content, re.DOTALL)
                        doc["texto"] = match.group(1).strip() if match else content
                    except Exception:
                        pass
            
            results.append(doc)
            
        return results

    def search(self, query_text: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Orquestra as buscas e retorna o Top K unificado."""
        print(f"\n🔍 Analisando semântica e léxico (FTS5) para: '{query_text}'")
        
        corpus_vectors = self._get_vectors_from_db()
        if not corpus_vectors:
            print("⚠️ O banco está vazio.")
            return []
            
        # 1. Pipeline Semântico (Distância Hiperbólica)
        query_vector = self.embedder.encode(query_text)
        query_tensor = torch.tensor(query_vector, dtype=DTYPE).unsqueeze(0)
        rank_semantico = self._rank_semantic(query_tensor, corpus_vectors)
        
        # 2. Pipeline Lexical (SQLite FTS5 MATCH)
        rank_lexical = self._rank_fts5(query_text)
        
        # 3. Fusão RRF
        rrf_scores = self._fuse_rrf(rank_semantico, rank_lexical)
        
        # Ordena decrescente pelo score consolidado
        sorted_ids_scores = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        
        # Threshold adaptativo: descarta chunks com score < 30% do melhor
        if sorted_ids_scores:
            max_score = sorted_ids_scores[0][1]
            threshold = max_score * 0.3
            sorted_ids_scores = [item for item in sorted_ids_scores if item[1] >= threshold]
            
        top_ids_scores = sorted_ids_scores[:top_k * 2]
        top_ids = [item[0] for item in top_ids_scores]
        
        # 4. Busca os chunks selecionados do banco de dados
        top_chunks = self._fetch_chunks_by_ids(top_ids)
        
        scores_map = dict(top_ids_scores)
        resultados = []
        for chunk in top_chunks:
            resultados.append({
                "id": chunk["id"],
                "distancia": scores_map.get(chunk["id"], 0.0),
                "meta": chunk["meta"],
                "texto": chunk["texto"]
            })
            
        resultados = sorted(resultados, key=lambda x: x['distancia'], reverse=True)[:top_k]

        # 5. Interceptador de Cálculo Determinístico Dinâmico (Plugin Registry)
        for plugin in self.plugins:
            try:
                calc_args = plugin.match_and_extract(query_text)
                if calc_args:
                    report = plugin.execute(calc_args)
                    plugin_meta = getattr(plugin, "METADATA", {
                        "id": f"calc_{plugin.__name__.split('.')[-1]}",
                        "uri": f"plugins/{plugin.__name__.split('.')[-1]}.py",
                        "hierarquia": ["Motor de Cálculo Determinístico", "Cálculo Técnico"],
                        "tipo": "rule",
                        "class": "Rule",
                        "classes": ["Rule"],
                        "tags": ["calculo"]
                    })
                    calc_result = {
                        "id": plugin_meta.get("id"),
                        "distancia": 100.0,
                        "meta": plugin_meta,
                        "texto": report
                    }
                    resultados.insert(0, calc_result)
                    print(f"⚡ Motor de cálculo {plugin.__name__} ativado. Relatório de cálculo injetado no contexto.")
            except Exception as e:
                print(f"[!] Falha ao executar plugin de cálculo {plugin.__name__}: {e}")

        return resultados


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print('Uso: python search.py "sua pergunta aqui"')
        sys.exit(1)

    pergunta = sys.argv[1]
    try:
        buscador = HyperbolicSearch()
        top_resultados = buscador.search(pergunta)

        print(f"\n🎯 Top {len(top_resultados)} Resultados (Motor Híbrido RRF):")
        print("-" * 60)
        for i, res in enumerate(top_resultados, 1):
            hierarquia = " > ".join(res['meta']['hierarquia'])
            print(f"[{i}] RRF Score: {res['distancia']:.4f}")
            print(f"    Origem: {res['meta']['uri']}")
            print(f"    Estrutura: {hierarquia}")
            print("-" * 60)
            
    except Exception as e:
        print(f"❌ Erro na busca: {e}")