/* ==============================================================================
   Projeto Lente — Dashboard Application Logic
   ============================================================================== */

document.addEventListener('DOMContentLoaded', () => {
    // ─── State Management ───
    let activeTab = 'playground';
    let currentResults = [];
    let selectedResultId = null;

    // ─── DOM References ───
    const navButtons = document.querySelectorAll('.nav-btn');
    const tabPanels = document.querySelectorAll('.tab-panel');
    const statusDot = document.getElementById('status-server-dot');
    const statusText = document.getElementById('status-server-text');
    
    // Status Badges (Ingestion Panel)
    const badgeApi = document.getElementById('badge-api');
    const badgeGroq = document.getElementById('badge-groq');
    const badgeDb = document.getElementById('badge-db');

    // Search Refs
    const searchForm = document.getElementById('search-form');
    const searchInput = document.getElementById('search-query');
    const resultsList = document.getElementById('search-results-list');
    const resultsStats = document.getElementById('results-stats');
    const resultsCount = document.getElementById('results-count');
    const resultsTime = document.getElementById('results-time');
    const inspectorContent = document.getElementById('inspector-content');

    // Settings Refs
    const rangeTopK = document.getElementById('setting-top-k');
    const displayTopK = document.getElementById('val-top-k');
    const rangeKRRF = document.getElementById('setting-k-rrf');
    const displayKRRF = document.getElementById('val-k-rrf');
    const rangeTemp = document.getElementById('setting-temp');
    const displayTemp = document.getElementById('val-temp');
    const selectModel = document.getElementById('setting-model');
    const inputVaultPath = document.getElementById('setting-vault-path');
    const btnSaveSettings = document.getElementById('save-settings-btn');

    // Ingest Refs
    const ingestForm = document.getElementById('ingest-form');
    const ingestInput = document.getElementById('ingest-path');
    const btnIngestSubmit = document.getElementById('ingest-submit-btn');
    const logBox = document.getElementById('ingest-log-box');
    const logText = document.getElementById('ingest-log-text');

    // Toast
    const toast = document.getElementById('toast');

    // ─── Navigation/Tab Logic ───
    navButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            const targetTab = btn.getAttribute('data-tab');
            if (targetTab === activeTab) return;

            // Update Nav State
            navButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            // Update Panel Visibility
            tabPanels.forEach(p => p.classList.remove('active'));
            document.getElementById(`panel-${targetTab}`).classList.add('active');

            activeTab = targetTab;
        });
    });

    // ─── Toast System ───
    function showToast(message, duration = 3000) {
        toast.textContent = message;
        toast.classList.add('show');
        setTimeout(() => {
            toast.classList.remove('show');
        }, duration);
    }

    // ─── API Client Helpers ───
    const API_BASE = ''; // Runs relative to current origin (same port)

    async function apiRequest(endpoint, options = {}) {
        try {
            const response = await fetch(`${API_BASE}${endpoint}`, {
                ...options,
                headers: {
                    'Content-Type': 'application/json',
                    ...options.headers
                }
            });
            if (!response.ok) {
                const errData = await response.json().catch(() => ({}));
                throw new Error(errData.error || `Erro ${response.status}: ${response.statusText}`);
            }
            return await response.json();
        } catch (error) {
            console.error(`API Error on ${endpoint}:`, error);
            throw error;
        }
    }

    // ─── Health Checks ───
    async function checkHealth() {
        try {
            const data = await apiRequest('/health');
            
            // Server indicator
            statusDot.className = 'status-dot online';
            statusText.textContent = 'Servidor Online';

            // Ingest Badges
            badgeApi.className = 'indicator-badge online';
            badgeApi.textContent = 'Online';

            if (data.groq === 'connected') {
                badgeGroq.className = 'indicator-badge online';
                badgeGroq.textContent = 'Conectado';
            } else {
                badgeGroq.className = 'indicator-badge';
                badgeGroq.textContent = 'Sem API Key';
            }

            if (data.engine === 'loaded') {
                badgeDb.className = 'indicator-badge online';
                badgeDb.textContent = 'Carregado';
            } else {
                badgeDb.className = 'indicator-badge';
                badgeDb.textContent = 'Sem Banco';
            }
        } catch (error) {
            statusDot.className = 'status-dot offline';
            statusText.textContent = 'Desconectado';

            badgeApi.className = 'indicator-badge';
            badgeApi.textContent = 'Offline';
            badgeGroq.className = 'indicator-badge';
            badgeGroq.textContent = 'Erro';
            badgeDb.className = 'indicator-badge';
            badgeDb.textContent = 'Desconectado';
        }
    }

    // Periodically ping health
    checkHealth();
    setInterval(checkHealth, 8000);

    // ─── Settings Logic ───
    // Synchronize slider displays
    rangeTopK.addEventListener('input', (e) => displayTopK.textContent = e.target.value);
    rangeKRRF.addEventListener('input', (e) => displayKRRF.textContent = e.target.value);
    rangeTemp.addEventListener('input', (e) => displayTemp.textContent = e.target.value);

    async function loadSettings() {
        try {
            const settings = await apiRequest('/v1/settings');
            
            rangeTopK.value = settings.top_k;
            displayTopK.textContent = settings.top_k;

            rangeKRRF.value = settings.k_rrf;
            displayKRRF.textContent = settings.k_rrf;

            rangeTemp.value = settings.temperature;
            displayTemp.textContent = settings.temperature;

            selectModel.value = settings.groq_model;
            inputVaultPath.value = settings.vault_path;
            
            // Sync ingest default path
            if (settings.vault_path) {
                ingestInput.value = settings.vault_path;
            }
        } catch (error) {
            showToast('Erro ao carregar configurações do servidor.');
        }
    }

    loadSettings();

    btnSaveSettings.addEventListener('click', async () => {
        const payload = {
            top_k: parseInt(rangeTopK.value),
            k_rrf: parseInt(rangeKRRF.value),
            temperature: parseFloat(rangeTemp.value),
            groq_model: selectModel.value
        };

        try {
            btnSaveSettings.disabled = true;
            btnSaveSettings.textContent = 'Salvando...';
            await apiRequest('/v1/settings', {
                method: 'POST',
                body: JSON.stringify(payload)
            });
            showToast('Configurações salvas com sucesso!');
        } catch (error) {
            showToast(`Falha ao salvar: ${error.message}`);
        } finally {
            btnSaveSettings.disabled = false;
            btnSaveSettings.textContent = 'Salvar Configurações';
        }
    });

    // ─── RAG Search Logic ───
    searchForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const query = searchInput.value.trim();
        if (!query) return;

        try {
            resultsList.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">⏳</span>
                    <p>Vasculhando o manifold hiperbólico...</p>
                </div>
            `;
            resultsStats.style.display = 'none';

            const startTime = performance.now();
            const data = await apiRequest('/v1/search', {
                method: 'POST',
                body: JSON.stringify({ query: query })
            });
            const duration = Math.round(performance.now() - startTime);

            currentResults = data.results || [];
            renderResults(duration);
        } catch (error) {
            showToast(`Erro na busca: ${error.message}`);
            resultsList.innerHTML = `
                <div class="empty-state" style="border-color: var(--error);">
                    <span class="empty-icon" style="color: var(--error);">⚠️</span>
                    <p>Falha ao concluir busca híbrida: ${error.message}</p>
                </div>
            `;
        }
    });

    function renderResults(elapsedMs) {
        if (currentResults.length === 0) {
            resultsList.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">📂</span>
                    <p>Nenhum resultado relevante encontrado para essa busca.</p>
                </div>
            `;
            resultsStats.style.display = 'none';
            return;
        }

        resultsCount.textContent = currentResults.length;
        resultsTime.textContent = elapsedMs;
        resultsStats.style.display = 'block';

        resultsList.innerHTML = '';
        currentResults.forEach((res, index) => {
            const card = document.createElement('div');
            card.className = `chunk-card ${selectedResultId === res.id ? 'selected' : ''}`;
            card.setAttribute('data-id', res.id);
            
            const badgeClass = res.tipo ? res.tipo.toLowerCase() : 'concept';
            const shortText = res.texto.length > 200 ? res.texto.substring(0, 200) + '...' : res.texto;
            const heading = res.hierarquia && res.hierarquia.length > 0 
                ? res.hierarquia[res.hierarquia.length - 1] 
                : res.uri.split('/').pop().replace('.md', '');

            card.innerHTML = `
                <div class="card-header">
                    <div class="card-title-group">
                        <h4>${index + 1}. ${heading}</h4>
                        <span>${res.uri}</span>
                    </div>
                    <span class="badge ${badgeClass}">${res.tipo || 'Chunk'}</span>
                </div>
                <div class="card-body">${escapeHTML(shortText)}</div>
            `;

            card.addEventListener('click', () => selectCard(res.id));
            resultsList.appendChild(card);
        });

        // Auto select first card if none selected or previously selected not in search
        if (currentResults.length > 0) {
            const exists = currentResults.some(r => r.id === selectedResultId);
            if (!exists) {
                selectCard(currentResults[0].id);
            }
        }
    }

    function selectCard(id) {
        selectedResultId = id;
        
        // Toggle selected class in DOM
        const cards = resultsList.querySelectorAll('.chunk-card');
        cards.forEach(c => {
            if (c.getAttribute('data-id') === id) {
                c.classList.add('selected');
            } else {
                c.classList.remove('selected');
            }
        });

        // Render details
        const res = currentResults.find(r => r.id === id);
        if (!res) return;

        const pathHierarchy = res.hierarquia && res.hierarquia.length > 0 
            ? res.hierarquia.join(' → ') 
            : 'Raiz do Documento';

        inspectorContent.innerHTML = `
            <div class="inspector-details">
                <div class="detail-item">
                    <strong>Hierarquia Técnica</strong>
                    <p>${pathHierarchy}</p>
                </div>
                <div class="detail-item">
                    <strong>Arquivo de Origem</strong>
                    <p>${res.uri}</p>
                </div>
                <div class="detail-item">
                    <strong>Metadados de Rank</strong>
                    <div class="tags-row">
                        <span class="tag-badge">Lorentz Dist: ${res.score.toFixed(4)}</span>
                        <span class="tag-badge">Classe: ${res.classe}</span>
                        <span class="tag-badge">Tipo: ${res.tipo}</span>
                    </div>
                </div>
                <div class="detail-item">
                    <strong>Texto Completo do Chunk</strong>
                    <pre class="code-block">${escapeHTML(res.texto)}</pre>
                </div>
            </div>
        `;
    }

    function escapeHTML(str) {
        return str
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // ─── Ingest Pipeline trigger ───
    ingestForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const path = ingestInput.value.trim();
        if (!path) return;

        try {
            btnIngestSubmit.disabled = true;
            btnIngestSubmit.textContent = 'Processando...';
            logBox.style.display = 'block';
            logText.textContent = '🚀 Iniciando ingestão técnica...\nFatiando PDFs e computando projeção Lorentziana...';

            const result = await apiRequest('/v1/ingest', {
                method: 'POST',
                body: JSON.stringify({ path: path })
            });

            logText.textContent = `✅ Indexação concluída com sucesso!\n\nSaída do Pipeline:\n${result.output}`;
            showToast('Ingestão de dados concluída!');
            checkHealth(); // Refresh server state
        } catch (error) {
            logText.textContent = `❌ Erro no pipeline de indexação:\n\n${error.message}`;
            showToast(`Falha na ingestão: ${error.message}`);
        } finally {
            btnIngestSubmit.disabled = false;
            btnIngestSubmit.textContent = 'Indexar Fonte';
        }
    });
});
