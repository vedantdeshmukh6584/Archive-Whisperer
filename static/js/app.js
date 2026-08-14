/**
 * Archive Whisperer - Professional Application JavaScript
 * Handles authentication, file uploads, and chat interactions
 */

'use strict';

// ============================================================================
// Configuration & Constants
// ============================================================================

const config = {
    apiEndpoints: {
        profile: '/get_profile',
        login: '/login',
        signup: '/signup',
        upload: '/upload',
        ask: '/ask',
        logout: '/logout'
    },
    storage: {
        aiEnabled: 'archive_ai_enabled',
        aiModel: 'archive_ai_model',
        aiKey: 'archive_ai_key'
    },
    messages: {
        selectFile: 'Please select at least one file',
        uploadError: 'Failed to upload file(s)',
        connectionError: 'Connection error. Please try again',
        noResponse: 'No response received from server'
    }
};

// ============================================================================
// DOM Elements
// ============================================================================

const dom = {
    // Auth
    authOverlay: () => document.getElementById('auth-overlay'),
    mainApp: () => document.getElementById('main-app'),
    formLogin: () => document.getElementById('form-login'),
    formSignup: () => document.getElementById('form-signup'),
    loginEmail: () => document.getElementById('login-email'),
    loginPassword: () => document.getElementById('login-password'),
    signUser: () => document.getElementById('sign-user'),
    signEmail: () => document.getElementById('sign-email'),
    signPassword: () => document.getElementById('sign-password'),

    // Profile
    profileName: () => document.getElementById('profile-name'),
    dropdownUsername: () => document.getElementById('dropdown-username'),
    dropdownEmail: () => document.getElementById('dropdown-email'),

    // Upload
    fileInput: () => document.getElementById('file-input'),
    fileInfo: () => document.getElementById('file-info'),
    uploadForm: () => document.getElementById('upload-form'),

    // AI Settings
    aiToggle: () => document.getElementById('ai-toggle'),
    aiModel: () => document.getElementById('ai-model-select'),
    aiKey: () => document.getElementById('ai-api-key'),
    aiSettings: () => document.getElementById('ai-settings-group'),
    toggleApiBtn: () => document.getElementById('toggle-api-key'),

    // Chat
    chatForm: () => document.getElementById('chat-form'),
    chatInput: () => document.getElementById('user-question'),
    chatStream: () => document.getElementById('chat-stream')
};

// ============================================================================
// Utility Functions
// ============================================================================

const utils = {
    notify: (message, type = 'info') => {
        console.log(`[${type.toUpperCase()}] ${message}`);
    },

    showAlert: (message, type = 'info') => {
        alert(`${type === 'error' ? '❌' : type === 'success' ? '✓' : 'ℹ'} ${message}`);
    },

    async fetchApi(endpoint, options = {}) {
        try {
            const response = await fetch(endpoint, {
                headers: { 'Content-Type': 'application/json', ...options.headers },
                ...options
            });
            return await response.json();
        } catch (error) {
            utils.notify(`API Error: ${error.message}`, 'error');
            throw error;
        }
    }
};

// ============================================================================
// Authentication Module
// ============================================================================

const auth = {
    async checkState() {
        try {
            const data = await utils.fetchApi(config.apiEndpoints.profile);
            if (data.logged_in) {
                auth.showApp(data.user);
                return true;
            }
        } catch (e) {
            utils.notify('Auth check failed', 'error');
        }
        return false;
    },

    showApp(user) {
        dom.authOverlay()?.style.setAttribute('display', 'none');
        dom.mainApp()?.style.setAttribute('display', 'flex');

        if (user) {
            dom.profileName().innerText = user.username;
            dom.dropdownUsername().innerText = user.username;
            dom.dropdownEmail().innerText = user.email;
        }
    },

    async login(email, password) {
        try {
            const data = await utils.fetchApi(config.apiEndpoints.login, {
                method: 'POST',
                body: JSON.stringify({ email, password })
            });

            if (data.error) {
                utils.showAlert(data.error, 'error');
            } else {
                location.reload();
            }
        } catch (e) {
            utils.showAlert(config.messages.connectionError, 'error');
        }
    },

    async signup(username, email, password) {
        try {
            const data = await utils.fetchApi(config.apiEndpoints.signup, {
                method: 'POST',
                body: JSON.stringify({ username, email, password })
            });

            utils.showAlert(data.message || data.error, data.error ? 'error' : 'success');
            if (!data.error) location.reload();
        } catch (e) {
            utils.showAlert(config.messages.connectionError, 'error');
        }
    }
};

// ============================================================================
// File Upload Module
// ============================================================================

const upload = {
    init() {
        const fileInput = dom.fileInput();
        const uploadForm = dom.uploadForm();

        fileInput?.addEventListener('change', () => upload.updateFileInfo());
        uploadForm?.addEventListener('submit', (e) => {
            e.preventDefault();
            upload.submit();
        });
    },

    updateFileInfo() {
        const fileInput = dom.fileInput();
        const fileInfo = dom.fileInfo();

        if (fileInput?.files?.length > 0) {
            fileInfo.innerText = `${fileInput.files.length} file(s) selected`;
        }
    },

    async submit() {
        const fileInput = dom.fileInput();
        const fileInfo = dom.fileInfo();

        if (!fileInput?.files?.length) {
            utils.showAlert(config.messages.selectFile, 'error');
            return;
        }

        const formData = new FormData();
        for (let file of fileInput.files) {
            formData.append('file', file);
        }

        fileInfo.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Processing...';

        try {
            const response = await fetch(config.apiEndpoints.upload, {
                method: 'POST',
                body: formData
            });
            const data = await response.json();

            fileInfo.innerText = data.message || data.error;
            if (!data.error) {
                fileInput.value = '';
                setTimeout(() => { fileInfo.innerText = ''; }, 3000);
            }
        } catch (e) {
            fileInfo.innerText = config.messages.uploadError;
            utils.notify(e.message, 'error');
        }
    }
};

