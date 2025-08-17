// AnalyLit V1.3.1 - Application JavaScript Finale Optimisée
// CORRECTION: Affichage correct du texte de la discussion.

const API_BASE_URL = '/api';
const WEBSOCKET_PATH = '/api/socket.io';

// État global de l'application
const appState = {
  currentProject: null,
  projects: [],
  socket: null,
  projectToDelete: null,
};

// ======== FONCTION UPDATEHEALTHDISPLAY (Déplacée en premier) ========
function updateHealthDisplay(health) {
  console.log('📊 Mise à jour affichage santé:', health);
  
  const healthContainer = document.getElementById('systemHealth');
                          
  if (!healthContainer) {
    console.warn('⚠️ Conteneur de santé système non trouvé');
    return;
  }
  
  const statusClass = health.status === 'healthy' ? 'status--ok' : 
                      health.status === 'error' ? 'status--error' : 'status--warning';
  
  const statusText = health.status === 'healthy' ? 'Opérationnel' :
                     health.status === 'error' ? 'En erreur' : 'Dégradé';
  
  healthContainer.innerHTML = `
    <div class="health-card ${statusClass}">
      <h4>État du Système: ${statusText}</h4>
      <p>
        DB: ${health.components?.database || 'N/A'} | 
        Redis: ${health.components?.redis || 'N/A'} | 
        Ollama: ${health.components?.ollama || 'N/A'}
      </p>
      <small>Dernière vérification: ${new Date(health.timestamp).toLocaleTimeString()}</small>
    </div>
  `;
}


// ======== FONCTION FETCHAPI CORRIGÉE ========
async function fetchAPI(endpoint, options = {}) {
  try {
    const url = `${API_BASE_URL}${endpoint}`;
    const defaultOptions = {
      headers: {
        'Content-Type': 'application/json',
      },
    };
    
    const config = { ...defaultOptions, ...options };
    console.log(`🌐 Appel API: ${url}`);
    
    const response = await fetch(url, config);
    
    if (!response.ok) {
      throw new Error(`API Error: ${response.status} ${response.statusText}`);
    }
    
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      const data = await response.json();
      console.log(`✅ Réponse API reçue:`, data);
      return data;
    }
    
    const textData = await response.text();
    console.log(`✅ Réponse texte reçue:`, textData);
    return textData;
    
  } catch (error) {
    console.error('❌ fetchAPI Error:', error);
    
    if (error.name === 'TypeError' && error.message.includes('Failed to fetch')) {
      showToast('Connexion au serveur impossible. Vérifiez votre réseau.', 'error');
    } else if (error.message.includes('502')) {
      showToast('Service temporairement indisponible (502 Bad Gateway)', 'error');
    } else if (error.message.includes('404')) {
      showToast('Ressource non trouvée (404)', 'error');
    } else {
      showToast('Erreur de connexion à l\'API', 'error');
    }
    
    throw error;
  }
}

// ======== INITIALISATION DE L'APPLICATION ========
document.addEventListener('DOMContentLoaded', initializeApplication);

async function initializeApplication() {
    console.log('🚀 Démarrage de l\'application...');
    showLoadingOverlay(true, 'Initialisation...');
    setupEventHandlers();
    await initializeWebSocket();
    await loadProjects();
    await checkSystemHealth();
    await loadOllamaModels();
    showLoadingOverlay(false);
    console.log('✅ Application initialisée.');
}

function setupEventHandlers() {
    document.querySelectorAll('.nav-item').forEach(link => link.addEventListener('click', handleNavigation));
    document.querySelectorAll('[data-modal]').forEach(trigger => trigger.addEventListener('click', e => openModal(e.currentTarget.dataset.modal)));
    document.querySelectorAll('[data-close-modal]').forEach(closer => closer.addEventListener('click', e => closeModal(e.currentTarget.closest('.modal').id)));
    document.getElementById('newProjectForm').addEventListener('submit', handleNewProject);
    document.getElementById('confirmDeleteBtn').addEventListener('click', handleConfirmDelete);
    document.getElementById('runPipelineBtn').addEventListener('click', handleRunPipeline);
    document.getElementById('generateDiscussionBtn').addEventListener('click', handleGenerateDiscussion);
    
    let exportBtn = document.getElementById('exportCsvBtn');
    if (!exportBtn) {
        const actionsContainer = document.querySelector('#resultsSection .section-actions');
        if (actionsContainer) {
            actionsContainer.innerHTML = `<button id="exportCsvBtn" class="btn btn--secondary" disabled>Exporter CSV</button>`;
            exportBtn = document.getElementById('exportCsvBtn');
            if (exportBtn) {
                exportBtn.addEventListener('click', handleExportCsv);
            }
        }
    } else {
        exportBtn.addEventListener('click', handleExportCsv);
    }
}

