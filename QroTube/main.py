from fastapi import FastAPI, HTTPException, Depends, File, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from pydantic import BaseModel
from typing import List, Optional
import os
import sqlite3
import bcrypt
import jwt
from datetime import datetime, timedelta
import uuid
import shutil
from pathlib import Path

# Конфигурация
SECRET_KEY = "qrotube_secret_key_change_in_production"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# Создание директорий
os.makedirs("data", exist_ok=True)
os.makedirs("videos", exist_ok=True)
os.makedirs("static/previews", exist_ok=True)

# Инициализация FastAPI
app = FastAPI(title="QroTube API", version="1.0.0")

# Настройка CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Монтирование статических файлов
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/videos", StaticFiles(directory="videos"), name="videos")

# Шаблоны
templates = Jinja2Templates(directory="templates")

# Pydantic модели
class UserCreate(BaseModel):
    username: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str

class VideoCreate(BaseModel):
    title: str
    description: str

class CommentCreate(BaseModel):
    text: str

# Функции работы с базой данных
def init_db():
    """Инициализация базы данных"""
    conn = sqlite3.connect("data/qrotube.db")
    cursor = conn.cursor()
    
    # Таблица пользователей
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            avatar TEXT DEFAULT '/static/previews/default-avatar.png',
            channel_description TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Таблица видео
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            filename TEXT NOT NULL,
            preview_filename TEXT,
            user_id INTEGER,
            views INTEGER DEFAULT 0,
            likes INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)
    
    # Таблица лайков
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            video_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, video_id),
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (video_id) REFERENCES videos (id)
        )
    """)
    
    # Таблица комментариев
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            video_id INTEGER,
            text TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (video_id) REFERENCES videos (id)
        )
    """)
    
    # Таблица просмотров
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS views (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            video_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (video_id) REFERENCES videos (id)
        )
    """)
    
    conn.commit()
    conn.close()

def get_db():
    """Получение соединения с базой данных"""
    conn = sqlite3.connect("data/qrotube.db")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Создание JWT токена"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_token(token: str):
    """Проверка JWT токена"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            return None
        return username
    except jwt.PyJWTError:
        return None

def get_current_user(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Получение текущего пользователя"""
    token = request.cookies.get("access_token")
    if not token:
        return None
    
    username = verify_token(token)
    if not username:
        return None
    
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    return user

# Маршруты для HTML страниц
@app.get("/", response_class=HTMLResponse)
async def index(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Главная страница"""
    cursor = db.cursor()
    cursor.execute("""
        SELECT v.*, u.username as author_name 
        FROM videos v 
        JOIN users u ON v.user_id = u.id 
        ORDER BY v.created_at DESC 
        LIMIT 20
    """)
    videos = cursor.fetchall()
    
    user = get_current_user(request, db)
    return templates.TemplateResponse("index.html", {
        "request": request, 
        "videos": videos,
        "user": user
    })

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Страница входа"""
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    """Страница регистрации"""
    return templates.TemplateResponse("register.html", {"request": request})

@app.get("/upload", response_class=HTMLResponse)
async def upload_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Страница загрузки видео"""
    user = get_current_user(request, db)
    if not user:
        return templates.TemplateResponse("login.html", {"request": request})
    return templates.TemplateResponse("upload.html", {"request": request, "user": user})

@app.get("/video/{video_id}", response_class=HTMLResponse)
async def video_page(request: Request, video_id: int, db: sqlite3.Connection = Depends(get_db)):
    """Страница просмотра видео"""
    cursor = db.cursor()
    cursor.execute("""
        SELECT v.*, u.username as author_name, u.avatar as author_avatar
        FROM videos v 
        JOIN users u ON v.user_id = u.id 
        WHERE v.id = ?
    """, (video_id,))
    video = cursor.fetchone()
    
    if not video:
        raise HTTPException(status_code=404, detail="Видео не найдено")
    
    # Получение комментариев
    cursor.execute("""
        SELECT c.*, u.username, u.avatar
        FROM comments c
        JOIN users u ON c.user_id = u.id
        WHERE c.video_id = ?
        ORDER BY c.created_at DESC
    """, (video_id,))
    comments = cursor.fetchall()
    
    user = get_current_user(request, db)
    return templates.TemplateResponse("video.html", {
        "request": request, 
        "video": video,
        "comments": comments,
        "user": user
    })

@app.get("/profile/{username}", response_class=HTMLResponse)
async def profile_page(request: Request, username: str, db: sqlite3.Connection = Depends(get_db)):
    """Страница профиля пользователя"""
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user_profile = cursor.fetchone()
    
    if not user_profile:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    
    # Получение видео пользователя
    cursor.execute("""
        SELECT v.* 
        FROM videos v 
        WHERE v.user_id = ?
        ORDER BY v.created_at DESC
    """, (user_profile['id'],))
    videos = cursor.fetchall()
    
    current_user = get_current_user(request, db)
    return templates.TemplateResponse("profile.html", {
        "request": request, 
        "user_profile": user_profile,
        "videos": videos,
        "current_user": current_user
    })

# API маршруты
@app.post("/api/register")
async def register(user: UserCreate, db: sqlite3.Connection = Depends(get_db)):
    """Регистрация пользователя"""
    cursor = db.cursor()
    
    # Проверка существования пользователя
    cursor.execute("SELECT * FROM users WHERE username = ?", (user.username,))
    existing_user = cursor.fetchone()
    
    if existing_user:
        raise HTTPException(status_code=400, detail="Пользователь уже существует")
    
    # Хеширование пароля
    password_hash = bcrypt.hashpw(user.password.encode('utf-8'), bcrypt.gensalt())
    
    # Создание пользователя
    cursor.execute(
        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
        (user.username, password_hash)
    )
    db.commit()
    
    return {"message": "Пользователь успешно зарегистрирован"}

@app.post("/api/login")
async def login(response: JSONResponse, user: UserLogin, db: sqlite3.Connection = Depends(get_db)):
    """Вход пользователя"""
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (user.username,))
    db_user = cursor.fetchone()
    
    if not db_user or not bcrypt.checkpw(user.password.encode('utf-8'), db_user['password_hash']):
        raise HTTPException(status_code=401, detail="Неверные учетные данные")
    
    # Создание токена
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": db_user['username']}, expires_delta=access_token_expires
    )
    
    # Установка cookie
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/"
    )
    
    return {"message": "Успешный вход"}

