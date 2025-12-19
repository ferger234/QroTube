// QroTube JavaScript

// Получение токена из cookie
function getAccessToken() {
    const cookies = document.cookie.split(';');
    for (let cookie of cookies) {
        const [name, value] = cookie.trim().split('=');
        if (name === 'access_token') {
            return decodeURIComponent(value);
        }
    }
    return null;
}

// Проверка аутентификации
function checkAuth() {
    const token = getAccessToken();
    return !!token;
}

// Форматирование даты
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('ru-RU', {
        year: 'numeric',
        month: 'long',
        day: 'numeric'
    });
}

// Форматирование числа просмотров
function formatViews(views) {
    if (views >= 1000000) {
        return (views / 1000000).toFixed(1) + 'M';
    } else if (views >= 1000) {
        return (views / 1000).toFixed(1) + 'K';
    }
    return views.toString();
}

// Загрузка видео на главную страницу
async function loadVideos() {
    try {
        const response = await fetch('/api/videos');
        const videos = await response.json();
        
        const grid = document.getElementById('video-grid');
        grid.innerHTML = '';
        
        videos.forEach(video => {
            const videoCard = document.createElement('div');
            videoCard.className = 'video-card';
            videoCard.onclick = () => window.location.href = `/video/${video.id}`;
            
            videoCard.innerHTML = `
                <div class="video-thumbnail">
                    ${video.preview_filename ? 
                        `<img src="/static/previews/${video.preview_filename}" alt="${video.title}">` :
                        `<div class="play-overlay">
                            <div class="play-icon"></div>
                        </div>`
                    }
                </div>
                <div class="video-info">
                    <h3 class="video-title">${video.title}</h3>
                    <div class="video-meta">
                        <div class="video-author">
                            <div class="author-avatar"></div>
                            <span>${video.author_name}</span>
                        </div>
                        <div class="video-views">${formatViews(video.views)} просмотров</div>
                    </div>
                </div>
            `;
            
            grid.appendChild(videoCard);
        });
    } catch (error) {
        console.error('Ошибка загрузки видео:', error);
    }
}

// Лайк видео
async function likeVideo(videoId, button) {
    const token = getAccessToken();
    if (!token) {
        window.location.href = '/login';
        return;
    }
    
    try {
        const response = await fetch(`/api/video/${videoId}/like`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            }
        });
        
        const result = await response.json();
        
        if (result.action === 'like_added') {
            button.style.background = 'rgba(138, 43, 226, 0.3)';
            button.style.borderColor = 'rgba(138, 43, 226, 0.5)';
        } else {
            button.style.background = 'rgba(255, 255, 255, 0.05)';
            button.style.borderColor = getComputedStyle(document.documentElement).getPropertyValue('--border-color');
        }
        
        button.innerHTML = `
            <svg class="like-icon" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
            </svg>
            Нравится (${result.likes})
        `;
    } catch (error) {
        console.error('Ошибка лайка:', error);
    }
}

// Добавление комментария
async function addComment(videoId) {
    const token = getAccessToken();
    if (!token) {
        window.location.href = '/login';
        return;
    }
    
    const input = document.getElementById('comment-input');
    const text = input.value.trim();
    
    if (!text) return;
    
    try {
        const response = await fetch(`/api/video/${videoId}/comment`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({ text })
        });
        
        if (response.ok) {
            input.value = '';
            loadComments(videoId);
        }
    } catch (error) {
        console.error('Ошибка добавления комментария:', error);
    }
}

// Загрузка комментариев
async function loadComments(videoId) {
    try {
        const response = await fetch(`/api/video/${videoId}/comments`);
        const comments = await response.json();
        
        const commentsList = document.getElementById('comments-list');
        commentsList.innerHTML = '';
        
        comments.forEach(comment => {
            const commentDiv = document.createElement('div');
            commentDiv.className = 'comment';
            
            commentDiv.innerHTML = `
                <div class="comment-header">
                    <img src="${comment.avatar}" alt="${comment.username}" class="author-avatar">
                    <span class="comment-author">${comment.username}</span>
                    <span class="comment-time">${formatDate(comment.created_at)}</span>
                </div>
                <div class="comment-text">${comment.text}</div>
            `;
            
            commentsList.appendChild(commentDiv);
        });
    } catch (error) {
        console.error('Ошибка загрузки комментариев:', error);
    }
}

