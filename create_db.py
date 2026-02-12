# create_db.py
import sqlite3
from datetime import datetime

# Создаём базу данных
conn = sqlite3.connect('reviews.db')
cursor = conn.cursor()

# Создаём таблицу отзывов
cursor.execute('''
CREATE TABLE IF NOT EXISTS review (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT,
    rating INTEGER DEFAULT 5,
    message TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    status TEXT DEFAULT 'approved',
    ip_address TEXT,
    user_agent TEXT
)
''')

# Добавляем демо-отзывы (только если таблица пуста)
cursor.execute('SELECT COUNT(*) FROM review')
if cursor.fetchone()[0] == 0:
    demo_reviews = [
        ('Анна К.', '5', 'Отличный сервис! Проверили мой аккаунт за 10 минут и нашли 3 немаркированных поста.'),
        ('Михаил П.', '5', 'Очень доволен работой. Интерфейс простой, всё понятно даже новичку.'),
        ('Елена С.', '4', 'Хороший сервис, но хотелось бы больше деталей в отчёте.')
    ]
    for name, rating, message in demo_reviews:
        cursor.execute('''
            INSERT INTO review (name, rating, message, created_at)
            VALUES (?, ?, ?, datetime('now', '-1 day'))
        ''', (name, rating, message))
    
    conn.commit()
    print("✅ Добавлено 3 демо-отзыва")

conn.close()
print("✅ База данных создана: reviews.db")
print("📁 Файл находится в папке проекта")