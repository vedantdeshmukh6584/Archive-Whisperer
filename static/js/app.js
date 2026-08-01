document.addEventListener('DOMContentLoaded', () => {
    const uploadBtn = document.getElementById('uploadBtn');
    const fileInput = document.getElementById('fileInput');
    const statusAlert = document.getElementById('statusAlert');
    const sendBtn = document.getElementById('sendBtn');
    const userInput = document.getElementById('userInput');
    const chatBox = document.getElementById('chatBox');

    // 1. File Upload Handler
    uploadBtn.addEventListener('click', async () => {
        const file = fileInput.files[0];
        if (!file) {
            showAlert('Please select a file first!', 'alert-danger');
            return;
        }

        const formData = new FormData();
        formData.append('file', file);

        showAlert('Processing document... Please wait.', 'alert-info');
        uploadBtn.disabled = true;

        try {
            const response = await fetch('/upload', {
                method: 'POST',
                body: formData
            });
            const data = await response.json();

            if (response.ok) {
                showAlert(data.message, 'alert-success');
            } else {
                showAlert(data.error || 'Upload failed', 'alert-danger');
            }
        } catch (error) {
            showAlert('Error connecting to server.', 'alert-danger');
        } finally {
            uploadBtn.disabled = false;
        }
    });

    // 2. Question Ask Handler
    sendBtn.addEventListener('click', sendMessage);
    userInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendMessage();
    });

    async function sendMessage() {
        const query = userInput.value.trim();
        if (!query) return;

        // Append User Message to UI
        appendMessage(query, 'user');
        userInput.value = '';

        // Typing dynamic loader
        const botLoadingId = appendMessage('Typing...', 'bot-loading');

        try {
            const response = await fetch('/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: query })
            });
            const data = await response.json();

            document.getElementById(botLoadingId).remove();

            if (response.ok) {
                appendMessage(data.answer, 'bot');
            } else {
                appendMessage(data.error || 'Something went wrong.', 'bot');
            }
        } catch (error) {
            document.getElementById(botLoadingId).remove();
            appendMessage('Failed to reach backend server.', 'bot');
        }
    }

    // Helper functions
    function showAlert(msg, className) {
        statusAlert.className = `mt-4 alert ${className} btn-sm py-2`;
        statusAlert.innerText = msg;
        statusAlert.classList.remove('d-none');
    }

    function appendMessage(text, sender) {
        const msgId = 'msg-' + Date.now();
        const wrapper = document.createElement('div');
        wrapper.id = msgId;
        wrapper.className = `d-flex align-items-start mb-3 ${sender === 'user' ? 'msg-user' : 'msg-bot'}`;

        wrapper.innerHTML = `
            <div class="message-content max-w-75">
                ${text}
            </div>
        `;
        chatBox.appendChild(wrapper);
        chatBox.scrollTop = chatBox.scrollHeight;
        return msgId;
    }
});