// ============================================================================
// AI Configuration Module
// ============================================================================

const aiConfig = {
    init() {
        aiConfig.load();

        dom.aiToggle()?.addEventListener('change', () => {
            aiConfig.toggleSettings();
            aiConfig.save();
        });

        dom.aiModel()?.addEventListener('change', () => aiConfig.save());
        dom.aiKey()?.addEventListener('input', () => aiConfig.save());
        dom.toggleApiBtn()?.addEventListener('click', () => aiConfig.toggleKeyVisibility());
    },

    load() {
        const toggle = dom.aiToggle();
        const model = dom.aiModel();
        const key = dom.aiKey();

        const savedToggle = localStorage.getItem(config.storage.aiEnabled);
        const savedModel = localStorage.getItem(config.storage.aiModel);
        const savedKey = localStorage.getItem(config.storage.aiKey);

        if (toggle && savedToggle !== null) {
            toggle.checked = savedToggle === 'true';
        }
        if (model && savedModel) {
            model.value = savedModel;
        }
        if (key && savedKey) {
            key.value = savedKey;
        }

        aiConfig.toggleSettings();
    },

    save() {
        const toggle = dom.aiToggle();
        const model = dom.aiModel();
        const key = dom.aiKey();

        if (toggle) localStorage.setItem(config.storage.aiEnabled, toggle.checked);
        if (model) localStorage.setItem(config.storage.aiModel, model.value);
        if (key) localStorage.setItem(config.storage.aiKey, key.value);
    },

    toggleSettings() {
        const toggle = dom.aiToggle();
        const settings = dom.aiSettings();

        if (settings) {
            settings.style.display = toggle?.checked ? 'block' : 'none';
        }
    },

    toggleKeyVisibility() {
        const keyInput = dom.aiKey();
        const btn = dom.toggleApiBtn();

        if (keyInput) {
            if (keyInput.type === 'password') {
                keyInput.type = 'text';
                btn.innerHTML = '<i class="fa-solid fa-eye-slash"></i>';
            } else {
                keyInput.type = 'password';
                btn.innerHTML = '<i class="fa-solid fa-eye"></i>';
            }
        }
    },

    getSettings() {
        return {
            enabled: dom.aiToggle()?.checked || false,
            model: dom.aiModel()?.value || 'gemini-3.5-flash',
            apiKey: dom.aiKey()?.value?.trim() || ''
        };
    }
};

// ============================================================================
// Chat Module
// ============================================================================

const chat = {
    init() {
        dom.chatForm()?.addEventListener('submit', (e) => {
            e.preventDefault();
            chat.send();
        });
    },

    async send() {
        const input = dom.chatInput();
        const message = input?.value?.trim();

        if (!message) return;

        chat.addMessage('user', message);
        input.value = '';

        const loadingId = chat.addLoadingMessage();

        try {
            const aiSettings = aiConfig.getSettings();
            const response = await fetch(config.apiEndpoints.ask, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    question: message,
                    use_ai: aiSettings.enabled,
                    model: aiSettings.model,
                    api_key: aiSettings.apiKey
                })
            });

            const data = await response.json();
            chat.removeMessage(loadingId);

            const response_text = data.answer || data.error || config.messages.noResponse;
            chat.addMessage('bot', response_text);
        } catch (e) {
            chat.removeMessage(loadingId);
            chat.addMessage('bot', `❌ ${config.messages.connectionError}`);
        }
    },

    addMessage(type, text) {
        const stream = dom.chatStream();
        if (!stream) return;

        const msg = document.createElement('div');
        msg.className = `message ${type}`;

        let html = text;
        if (typeof marked !== 'undefined') {
            html = marked.parse(text);
        } else {
            html = text.replace(/\n/g, '<br>');
        }

        msg.innerHTML = `<div class="message-content">${html}</div>`;
        stream.appendChild(msg);
        stream.scrollTop = stream.scrollHeight;
    },

    addLoadingMessage() {
        const stream = dom.chatStream();
        if (!stream) return null;

        const id = 'loading-' + Date.now();
        const msg = document.createElement('div');
        msg.id = id;
        msg.className = 'message bot';
        msg.innerHTML = `
            <div class="message-content">
                <div class="loading-dots">
                    <span></span><span></span><span></span>
                </div> Analyzing...
            </div>
        `;
        stream.appendChild(msg);
        stream.scrollTop = stream.scrollHeight;
        return id;
    },

    removeMessage(id) {
        if (id) document.getElementById(id)?.remove();
    }
};

// ============================================================================
// Application Initialization
// ============================================================================

const app = {
    async init() {
        utils.notify('Initializing Archive Whisperer...');

        // Setup auth
        dom.formLogin()?.addEventListener('submit', (e) => {
            e.preventDefault();
            auth.login(
                dom.loginEmail()?.value,
                dom.loginPassword()?.value
            );
        });

        dom.formSignup()?.addEventListener('submit', (e) => {
            e.preventDefault();
            auth.signup(
                dom.signUser()?.value,
                dom.signEmail()?.value,
                dom.signPassword()?.value
            );
        });

        // Initialize modules
        upload.init();
        aiConfig.init();
        chat.init();

        // Check authentication state
        await auth.checkState();

        utils.notify('Application ready', 'success');
    }
};

// ============================================================================
// Startup
// ============================================================================

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => app.init());
} else {
    app.init();
}