// Регистрация пользователя
async function registerUser(event) {
    event.preventDefault();
    
    const username = document.getElementById('username').value;
    const password = document.getElementById('password').value;
    
    try {
        const response = await fetch('/api/register', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ username, password })
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert('Регистрация успешна! Теперь вы можете войти.');
            window.location.href = '/login';
        } else {
            alert(data.detail || 'Ошибка регистрации');
        }
    } catch (error) {
        console.error('Ошибка:', error);
    }
}

// Вход пользователя
async function loginUser(event) {
    event.preventDefault();
    
    const username = document.getElementById('username').value;
    const password = document.getElementById('password').value;
    
    try {
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ username, password })
        });
        
        if (response.ok) {
            alert('Вход успешен!');
            window.location.href = '/';
        } else {
            const data = await response.json();
            alert(data.detail || 'Ошибка входа');
        }
    } catch (error) {
        console.error('Ошибка:', error);
    }
}

// Загрузка видео
async function uploadVideo(event) {
    event.preventDefault();
    
    const token = getAccessToken();
    if (!token) {
        window.location.href = '/login';
        return;
    }
    
    const formData = new FormData(event.target);
    
    try {
        const response = await fetch('/api/upload', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`
            },
            body: formData
        });
        
        const data = await response.json();
        
        if (response.ok) {
            alert('Видео успешно загружено!');
            window.location.href = '/';
        } else {
            alert(data.detail || 'Ошибка загрузки');
        }
    } catch (error) {
        console.error('Ошибка:', error);
    }
}

// Загрузка профиля
async function loadProfile() {
    const token = getAccessToken();
    if (!token) {
        window.location.href = '/login';
        return;
    }
    
    try {
        const response = await fetch('/api/profile', {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });
        
        if (response.ok) {
            const user = await response.json();
            
            const profileHeader = document.querySelector('.profile-header');
            if (profileHeader) {
                profileHeader.innerHTML = `
                    <div class="profile-avatar">${user.username.charAt(0).toUpperCase()}</div>
                    <div class="profile-info">
                        <h1>${user.username}</h1>
                        <p>${user.channel_description || 'Описание канала отсутствует'}</p>
                    </div>
                `;
            }
            
            // Загрузка видео пользователя
            loadUserVideos(user.username);
        }
    } catch (error) {
        console.error('Ошибка загрузки профиля:', error);
    }
}

// Загрузка видео пользователя
async function loadUserVideos(username) {
    try {
        const response = await fetch(`/api/user/${username}/videos`);
        const videos = await response.json();
        
        const grid = document.getElementById('video-grid');
        grid.innerHTML = '';
        
        videos.forEach(video => {
            const videoCard = document.createElement('div');
            videoCard.className = 'video-card';
            videoCard.onclick = () => window.location.href = `/video/${video.id}`;
            
            videoCard.innerHTML = `
                <div class="video-thumbnail">
                    ${video.preview_filename ? 
                        `<img src="/static/previews/${video.preview_filename}" alt="${video.title}">` :
                        `<div class="play-overlay">
                            <div class="play-icon"></div>
                        </div>`
                    }
                </div>
                <div class="video-info">
                    <h3 class="video-title">${video.title}</h3>
                    <div class="video-meta">
                        <div class="video-author">
                            <div class="author-avatar"></div>
                            <span>${username}</span>
                        </div>
                        <div class="video-views">${formatViews(video.views)} просмотров</div>
                    </div>
                </div>
            `;
            
            grid.appendChild(videoCard);
        });
    } catch (error) {
        console.error('Ошибка загрузки видео:', error);
    }
}

// Инициализация при загрузке страницы
document.addEventListener('DOMContentLoaded', function() {
    // Проверка аутентификации для защищенных страниц
    const protectedPages = ['/upload', '/profile'];
    const currentPath = window.location.pathname;
    
    if (protectedPages.some(page => currentPath.startsWith(page)) && !checkAuth()) {
        window.location.href = '/login';
        return;
    }
    
    // Загрузка видео на главной странице
    if (currentPath === '/') {
        loadVideos();
    }
    
    // Загрузка профиля
    if (currentPath.startsWith('/profile')) {
        loadProfile();
    }
    
    // Загрузка комментариев на странице видео
    if (currentPath.startsWith('/video/')) {
        const videoId = currentPath.split('/').pop();
        loadComments(videoId);
    }
});