// ======== GESTION DES MODÈLES IA ========
async function loadOllamaModels() {
    console.log('🤖 Chargement des modèles IA...');
    try {
        const data = await fetchAPI('/ollama/models');
        const select = document.getElementById('modelSelect');
        select.innerHTML = ''; 

        if (data.available && data.models.length > 0) {
            data.models.forEach(modelName => {
                const option = document.createElement('option');
                option.value = modelName;
                option.textContent = modelName;
                if (modelName === data.recommended) {
                    option.selected = true;
                }
                select.appendChild(option);
            });
            showToast(`${data.models.length} modèles IA chargés.`, 'success');
        } else {
            select.innerHTML = '<option value="">Aucun modèle disponible</option>';
            showToast('Aucun modèle IA trouvé sur le serveur Ollama.', 'warning');
        }
    } catch (error) {
        console.error('❌ Erreur chargement des modèles IA:', error);
        showToast('Impossible de charger les modèles IA.', 'error');
        const select = document.getElementById('modelSelect');
        select.innerHTML = '<option value="">Erreur de chargement</option>';
    }
}


// ======== NAVIGATION ET AFFICHAGE ========
function handleNavigation(e) {
    switchSection(e.currentTarget.dataset.section);
}

function switchSection(sectionName) {
    document.querySelectorAll('.nav-item').forEach(item => item.classList.toggle('nav-item--active', item.dataset.section === sectionName));
    document.querySelectorAll('.content-section').forEach(section => section.classList.toggle('content-section--active', section.id === `${sectionName}Section`));

    const exportBtn = document.getElementById('exportCsvBtn');
    if (sectionName === 'results' || sectionName === 'analysis') {
        if (!appState.currentProject) {
            showToast('Veuillez d\'abord sélectionner un projet.', 'warning');
            switchSection('projects');
            if(exportBtn) exportBtn.disabled = true;
        } else {
            if(exportBtn) exportBtn.disabled = false;
            if(sectionName === 'results') loadProjectResults();
        }
    } else {
        if(exportBtn) exportBtn.disabled = true;
    }
}

// ======== GESTION DES PROJETS ========
async function loadProjects() {
  console.log('📁 Chargement des projets...');
  try {
    const projects = await fetchAPI('/projects');
    appState.projects = projects;
    renderProjectsList(projects);
    updateProjectStats(projects);
  } catch (error) {
    console.error('❌ Erreur chargement projets:', error);
    showToast('Impossible de charger les projets.', 'error');
  }
}

function renderProjectsList(projects) {
    const container = document.getElementById('projectsList');
    if (!projects || projects.length === 0) {
        container.innerHTML = `<div class="card"><p class="text-center">Aucun projet. Créez-en un pour commencer.</p></div>`;
        return;
    }
    container.innerHTML = projects.map(p => `
        <div class="project-card ${appState.currentProject?.id === p.id ? 'project-card--active' : ''}" data-project-id="${p.id}">
            <div class="project-header">
                <h3 class="project-title">${escapeHtml(p.name)}</h3>
                <span class="status status--${p.status || 'pending'}">${p.status || 'pending'}</span>
            </div>
            <p class="project-description">${escapeHtml(p.description) || 'Aucune description.'}</p>
            <div class="project-footer">
                <small>Modifié le: ${new Date(p.updated_at).toLocaleDateString()}</small>
                <div class="project-actions">
                    <button class="btn btn--secondary btn--sm" onclick="selectProject('${p.id}')" ${appState.currentProject?.id === p.id ? 'disabled' : ''}>Sélectionner</button>
                    <button class="btn btn--danger btn--sm" onclick="deleteProject('${p.id}', '${escapeHtml(p.name)}')">Supprimer</button>
                </div>
            </div>
        </div>
    `).join('');
}

function updateProjectStats(projects) {
    const container = document.getElementById('projectsStats');
    const stats = {
        total: projects.length,
        completed: projects.filter(p => p.status === 'complete' || p.status === 'completed').length,
        running: projects.filter(p => p.status === 'running').length,
    };
    container.innerHTML = `
        <div class="stat-card"><div class="stat-number">${stats.total}</div><div class="stat-label">Projets</div></div>
        <div class="stat-card"><div class="stat-number">${stats.completed}</div><div class="stat-label">Terminés</div></div>
        <div class="stat-card"><div class="stat-number">${stats.running}</div><div class="stat-label">En cours</div></div>
    `;
}

