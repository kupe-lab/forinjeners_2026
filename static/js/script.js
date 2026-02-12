const chatBox = document.getElementById('chatBox');
const messageInput = document.getElementById('messageInput');
const sendButton = document.getElementById('sendButton');

function sendMessage() {
    const message = messageInput.value.trim();
    
    if (message) {
        // Сохраняем и отображаем сообщение пользователя
        saveMessage(message, 'user');
        
        // Очищаем поле ввода
        messageInput.value = '';
        
        // Имитируем ответ бота через 1 секунду
        setTimeout(() => {
            const botResponse = 'Спасибо за ваше сообщение! Мы ответим вам в ближайшее время.';
            saveMessage(botResponse, 'bot');
        }, 1000);
    }
}

function saveMessage(text, sender) {
    const messages = JSON.parse(localStorage.getItem('chatMessages')) || [];
    
    messages.push({
        text: text,
        sender: sender,
        timestamp: new Date().toLocaleString()
    });
    
    localStorage.setItem('chatMessages', JSON.stringify(messages));
    
    // Отображаем сообщение
    displayMessage(text, sender, new Date().toLocaleString());
}

function displayMessage(text, sender, timestamp) {
    const messageElement = document.createElement('div');
    messageElement.className = `message ${sender}`;
    
    messageElement.innerHTML = `
        ${text}
        <br>
        <small class="timestamp">${timestamp}</small>
    `;
    
    chatBox.appendChild(messageElement);
    chatBox.scrollTop = chatBox.scrollHeight;
}

function loadMessages() {
    const messages = JSON.parse(localStorage.getItem('chatMessages')) || [];
    
    messages.forEach(msg => {
        displayMessage(msg.text, msg.sender, msg.timestamp);
    });
}

// Обработчики событий
sendButton.addEventListener('click', sendMessage);

messageInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        sendMessage();
    }
});

// Загружаем сохраненные сообщения при загрузке страницы
window.addEventListener('DOMContentLoaded', loadMessages);