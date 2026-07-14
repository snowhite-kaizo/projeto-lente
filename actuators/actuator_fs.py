import os
import re
import yaml
from pathlib import Path
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple

# Configuração de Log para telemetria tátil
logger = logging.getLogger("ActuatorFS")
logger.setLevel(logging.INFO)
if not logger.handlers:
    ch = logging.StreamHandler()
    ch.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    logger.addHandler(ch)

# ─── ONTOLOGIA IMPLÍCITA (Topologia Pura, Sem Verbos) ───
# Extrator mecânico de wikilinks usando operações nativas de string (ZERO REGEX)
def extract_wikilinks(text: str) -> List[str]:
    """Extrai todos os nomes de nota dentro de [[...]] usando apenas find() e fatiamento."""
    results = []
    start = 0
    while True:
        idx_open = text.find("[[", start)
        if idx_open == -1:
            break
        idx_close = text.find("]]", idx_open + 2)
        if idx_close == -1:
            break
        link_name = text[idx_open + 2:idx_close]
        if link_name:  # Ignora [[]] vazios
            results.append(link_name)
        start = idx_close + 2
    return results


class ActuatorFS:
    def __init__(self, vault_path: str):
        """
        Inicializa as mãos do Ancile apontando para o território (Vault).
        """
        self.vault_path = Path(vault_path).resolve()
        if not self.vault_path.exists():
            self.vault_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"[ACTUATOR] Território criado: {self.vault_path}")

    def find_note(self, filename: str) -> Optional[Path]:
        """Busca recursivamente no vault por uma nota com o nome especificado."""
        # Se for passado um caminho absoluto ou relativo completo, tenta verificar existência direta
        try_path = Path(filename)
        if try_path.is_absolute() and try_path.exists():
            return try_path
        
        direct_path = self.vault_path / filename
        if direct_path.exists() and direct_path.is_file():
            return direct_path
            
        # Garante a extensão .md
        base_name = filename
        if not base_name.endswith(".md"):
            base_name += ".md"
            
        # Varre o vault recursivamente buscando o arquivo
        for path in self.vault_path.rglob("*.md"):
            if path.name.lower() == base_name.lower():
                return path
        return None

    # ═══════════════════════════════════════════════════════════════════
    # MOTOR DE COMPLEXIDADE DE KOLMOGOROV
    # Premiar o Sinal (links topológicos), punir o Ruído (bytes entrópicos)
    # ═══════════════════════════════════════════════════════════════════
    @staticmethod
    def _compute_kolmogorov_physics(content: str, link_count: int, old_physics: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calcula os campos físicos de uma nota via Proporção de Kolmogorov.
        """
        noise = len(content)  # Ruído: tamanho bruto em caracteres
        signal = link_count   # Sinal: conexões topológicas validadas

        # Proporção de Kolmogorov (evita divisão por zero)
        k_ratio = signal / (noise + 1.0)

        raw_charge = signal * k_ratio * 10.0
        vector_charge = round(min(raw_charge, 1.0), 4)

        if k_ratio >= 0.005:
            volatility = round(max(0.05, 0.5 - (k_ratio * 80.0)), 4)
        elif k_ratio >= 0.001:
            volatility = round(0.5 - (k_ratio * 20.0), 4)
        else:
            noise_penalty = min(noise / 20000.0, 1.0)
            volatility = round(min(0.5 + (noise_penalty * 0.5), 1.0), 4)

        volatility = max(0.01, min(volatility, 1.0))

        crystal_boost = min(k_ratio * 200.0, 0.5)
        crystallization_state = round(min((1.0 - volatility) + crystal_boost, 1.0), 4)

        density_raw = old_physics.get('density', 0.1)
        if k_ratio >= 0.005:
            density = round(min(density_raw + 0.3 + crystal_boost, 1.0), 4)
        elif k_ratio >= 0.001:
            density = round(min(density_raw + 0.1, 0.8), 4)
        else:
            density = round(max(density_raw * 0.8, 0.05), 4)

        logger.info(
            f"[KOLMOGOROV] S={signal} links / N={noise} chars "
            f"→ k={k_ratio:.6f} | vc={vector_charge} vol={volatility} "
            f"crys={crystallization_state} den={density}"
        )

        return {
            "vector_charge":        vector_charge,
            "volatility":           volatility,
            "crystallization_state": crystallization_state,
            "density":              density,
            "kolmogorov_ratio":     round(k_ratio, 8),
        }

    @staticmethod
    def _sanitize_connections(content: str) -> str:
        """
        FILTRO DE MEMBRANA (Ontologia Implícita de Amari):
        Varre a seção '## Conexões', extrai APENAS o [[nome_da_nota]] de cada linha,
        e reescreve limpando qualquer verbo, texto ou lixo ao redor.
        """
        marcador = "## Conexões"
        idx = content.find(marcador)
        if idx == -1:
            return content

        pre_conexoes = content[:idx]
        secao_conexoes = content[idx:]

        linhas_secao = secao_conexoes.split("\n")
        linhas_limpas = [linhas_secao[0]]
        links_vistos = set()
        lixo_removido = 0

        for linha in linhas_secao[1:]:
            if linha.strip().startswith("## ") or linha.strip().startswith("# "):
                linhas_limpas.append(linha)
                resto_idx = linhas_secao.index(linha)
                linhas_limpas.extend(linhas_secao[resto_idx + 1:])
                break

            wikilinks = extract_wikilinks(linha)
            if wikilinks:
                for link_name in wikilinks:
                    if link_name not in links_vistos:
                        links_vistos.add(link_name)
                        linhas_limpas.append(f"- [[{link_name}]]")
                linha_limpa_esperada = f"- [[{wikilinks[0]}]]"
                if linha.strip() != linha_limpa_esperada and len(wikilinks) == 1:
                    lixo_removido += 1
            else:
                linhas_limpas.append(linha)

        return pre_conexoes + "\n".join(linhas_limpas)

    def read_note(self, filename: str) -> Optional[str]:
        """Lê o conteúdo completo de uma nota do vault."""
        file_path = self.find_note(filename)
        if not file_path or not file_path.exists():
            logger.warning(f"[ACTUATOR] Nota não encontrada para leitura: {filename}")
            return None
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error(f"[!] Falha ao ler nota {filename}: {e}")
            return None

    def delete_note(self, filename: str) -> bool:
        """Deleta uma nota do vault."""
        file_path = self.find_note(filename)
        if not file_path or not file_path.exists():
            logger.warning(f"[ACTUATOR] Nota não encontrada para deleção: {filename}")
            return False
        try:
            file_path.unlink()
            logger.info(f"[✓] Nota excluída com sucesso: {file_path}")
            return True
        except Exception as e:
            logger.error(f"[!] Falha ao excluir nota {filename}: {e}")
            return False

    def list_notes(self, folder: str = "") -> List[Dict[str, Any]]:
        """Lista todas as notas markdown em um diretório do vault (recursivo)."""
        target_dir = self.vault_path / folder
        if not target_dir.exists() or not target_dir.is_dir():
            logger.warning(f"[ACTUATOR] Diretório não encontrado para listagem: {target_dir}")
            return []
        
        notes = []
        for path in target_dir.rglob("*.md"):
            # Ignora arquivos/diretórios ocultos ou do _Assets
            parts = path.relative_to(self.vault_path).parts
            if any(p.startswith('.') for p in parts) or "_Assets" in parts:
                continue
            
            notes.append({
                "name": path.name,
                "relative_path": str(path.relative_to(self.vault_path)),
                "size_bytes": path.stat().st_size,
                "modified": datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            })
        return notes

    def _get_template_for_path(self, filename: str, folder: str) -> Optional[Path]:
        """Identifica o template Obsidian correspondente ao tipo da nota com base na pasta ou nome do arquivo."""
        templates_dir = self.vault_path / "01_Meta" / "Templates"
        if not templates_dir.exists():
            return None
            
        filename_lower = filename.lower()
        folder_lower = folder.lower()
        
        # 1. Matches baseados no nome do arquivo
        is_date = False
        name_no_ext = filename.rsplit('.', 1)[0] if '.' in filename else filename
        if re.match(r'^\d{4}-\d{2}-\d{2}$', name_no_ext):
            is_date = True
            
        if is_date or "log" in filename_lower:
            t_path = templates_dir / "Template_LMX_Diario.md"
            if t_path.exists():
                return t_path
                
        if filename_lower.startswith("partida"):
            t_path = templates_dir / "Template_Partida.md"
            if t_path.exists():
                return t_path
                
        if "diario" in filename_lower and "obra" in filename_lower:
            t_path = templates_dir / "Template_Diario_Obra.md"
            if t_path.exists():
                return t_path
                
        # 2. Matches baseados no diretório de destino
        if "02_projetos" in folder_lower or "projetos" in folder_lower:
            t_path = templates_dir / "Template_Projeto.md"
            if t_path.exists():
                return t_path
                
        if "lmx_logs" in folder_lower or "logs" in folder_lower:
            t_path = templates_dir / "Template_LMX_Diario.md"
            if t_path.exists():
                return t_path
                
        if "partidas" in folder_lower:
            t_path = templates_dir / "Template_Partida.md"
            if t_path.exists():
                return t_path
                
        if "leituras" in folder_lower or "leitura" in folder_lower:
            t_path = templates_dir / "Template_Leitura.md"
            if t_path.exists():
                return t_path
                
        if "autores" in folder_lower or "autor" in folder_lower:
            t_path = templates_dir / "Template_Autor.md"
            if t_path.exists():
                return t_path
                
        if "obra" in folder_lower:
            t_path = templates_dir / "Template_Diario_Obra.md"
            if t_path.exists():
                return t_path
                
        # Default: Template_Conceito
        t_path = templates_dir / "Template_Conceito.md"
        if t_path.exists():
            return t_path
            
        return None

    def _parse_template(self, template_path: Path, note_title: str, agora_str: str) -> Tuple[Dict[str, Any], str]:
        """Lê o template e retorna o frontmatter alvo e o corpo."""
        try:
            with open(template_path, "r", encoding="utf-8") as f:
                content = f.read()
                
            parts = content.split("---")
            if len(parts) >= 3:
                # Se for estrutura double frontmatter antiga (len >= 5)
                if len(parts) >= 5:
                    fm_str = parts[3].strip()
                    body_str = "---".join(parts[4:]).strip()
                else:
                    # Estrutura single frontmatter padrão de Obsidian
                    fm_str = parts[1].strip()
                    body_str = "---".join(parts[2:]).strip()
                
                # Deduce note type from template filename
                t_name = template_path.name.lower()
                if "conceito" in t_name:
                    note_type = "conceito"
                elif "projeto" in t_name:
                    note_type = "projeto"
                elif "leitura" in t_name or "autor" in t_name:
                    note_type = "fonte"
                elif "log" in t_name or "partida" in t_name or "diario" in t_name:
                    note_type = "log"
                else:
                    note_type = "conceito"
                    
                # Replace placeholders in frontmatter string BEFORE safe_load
                fm_str = fm_str.replace("{{tipo}}", note_type)
                fm_str = fm_str.replace("{{date:YYYY-MM-DD}}", agora_str)
                fm_str = fm_str.replace("{{title}}", note_title)
                
                # Faz o parse seguro do YAML
                try:
                    fm_data = yaml.safe_load(fm_str)
                except Exception as ye:
                    logger.warning(f"Erro ao parsear YAML do frontmatter do template: {ye}")
                    fm_data = {}
                    
                if not isinstance(fm_data, dict):
                    fm_data = {}
                    
                return fm_data, body_str
            else:
                logger.warning(f"Template {template_path.name} não possui estrutura de frontmatter válida.")
                return {}, content
        except Exception as e:
            logger.error(f"Erro ao ler/parsear template {template_path}: {e}")
            return {}, ""

    def _parse_markdown_sections(self, text: str) -> Dict[str, str]:
        """Divide o texto em seções baseadas em títulos markdown (headers)."""
        sections = {}
        current_header = ""
        current_content = []
        
        for line in text.splitlines():
            header_match = re.match(r'^(#{1,6})\s+(.*)$', line)
            if header_match:
                sections[current_header] = "\n".join(current_content).strip()
                current_header = header_match.group(2).strip().lower()
                current_content = []
            else:
                current_content.append(line)
                
        sections[current_header] = "\n".join(current_content).strip()
        return sections

    def _merge_sections(self, template_body: str, agent_content: str, template_type: str, title: str) -> str:
        """Faz a fusão do conteúdo gerado pelo agente na estrutura do template correspondente."""
        agent_sections = self._parse_markdown_sections(agent_content)
        
        def get_agent_section(keys: List[str], default: str = "") -> str:
            for k, v in agent_sections.items():
                for key in keys:
                    if key in k:
                        return v
            if "" in agent_sections and agent_sections[""] and "defini" in "".join(keys):
                return agent_sections[""]
            return default
            
        today = datetime.now().strftime("%Y-%m-%d")
        
        if template_type == "conceito":
            definition = get_agent_section(["defini", "conceito", ""], "")
            if not definition:
                definition = agent_sections.get("", "")
                
            contexto_parts = []
            for k, v in agent_sections.items():
                if any(x in k for x in ["prática", "pratica", "fonte", "rastreabilidade", "contexto"]):
                    contexto_parts.append(v)
            contexto = "\n\n".join(contexto_parts)
            
            calculo = get_agent_section(["parâmetro", "parametro", "cálculo", "calculo", "procedimento", "detalhe"])
            conexoes = get_agent_section(["conex", "link", "relacionad"])
            
            body = f"""# {title}

## Definição
{definition if definition else '> O que é, em no máximo 3 linhas.'}

## Contexto
{contexto if contexto else '> Onde se encaixa? Fonte, NBR, autor, prática.'}

## Cálculo / Procedimento
{calculo if calculo else '> Fórmula, tabela, ou passo-a-passo (se aplicável).'}

## Diagrama
> Esquema, imagem, captura (se aplicável).

![[]]

## Integração
> Links com o resto do vault. Como isso se conecta ao sistema.

### Notas Relacionadas
{conexoes if conexoes else '- [[]]'}

### Circuitos Ativados
> Quais circuitos da consciência essa nota toca?
"""
            return body
            
        elif template_type == "projeto":
            objetivo = get_agent_section(["objetivo", "entrega", "resultado", ""])
            contexto = get_agent_section(["contexto", "por que", "problema"])
            checklist = get_agent_section(["checklist", "tarefa", "todo"])
            recursos = get_agent_section(["recurso", "pdf", "ferramenta", "referência", "referencia"])
            conexoes = get_agent_section(["conex", "link", "relacionad"])
            
            body = f"""# {title}

## Objetivo
{objetivo if objetivo else '> O que este projeto entrega? Qual o resultado concreto?'}

## Contexto
{contexto if contexto else '> Por que isso existe? Qual problema resolve?'}

## Checklist
{checklist if checklist else '- [ ] '}

## Registro de Progresso
### {today}
- Projeto inicializado.

## Recursos
{recursos if recursos else '> Links, PDFs, ferramentas, referências.'}

## Notas Relacionadas
{conexoes if conexoes else '- [[]]'}
"""
            return body
            
        elif template_type == "log":
            if "diario-obra" in title.lower() or "obra" in title.lower() or "obra" in template_body.lower():
                feito = get_agent_section(["feito", "atividade", "progresso", ""])
                tecnicas = get_agent_section(["técnica", "tecnica"])
                conselhos = get_agent_section(["conselho", "pietro"])
                materiais = get_agent_section(["material", "insumo"])
                observacoes = get_agent_section(["observa", "decis"])
                ver_tambem = get_agent_section(["ver", "conex", "link"])
                
                body = f"""# 🏗️ Diário de Obra — {today}

> **Etapa:** 
> **Quem trabalhou:** Ottavio, [[Pietro]]

---

## O que foi feito hoje
{feito if feito else '- '}

---

## Técnicas usadas
{tecnicas if tecnicas else '- '}

---

## Conselhos do Pietro
{conselhos if conselhos else '- '}

---

## Materiais usados
{materiais if materiais else '| Material | Quantidade | Observação |\n|:---------|:-----------|:-----------|\n| — | — | — |'}

---

## Observações e Decisões
{observacoes if observacoes else '- '}

---

## Fotos do Dia
> *(arrastar fotos da obra aqui)*

---

## Ver Também
- [[MOC_Obra|Mapa da Obra]]
- [[Pietro]]
{ver_tambem if ver_tambem else ''}
"""
                return body
                
            elif "partida" in title.lower() or "xadrez" in title.lower() or "partida" in template_body.lower():
                abertura = get_agent_section(["abertura"])
                dados = get_agent_section(["dados", "tabela"])
                momentos = get_agent_section(["momento", "lance"])
                aprendi = get_agent_section(["aprend", "insight", "tátic", "tatic"])
                conexoes = get_agent_section(["conex", "link", "relacionad"])
                
                body = f"""# Partida — {today}

## Abertura
{abertura if abertura else '> Nome da abertura e variante.'}

## Dados
{dados if dados else '| Campo | Valor |\n|---|---|\n| Cor | ⬜ / ⬛ |\n| Resultado | ✅ / ❌ / 🤝 |\n| Plataforma | lichess / chess.com |\n| Link |  |'}

## Momentos Críticos
{momentos if momentos else '1. **Lance X:** \n2. **Lance Y:** '}

## O que aprendi
{aprendi if aprendi else '> Padrão tático, erro estratégico, insight.'}

## Notas Relacionadas
- [[Aberturas Xadrez]]
{conexoes if conexoes else '- [[]]'}
"""
                return body
                
            else:
                l_escrita = get_agent_section(["l —", "escrita", "ram", ""])
                m_silencio = get_agent_section(["m —", "silêncio", "silencio", "receptor"])
                x_foco = get_agent_section(["x —", "foco", "trabalho"])
                insights = get_agent_section(["insight", "semente"])
                
                body = f"""# Log LMX — {today}

## L — Escrita (Esvaziamento de RAM)
{l_escrita if l_escrita else '- '}

## M — Silêncio (Calibração do Receptor)
- **Duração:** 15 min
- **Técnica:** [[Silêncio Ativo (M)|Rotulação / Ganzfeld / Som Ambiente]]
- **Relato:** {m_silencio if m_silencio else ''}

## X — Foco Técnico (Prova de Trabalho)
{x_foco if x_foco else '- **Atividade:** \n- **Prova de Trabalho (Links/Detalhamento):** \n  - '}

## Insights e Sementes para o Vault
{insights if insights else '- '}
"""
                return body
                
        elif template_type == "fonte":
            if "autor" in title.lower() or "autor" in template_body.lower():
                quem = get_agent_section(["quem", "biografia", ""])
                obras = get_agent_section(["obra"])
                ideias = get_agent_section(["ideia", "conceito"])
                uso = get_agent_section(["uso", "papel", "circuito"])
                citacoes = get_agent_section(["cita", "trecho"])
                conexoes = get_agent_section(["conex", "link", "relacionad"])
                
                body = f"""# {title}

## Quem é
{quem if quem else '> Biografia mínima: época, campo, por que importa.'}

## Obras Principais
{obras if obras else '| Obra | Ano | Status |\n|---|---|---|\n|  |  | 📖 / ✅ / 🔜 |'}

## Ideias-Chave
{ideias if ideias else '1. [[]]\n2. [[]]\n3. [[]]'}

## Como Eu Uso
{uso if uso else '> Qual o papel deste autor no meu sistema? Qual circuito ele ativa?'}

## Citações
{citacoes if citacoes else f'> "..."\n> — {title}'}

## Notas Relacionadas
{conexoes if conexoes else '- [[]]'}
"""
                return body
                
            else:
                dados = get_agent_section(["dados", "tabela"])
                porque = get_agent_section(["por que", "esper", "pergunta"])
                capitulos = get_agent_section(["capítulo", "capitulo", "seção", "secao"])
                ideias = get_agent_section(["ideia", "insight"])
                citacoes = get_agent_section(["cita"])
                integro = get_agent_section(["integro", "muda", "circuito"])
                conexoes = get_agent_section(["conex", "link", "relacionad"])
                
                body = f"""# {title}

## Dados
{dados if dados else '| Campo | Valor |\n|---|---|\n| Autor | |\n| Ano | |\n| Status | 📖 lendo / ✅ concluído / 🔜 na fila |\n| Páginas | |'}

## Por que estou lendo
{porque if porque else '> Qual pergunta este livro responde? O que espero extrair?'}

## Notas por Capítulo
{capitulos if capitulos else '| Cap | Título | Nota | Status |\n|---|---|---|---|\n| 1 |  | [[]] | ⬜ |\n| 2 |  | [[]] | ⬜ |'}

## Ideias Centrais
{ideias if ideias else '1. \n2. \n3. '}

## Citações
{citacoes if citacoes else '> "..."\n> — p. XX'}

## Como Integro
{integro if integro else '> O que este livro muda no meu sistema? Qual circuito ativa?'}

## Notas Relacionadas
{conexoes if conexoes else '- [[]]'}
"""
                return body
                
        return f"# {title}\n\n{agent_content}"

    def materialize(self, filename: str, content: str, folder: str = "", physics: dict = None) -> str:
        """
        Materializa uma nota física com Sobrescrita Absoluta do Corpo.
        Se a nota já existir no vault, ela é sobrescrita em sua pasta atual.
        Se não existir, é criada no subdiretório indicado em folder.
        """
        content = content.replace('\ufffd', '')

        import tempfile
        import os

        note_title = filename.rsplit('.', 1)[0] if '.' in filename else filename

        # Verifica se o arquivo já existe no vault (mesmo em outra pasta)
        existing_path = self.find_note(filename)
        if existing_path:
            file_path = existing_path
            target_dir = existing_path.parent
            filename = existing_path.name
            is_update = True
        else:
            target_dir = self.vault_path / folder
            target_dir.mkdir(parents=True, exist_ok=True)
            if not filename.endswith(".md"):
                filename += ".md"
            file_path = target_dir / filename
            is_update = False

        directory = str(target_dir)
        agora_str = datetime.now().strftime("%Y-%m-%d")

        # Sanitize connections first
        content = self._sanitize_connections(content)

        if is_update:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    raw_text = f.read()

                existing_fm = {}
                if raw_text.startswith("---"):
                    parts = raw_text.split("---", 2)
                    if len(parts) >= 3:
                        try:
                            existing_fm = yaml.safe_load(parts[1]) or {}
                        except Exception as ye:
                            logger.warning(f"Erro ao parsear YAML existente: {ye}")

                # Purge old Ancile physics fields
                for old_key in ["density", "volatility", "vector_charge", "crystallization_state", "kolmogorov_ratio", "created_at", "updated_at"]:
                    existing_fm.pop(old_key, None)

                # Ensure vault metadata keys
                if "tipo" not in existing_fm:
                    existing_fm["tipo"] = "conceito"
                if "dominio" not in existing_fm:
                    existing_fm["dominio"] = ""
                if "circuitos" not in existing_fm:
                    existing_fm["circuitos"] = []
                if "maturidade" not in existing_fm:
                    existing_fm["maturidade"] = 0
                if "criado" not in existing_fm:
                    existing_fm["criado"] = agora_str
                if "aliases" not in existing_fm:
                    existing_fm["aliases"] = []
                if "tags" not in existing_fm:
                    existing_fm["tags"] = []

                # Update updated date
                existing_fm["atualizado"] = agora_str

                # Rebuild frontmatter
                yaml_frontmatter = yaml.dump(
                    existing_fm,
                    sort_keys=False,
                    allow_unicode=True,
                    default_flow_style=False
                )
                
                clean_body = content
                if clean_body.strip().startswith("# "):
                    lines = clean_body.splitlines()
                    if lines[0].strip().lower().startswith(f"# {note_title.lower()}"):
                        clean_body = "\n".join(lines[1:]).strip()

                final_content = f"---\n{yaml_frontmatter}---\n\n{clean_body}\n"

            except Exception as e:
                logger.error(f"[!] Falha ao ler YAML da nota antiga: {e}")
                return f"[ERRO] Falha ao ler YAML da nota antiga: {str(e)}"
        else:
            template_path = self._get_template_for_path(filename, folder)
            fm_data = {}
            template_body = ""
            
            if template_path:
                logger.info(f"[ACTUATOR] Usando template: {template_path.name} para {filename}")
                fm_data, template_body = self._parse_template(template_path, note_title, agora_str)
            else:
                logger.warning(f"[ACTUATOR] Nenhum template encontrado para {filename}. Usando defaults de conceito.")
                fm_data = {
                    "tipo": "conceito",
                    "dominio": "",
                    "circuitos": [],
                    "maturidade": 0,
                    "criado": "{{date:YYYY-MM-DD}}",
                    "atualizado": "{{date:YYYY-MM-DD}}",
                    "aliases": [],
                    "tags": []
                }
                template_body = "# {{title}}\n\n## Definição\n\n## Contexto\n\n## Cálculo / Procedimento\n\n## Integração\n### Notas Relacionadas\n- [[]]\n"

            note_type = fm_data.get("tipo", "conceito")
            
            final_fm = {}
            for k, v in fm_data.items():
                if isinstance(v, str):
                    v = v.replace("{{tipo}}", note_type)
                    v = v.replace("{{date:YYYY-MM-DD}}", agora_str)
                final_fm[k] = v
                
            if "tipo" not in final_fm:
                final_fm["tipo"] = note_type
            if "criado" not in final_fm or final_fm["criado"] == "{{date:YYYY-MM-DD}}":
                final_fm["criado"] = agora_str
            if "atualizado" not in final_fm or final_fm["atualizado"] == "{{date:YYYY-MM-DD}}":
                final_fm["atualizado"] = agora_str
            if "aliases" not in final_fm:
                final_fm["aliases"] = []
            if "tags" not in final_fm:
                final_fm["tags"] = []

            template_body = template_body.replace("{{title}}", note_title)
            template_body = template_body.replace("{{date:YYYY-MM-DD}}", agora_str)
            
            merged_body = self._merge_sections(template_body, content, note_type, note_title)
            
            yaml_frontmatter = yaml.dump(
                final_fm,
                sort_keys=False,
                allow_unicode=True,
                default_flow_style=False
            )
            
            final_content = f"---\n{yaml_frontmatter}---\n\n{merged_body}\n"

        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp", text=True)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as tmp_file:
                tmp_file.write(final_content)
            os.replace(tmp_path, str(file_path))
            acao = "Sobrescrita (Corpo Aniquilado)" if is_update else "Materializada (Nova)"
            logger.info(f"[✓] Nota {acao}: {filename}")
            return str(file_path.absolute())
        except Exception as e:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            logger.error(f"[!] Falha na gravação atômica de {filename}: {e}")
            raise e

    def update_thermodynamics(self, filename: str, folder: str = "", new_physics: dict = None) -> bool:
        """
        Atualiza APENAS as propriedades físicas no Frontmatter YAML de uma nota.
        No novo esquema do Vault, atualiza 'atualizado' para a data de hoje.
        """
        import tempfile

        file_path = self.find_note(filename)
        if not file_path:
            file_path = self.vault_path / folder / filename
            if not filename.endswith(".md"):
                file_path = Path(str(file_path) + ".md")

        if not file_path.exists():
            return False

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                raw_text = f.read()

            if not raw_text.startswith("---"):
                return False

            parts = raw_text.split("---\n", 2)
            if len(parts) < 3:
                return False

            yaml_raw = parts[1]
            body_text = parts[2]

            frontmatter = yaml.safe_load(yaml_raw)
            if not isinstance(frontmatter, dict):
                return False

            frontmatter["atualizado"] = datetime.now().strftime("%Y-%m-%d")

            novo_yaml = yaml.dump(
                frontmatter,
                sort_keys=False,
                allow_unicode=True,
                default_flow_style=False
            )
            final_content = f"---\n{novo_yaml}---\n{body_text}"

            directory = os.path.dirname(str(file_path))
            fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp", text=True)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as tmp_file:
                    tmp_file.write(final_content)
                os.replace(tmp_path, str(file_path))
            except Exception as e:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                raise e
            return True
        except Exception as e:
            logger.error(f"[!] Falha na atualização de termodinâmica: {e}")
            return False

    def inject_reverse_connection(self, filename: str, reverse_triple: str) -> bool:
        """
        Abre uma nota e injeta de forma segura uma conexão na seção ## Conexões.
        """
        file_path = self.find_note(filename)
        if not file_path:
            file_path = self.vault_path / filename
            if not filename.endswith(".md"):
                file_path = Path(str(file_path) + ".md")
        
        if not file_path.exists():
            logger.error(f"[ACTUATOR] Tentativa de injetar conexão em nó fantasma: {filename}")
            return False

        wikilinks = extract_wikilinks(reverse_triple.strip())
        if wikilinks:
            reverse_triple = f"- [[{wikilinks[0]}]]"
        else:
            logger.warning(f"[MEMBRANA] Injeção bidirecional bloqueada em '{filename}': sem wikilink na tripla.")
            return False

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                
            if reverse_triple in content:
                return True
                
            if "## Conexões" in content:
                novo_conteudo = content.replace("## Conexões", f"## Conexões\n{reverse_triple}", 1)
            else:
                novo_conteudo = content + f"\n## Conexões\n{reverse_triple}\n"
                
            import tempfile
            directory = os.path.dirname(str(file_path))
            fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp", text=True)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as tmp_file:
                    tmp_file.write(novo_conteudo)
                os.replace(tmp_path, file_path)
            except Exception as e:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                raise e
            logger.info(f"[✓] Conexão reversa injetada: {reverse_triple} -> {filename}")
            return True
        except Exception as e:
            logger.error(f"[!] Falha na injeção de conexão: {e}")
            return False
