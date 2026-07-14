import sqlite3
import json
import sys
import numpy as np
from pathlib import Path
from typing import List

project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.append(str(project_root))


class ManifoldIndex:
    """
    O repositório topológico.
    Armazena os chunks, a hierarquia da norma e os vetores do BERT semântico
    em SQLite com modo WAL para concorrência segura.
    """

    def __init__(self, db_path: str = None) -> None:
        if db_path is None:
            import config
            self.db_path = Path(config.INDEX_DB)
        else:
            self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Cria uma conexão SQLite com WAL ativo para leitura/escrita concorrente."""
        # Modo WAL (Write-Ahead Logging) garante que o banco não trave
        # durante leituras e escritas concorrentes, essencial para RAG
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        """Inicializa o esquema do banco de dados (idempotente)."""
        with self._get_connection() as conn:
            # Tabela de Documentos (O Catálogo das Lentes)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS docs (
                    id TEXT PRIMARY KEY,
                    nome TEXT NOT NULL,
                    formato TEXT,
                    data_ingestao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Tabela de Chunks (A Memória Topológica)
            # O vetor é salvo como BLOB binário nativo para máxima performance.
            # A hierarquia (Capítulo > Seção > Tabela) é preservada como JSON.
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    uri TEXT NOT NULL,
                    vetor BLOB NOT NULL,
                    hierarquia TEXT NOT NULL,
                    tipo TEXT,
                    class TEXT,
                    classes TEXT,
                    tags TEXT,
                    texto TEXT,
                    FOREIGN KEY(uri) REFERENCES docs(nome)
                )
            """)
            
            # Migração dinâmica do banco caso colunas novas não existam
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(chunks)")
            colunas_existentes = [row[1] for row in cursor.fetchall()]
            if "class" not in colunas_existentes:
                conn.execute("ALTER TABLE chunks ADD COLUMN class TEXT")
            if "classes" not in colunas_existentes:
                conn.execute("ALTER TABLE chunks ADD COLUMN classes TEXT")
            if "tags" not in colunas_existentes:
                conn.execute("ALTER TABLE chunks ADD COLUMN tags TEXT")
            if "texto" not in colunas_existentes:
                conn.execute("ALTER TABLE chunks ADD COLUMN texto TEXT")
                
            # Cria a tabela virtual FTS5
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    id UNINDEXED,
                    texto
                )
            """)
                
            conn.commit()

    def inserir_documento(self, doc_id: str, nome: str, formato: str) -> None:
        """
        Registra um documento pai no catálogo.

        Args:
            doc_id: Identificador único do documento.
            nome: Nome do arquivo de origem.
            formato: Formato do arquivo (ex: 'PDF').
        """
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO docs (id, nome, formato) VALUES (?, ?, ?)",
                (doc_id, nome, formato)
            )
            conn.commit()

    def inserir_chunk(
        self,
        chunk_id: str,
        uri: str,
        vetor: np.ndarray,
        hierarquia: List[str],
        tipo: str,
        classe: str,
        classes: List[str],
        tags: List[str],
        texto: str,
    ) -> None:
        """
        Serializa a matemática e a topologia para armazenamento frio.

        Args:
            chunk_id: Hash determinístico do chunk.
            uri: Nome do documento pai.
            vetor: Vetor hiperbólico (numpy array) de 385 dimensões.
            hierarquia: Lista de strings representando a topologia (ex: ['Pagina 7', 'Tabela 2']).
            tipo: Tipo do chunk ('texto' ou 'tabela').
            classe: Classe primária do chunk (ex: 'Rule').
            classes: Lista completa de classes detectadas (JSON).
            tags: Lista de tags do chunk (JSON).
            texto: Corpo de texto ou tabela do chunk.
        """
        # Convertendo o vetor (numpy array) para bytes puros (BLOB)
        vetor_bytes: bytes = vetor.astype(np.float32).tobytes()
        hierarquia_json: str = json.dumps(hierarquia)
        classes_json: str = json.dumps(classes)
        tags_json: str = json.dumps(tags)
        
        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO chunks (id, uri, vetor, hierarquia, tipo, class, classes, tags, texto) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (chunk_id, uri, vetor_bytes, hierarquia_json, tipo, classe, classes_json, tags_json, texto)
            )
            # Limpa anterior no FTS5 para evitar duplicidades e insere novo
            conn.execute("DELETE FROM chunks_fts WHERE id = ?", (chunk_id,))
            conn.execute(
                "INSERT INTO chunks_fts (id, texto) VALUES (?, ?)",
                (chunk_id, texto)
            )
            conn.commit()


if __name__ == "__main__":
    # Teste de sanidade rápido para garantir que o banco é criado
    db = ManifoldIndex()
    print(f"✅ Banco SQLite inicializado e tabelas estruturadas em: {db.db_path.absolute()}")