function selectProject(projectId) {
    appState.currentProject = appState.projects.find(p => p.id === projectId);
    document.getElementById('currentProjectName').textContent = appState.currentProject.name;
    document.getElementById('currentProjectDisplay').style.display = 'block';
    renderProjectsList(appState.projects);
    showToast(`Projet "${appState.currentProject.name}" sélectionné.`, 'success');
    switchSection('extraction');
}

function deleteProject(projectId, projectName) {
    appState.projectToDelete = { id: projectId, name: projectName };
    document.getElementById('deleteProjectName').textContent = projectName;
    openModal('deleteProjectModal');
}

async function handleConfirmDelete() {
    const { id, name } = appState.projectToDelete;
    await fetchAPI(`/projects/${id}`, { method: 'DELETE' });
    showToast(`Projet "${name}" supprimé.`, 'success');
    if (appState.currentProject?.id === id) {
        appState.currentProject = null;
        document.getElementById('currentProjectDisplay').style.display = 'none';
    }
    closeModal('deleteProjectModal');
    loadProjects();
}

async function handleNewProject(e) {
    e.preventDefault();
    const name = document.getElementById('projectName').value;
    const description = document.getElementById('projectDescription').value;
    await fetchAPI('/projects', { method: 'POST', body: JSON.stringify({ name, description }) });
    showToast('Projet créé avec succès.', 'success');
    closeModal('newProjectModal');
    loadProjects();
    e.target.reset();
}

// ======== PIPELINE ET RÉSULTATS ========
async function handleRunPipeline() {
    if (!appState.currentProject) return;
    const pmids = document.getElementById('pmidsInput').value;
    const model = document.getElementById('modelSelect').value;
    if (!model) {
        showToast('Veuillez sélectionner un modèle IA.', 'error');
        return;
    }
    await fetchAPI(`/projects/${appState.currentProject.id}/run`, { method: 'POST', body: JSON.stringify({ pmids, model }) });
    showToast('Analyse lancée...', 'info');
    switchSection('results');
}

async function loadProjectResults() {
    if (!appState.currentProject) return;
    const data = await fetchAPI(`/projects/${appState.currentProject.id}/results`);
    renderResults(data.extractions);
}

function renderResults(extractions) {
    const container = document.getElementById('resultsContainer');
    if (!extractions || extractions.length === 0) {
        container.innerHTML = `<div class="card"><p class="text-center">Aucun résultat pour ce projet. Lancez une analyse.</p></div>`;
        return;
    }
    const tableBody = extractions.map(e => {
        let data = {};
        try { data = JSON.parse(e.extraction_data || '{}'); } catch (err) {}
        return `
            <tr>
                <td>${e.pmid}</td>
                <td class="title-cell">${escapeHtml(e.title)}</td>
                <td>${escapeHtml(data.study_type || 'N/A')}</td>
                <td><span class="status status--complete">${(e.validation_score * 100).toFixed(0)}%</span></td>
            </tr>
        `;
    }).join('');
    container.innerHTML = `<div class="card"><table class="data-table"><thead><tr><th>PMID</th><th>Titre</th><th>Type d'étude</th><th>Score</th></tr></thead><tbody>${tableBody}</tbody></table></div>`;
}

// ======== GESTION ASYNCHRONE DE LA DISCUSSION (CORRIGÉ) ========
async function handleGenerateDiscussion() {
    if (!appState.currentProject) {
        showToast('Veuillez sélectionner un projet.', 'warning');
        return;
    }
    
    showLoadingOverlay(true, 'Lancement de la génération...');
    const discussionContainer = document.getElementById('discussionContainer');
    discussionContainer.innerHTML = ''; // Nettoyer l'ancien résultat

    try {
        const response = await fetchAPI(`/projects/${appState.currentProject.id}/discussion-draft`, { method: 'POST' });
        
        if (response.status === 'queued' && response.job_id) {
            showToast('Tâche de génération lancée. Veuillez patienter...', 'info');
            showLoadingOverlay(true, 'Génération en cours...');
            pollJobResult(response.job_id);
        } else {
            throw new Error('Réponse invalide du serveur pour le lancement de la tâche.');
        }
    } catch (error) {
        showToast('Erreur lors du lancement de la génération.', 'error');
        showLoadingOverlay(false);
    }
}