@app.post("/api/logout")
async def logout(response: JSONResponse):
    """Выход пользователя"""
    response.delete_cookie(key="access_token", path="/")
    return {"message": "Успешный выход"}

@app.get("/api/profile")
async def get_profile(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Получение профиля пользователя"""
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Не авторизован")
    
    return {
        "id": user['id'],
        "username": user['username'],
        "avatar": user['avatar'],
        "channel_description": user['channel_description']
    }

@app.post("/api/upload")
async def upload_video(
    request: Request,
    title: str = Form(...),
    description: str = Form(...),
    file: UploadFile = File(...),
    preview: UploadFile = File(None),
    db: sqlite3.Connection = Depends(get_db)
):
    """Загрузка видео"""
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Не авторизован")
    
    # Генерация уникальных имен файлов
    video_filename = f"{uuid.uuid4()}_{file.filename}"
    preview_filename = None
    
    if preview:
        preview_filename = f"{uuid.uuid4()}_{preview.filename}"
        # Сохранение превью
        with open(f"static/previews/{preview_filename}", "wb") as buffer:
            shutil.copyfileobj(preview.file, buffer)
    
    # Сохранение видео
    with open(f"videos/{video_filename}", "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # Сохранение в базу данных
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO videos (title, description, filename, preview_filename, user_id) VALUES (?, ?, ?, ?, ?)",
        (title, description, video_filename, preview_filename, user['id'])
    )
    db.commit()
    
    return {"message": "Видео успешно загружено", "video_id": cursor.lastrowid}

@app.get("/api/videos")
async def get_videos(db: sqlite3.Connection = Depends(get_db)):
    """Получение списка видео"""
    cursor = db.cursor()
    cursor.execute("""
        SELECT v.*, u.username as author_name 
        FROM videos v 
        JOIN users u ON v.user_id = u.id 
        ORDER BY v.created_at DESC
    """)
    videos = cursor.fetchall()
    
    return [
        {
            "id": v['id'],
            "title": v['title'],
            "description": v['description'],
            "filename": v['filename'],
            "preview_filename": v['preview_filename'],
            "author_name": v['author_name'],
            "views": v['views'],
            "likes": v['likes'],
            "created_at": v['created_at']
        }
        for v in videos
    ]

@app.get("/api/video/{video_id}")
async def get_video(video_id: int, db: sqlite3.Connection = Depends(get_db)):
    """Получение видео по ID"""
    cursor = db.cursor()
    cursor.execute("""
        SELECT v.*, u.username as author_name, u.avatar as author_avatar
        FROM videos v 
        JOIN users u ON v.user_id = u.id 
        WHERE v.id = ?
    """, (video_id,))
    video = cursor.fetchone()
    
    if not video:
        raise HTTPException(status_code=404, detail="Видео не найдено")
    
    return {
        "id": video['id'],
        "title": video['title'],
        "description": video['description'],
        "filename": video['filename'],
        "preview_filename": video['preview_filename'],
        "author_name": video['author_name'],
        "author_avatar": video['author_avatar'],
        "views": video['views'],
        "likes": video['likes'],
        "created_at": video['created_at']
    }

@app.post("/api/video/{video_id}/like")
async def like_video(request: Request, video_id: int, db: sqlite3.Connection = Depends(get_db)):
    """Лайк видео"""
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Не авторизован")
    
    cursor = db.cursor()
    
    # Проверка, лайкал ли пользователь уже это видео
    cursor.execute("SELECT * FROM likes WHERE user_id = ? AND video_id = ?", (user['id'], video_id))
    existing_like = cursor.fetchone()
    
    if existing_like:
        # Удаление лайка
        cursor.execute("DELETE FROM likes WHERE user_id = ? AND video_id = ?", (user['id'], video_id))
        cursor.execute("UPDATE videos SET likes = likes - 1 WHERE id = ?", (video_id,))
        action = "like_removed"
    else:
        # Добавление лайка
        cursor.execute("INSERT INTO likes (user_id, video_id) VALUES (?, ?)", (user['id'], video_id))
        cursor.execute("UPDATE videos SET likes = likes + 1 WHERE id = ?", (video_id,))
        action = "like_added"
    
    db.commit()
    
    # Получение обновленного количества лайков
    cursor.execute("SELECT likes FROM videos WHERE id = ?", (video_id,))
    likes = cursor.fetchone()['likes']
    
    return {"action": action, "likes": likes}

@app.post("/api/video/{video_id}/comment")
async def add_comment(request: Request, video_id: int, comment: CommentCreate, db: sqlite3.Connection = Depends(get_db)):
    """Добавление комментария к видео"""
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Не авторизован")
    
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO comments (user_id, video_id, text) VALUES (?, ?, ?)",
        (user['id'], video_id, comment.text)
    )
    db.commit()
    
    return {"message": "Комментарий добавлен"}

@app.get("/api/video/{video_id}/comments")
async def get_comments(video_id: int, db: sqlite3.Connection = Depends(get_db)):
    """Получение комментариев к видео"""
    cursor = db.cursor()
    cursor.execute("""
        SELECT c.*, u.username, u.avatar
        FROM comments c
        JOIN users u ON c.user_id = u.id
        WHERE c.video_id = ?
        ORDER BY c.created_at DESC
    """, (video_id,))
    comments = cursor.fetchall()
    
    return [
        {
            "id": c['id'],
            "text": c['text'],
            "username": c['username'],
            "avatar": c['avatar'],
            "created_at": c['created_at']
        }
        for c in comments
    ]

@app.get("/api/user/{username}/videos")
async def get_user_videos(username: str, db: sqlite3.Connection = Depends(get_db)):
    """Получение видео пользователя"""
    cursor = db.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    
    cursor.execute("""
        SELECT v.* 
        FROM videos v 
        WHERE v.user_id = ?
        ORDER BY v.created_at DESC
    """, (user['id'],))
    videos = cursor.fetchall()
    
    return [
        {
            "id": v['id'],
            "title": v['title'],
            "description": v['description'],
            "filename": v['filename'],
            "preview_filename": v['preview_filename'],
            "views": v['views'],
            "likes": v['likes'],
            "created_at": v['created_at']
        }
        for v in videos
    ]

# Потоковая передача видео
@app.get("/video/{filename}")
async def stream_video(filename: str):
    """Потоковая передача видео"""
    video_path = Path(f"videos/{filename}")
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Видео не найдено")
    
    return FileResponse(
        path=str(video_path),
        media_type='video/mp4',
        filename=filename
    )

# Инициализация базы данных при запуске
init_db()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)