async function pollJobResult(jobId, interval = 5000, maxAttempts = 120) {
    let attempts = 0;
    
    const checkStatus = async () => {
        if (attempts >= maxAttempts) {
            showToast('La génération de la discussion prend plus de temps que prévu.', 'warning');
            showLoadingOverlay(false);
            return;
        }
        
        attempts++;
        try {
            const result = await fetchAPI(`/jobs/${jobId}/result`);
            
            if (result.status === 'finished') {
                const discussionContainer = document.getElementById('discussionContainer');
                
                // --- CORRECTION ---
                const discussionResult = result.draft; // C'est l'objet retourné par la tâche
                const discussionText = discussionResult.draft || 'Aucun texte généré.';
                const sourcesCount = discussionResult.sources_count;
                const sourcesText = sourcesCount ? `${sourcesCount} sources utilisées.` : '';
                // --- FIN CORRECTION ---

                discussionContainer.innerHTML = `
                    <div class="discussion-draft">
                        <h4>Brouillon de Discussion</h4>
                        <p>${escapeHtml(discussionText).replace(/\n/g, '<br>')}</p>
                        <small>${sourcesText}</small>
                    </div>`;
                showToast('Génération de la discussion terminée !', 'success');
                showLoadingOverlay(false);
            } else if (result.status === 'failed') {
                showToast(`Erreur de génération: ${result.error}`, 'error');
                showLoadingOverlay(false);
            } else {
                // Continue polling
                setTimeout(checkStatus, interval);
            }
        } catch (error) {
            showToast('Erreur lors de la vérification du statut de la tâche.', 'error');
            showLoadingOverlay(false);
        }
    };
    
    setTimeout(checkStatus, interval);
}


async function handleExportCsv() {
    if (!appState.currentProject) return;
    showToast('Préparation du fichier CSV...', 'info');
    try {
        const response = await fetch(`${API_BASE_URL}/projects/${appState.currentProject.id}/export`);
        if (!response.ok) throw new Error('Erreur réseau');
        
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `export_${appState.currentProject.name.replace(/\s/g, '_')}.csv`;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        a.remove();
    } catch (error) {
        showToast(`Erreur lors de l'export: ${error.message}`, 'error');
    }
}


// ======== WEBSOCKETS ET SANTÉ SYSTÈME ========
async function checkSystemHealth() {
  try {
    const health = await fetchAPI('/health');
    updateHealthDisplay(health);
  } catch (error) {
    const errorHealth = {
      status: 'error',
      components: { database: 'error', redis: 'error', ollama: 'error' },
      timestamp: new Date().toISOString()
    };
    updateHealthDisplay(errorHealth);
  }
}

async function initializeWebSocket() {
  return new Promise((resolve) => {
    if (typeof io === 'undefined') {
        const script = document.createElement('script');
        script.src = 'https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.7.2/socket.io.js';
        script.onload = () => { connectWebSocket(); resolve(); };
        script.onerror = () => { console.warn('WebSockets désactivés'); resolve(); };
        document.head.appendChild(script);
    } else {
        connectWebSocket();
        resolve();
    }
  });
}

function connectWebSocket() {
  try {
    appState.socket = io({ path: WEBSOCKET_PATH, transports: ['websocket', 'polling'] });
    appState.socket.on('connect', () => console.log('✅ WebSocket connecté'));
    appState.socket.on('pipeline_update', data => updatePipelineStatus(data));
  } catch (error) {
    console.warn('❌ Erreur connexion WebSocket:', error);
  }
}

function updatePipelineStatus(data) {
    showToast(`Projet ${data.project_id}: ${data.step} (${data.progress}%)`, 'info');
    const projectCard = document.querySelector(`.project-card[data-project-id="${data.project_id}"]`);
    if (projectCard) {
        const statusSpan = projectCard.querySelector('.status');
        statusSpan.className = `status status--${data.status}`;
        statusSpan.textContent = `${data.status} (${data.progress}%)`;
    }
}

// ======== UTILITAIRES ========
function showLoadingOverlay(show, message = 'Chargement...') {
    const overlay = document.getElementById('loadingOverlay');
    if (overlay) {
        overlay.style.display = show ? 'flex' : 'none';
        if (overlay.querySelector('.loading-text')) {
            overlay.querySelector('.loading-text').textContent = message;
        }
    }
}

function showToast(message, type = 'info', duration = 4000) {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast toast-${type} toast-show`;
    toast.innerHTML = `<span>${message}</span><button onclick="this.parentElement.remove()">×</button>`;
    container.appendChild(toast);
    setTimeout(() => {
        toast.classList.remove('toast-show');
        setTimeout(() => toast.remove(), 500);
    }, duration);
}

function openModal(modalId) { 
    const modal = document.getElementById(modalId);
    if (modal) modal.style.display = 'flex'; 
}

function closeModal(modalId) { 
    const modal = document.getElementById(modalId);
    if (modal) modal.style.display = 'none'; 
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Rendre les fonctions accessibles globalement pour les `onclick`
window.selectProject = selectProject;
window.deleteProject = deleteProject;
