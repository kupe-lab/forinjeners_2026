from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import os
from werkzeug.utils import secure_filename
from ml_checker import checker
import pytesseract
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-12345'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///reviews.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024  # 32 МБ

# Создаем папки если их нет
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

# Модель отзыва
class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100))
    rating = db.Column(db.Integer, default=5)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='approved')
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.Text)

# Модель сообщения чата
class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_type = db.Column(db.String(20), nullable=False)
    sender_name = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)
    user_role = db.Column(db.String(50))

    def to_dict(self):
        return {
            'id': self.id,
            'sender_type': self.sender_type,
            'sender_name': self.sender_name,
            'message': self.message,
            'timestamp': self.timestamp.strftime('%H:%M %d.%m.%Y'),
            'is_read': self.is_read,
            'user_role': self.user_role
        }

# Модель для хранения информации о проверенных видео
class VideoCheck(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    filepath = db.Column(db.String(500), nullable=False)
    file_size = db.Column(db.Integer, default=0)
    has_marking = db.Column(db.Boolean, default=False)
    confidence = db.Column(db.Float, default=0.0)
    risk_level = db.Column(db.String(20), default='medium')
    recommendation = db.Column(db.Text)
    found_markers = db.Column(db.Text)
    ad_indicators = db.Column(db.Text)
    video_duration = db.Column(db.Float, default=0.0)
    fps = db.Column(db.Float, default=0.0)
    frame_count = db.Column(db.Integer, default=0)
    analyzed_frames = db.Column(db.Integer, default=0)
    user_name = db.Column(db.String(100))
    user_email = db.Column(db.String(100))
    user_ip = db.Column(db.String(45))
    user_agent = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='completed')

    def to_dict(self):
        return {
            'id': self.id,
            'filename': self.filename,
            'filepath': self.filepath,
            'file_size': self.file_size,
            'has_marking': self.has_marking,
            'confidence': self.confidence,
            'risk_level': self.risk_level,
            'recommendation': self.recommendation,
            'found_markers': self.found_markers,
            'ad_indicators': self.ad_indicators,
            'video_duration': self.video_duration,
            'fps': self.fps,
            'frame_count': self.frame_count,
            'analyzed_frames': self.analyzed_frames,
            'user_name': self.user_name,
            'user_email': self.user_email,
            'user_ip': self.user_ip,
            'created_at': self.created_at.strftime('%d.%m.%Y %H:%M'),
            'status': self.status
        }

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/grovrka')
def grovrka():
    return render_template('grovrka.html')

@app.route('/check_video', methods=['POST'])
def check_video():
    if 'video' not in request.files:
        return jsonify({'error': 'Нет файла в запросе'}), 400
    
    file = request.files['video']
    
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if file and allowed_video(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        file_size = os.path.getsize(filepath)
        
        file.seek(0)
        video_bytes = file.read()
        
        try:
            result = checker.analyze_video(video_bytes, filepath)
            
            video_check = VideoCheck(
                filename=filename,
                filepath=f'uploads/{filename}',
                file_size=file_size,
                has_marking=result['has_marking'],
                confidence=result['confidence'],
                risk_level=result['risk_level'],
                recommendation=result['recommendation'],
                found_markers=str(result.get('found_markers', [])),
                ad_indicators=str(result.get('ad_indicators', [])),
                video_duration=result.get('video_duration', 0),
                fps=result.get('fps', 0),
                frame_count=result.get('frame_count', 0),
                analyzed_frames=result.get('analyzed_frames', 0),
                user_ip=request.remote_addr,
                user_agent=request.user_agent.string,
                status='completed'
            )
            db.session.add(video_check)
            db.session.commit()
            
            response = {
                'success': True,
                'filename': filename,
                'has_marking': result['has_marking'],
                'confidence': result['confidence'],
                'risk_level': result['risk_level'],
                'recommendation': result['recommendation'],
                'found_markers': result.get('found_markers', []),
                'ad_indicators': result.get('ad_indicators', []),
                'video_info': {
                    'duration': round(result['video_duration'], 1),
                    'fps': round(result['fps'], 1),
                    'frame_count': result['frame_count'],
                    'analyzed_frames': result.get('analyzed_frames', 0),
                    'file_size_mb': round(file_size / (1024 * 1024), 2)
                },
                'video_url': url_for('static', filename=f'uploads/{filename}'),
                'check_id': video_check.id
            }
            
            return jsonify(response)
            
        except Exception as e:
            video_check = VideoCheck(
                filename=filename,
                filepath=f'uploads/{filename}',
                file_size=file_size,
                user_ip=request.remote_addr,
                user_agent=request.user_agent.string,
                recommendation=f'Ошибка при анализе: {str(e)}',
                status='error'
            )
            db.session.add(video_check)
            db.session.commit()
            
            return jsonify({'error': f'Ошибка при анализе видео: {str(e)}'}), 500
    
    return jsonify({'error': 'Недопустимый формат файла. Разрешены: mp4, mov, avi, mkv, webm'}), 400

def allowed_video(filename):
    ALLOWED_EXTENSIONS = {'mp4', 'mov', 'avi', 'mkv', 'webm'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/jj')
def help_page():
    return render_template('jj.html')

@app.route('/kontakti')
def contacts():
    return render_template('kontakti.html')

@app.route('/otz', methods=['GET', 'POST'])
def reviews():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        rating = request.form.get('rating', type=int)
        message = request.form.get('message')
        
        if not name or not message or not rating:
            flash('Пожалуйста, заполните все обязательные поля!')
            return redirect(url_for('reviews'))
        
        review = Review(
            name=name, 
            email=email, 
            rating=rating, 
            message=message,
            ip_address=request.remote_addr, 
            user_agent=request.user_agent.string
        )
        db.session.add(review)
        db.session.commit()
        flash('✅ Отзыв успешно отправлен!')
        return redirect(url_for('reviews_page'))
    
    return render_template('otz.html')

@app.route('/otzw')
def reviews_page():
    reviews = Review.query.filter_by(status='approved').order_by(Review.created_at.desc()).all()
    return render_template('otzw.html', reviews=reviews)

# ===== МАРШРУТЫ ЧАТА =====

@app.route('/chat/send', methods=['POST'])
def send_chat_message():
    data = request.get_json()
    
    if not data or 'message' not in data:
        return jsonify({'error': 'Нет сообщения'}), 400
    
    message = ChatMessage(
        sender_type='user',
        sender_name=data.get('name', 'Пользователь'),
        message=data['message'],
        user_role=data.get('role', 'пользователь'),
        is_read=False
    )
    
    db.session.add(message)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message_id': message.id
    })

@app.route('/chat/get_messages')
def get_chat_messages():
    messages = ChatMessage.query.order_by(ChatMessage.timestamp.desc()).limit(50).all()
    return jsonify({
        'success': True,
        'messages': [msg.to_dict() for msg in messages]
    })

@app.route('/chat/admin/send', methods=['POST'])
def admin_send_message():
    if session.get('admin_logged_in') != True:
        return jsonify({'error': 'Требуется вход администратора'}), 403
    
    data = request.get_json()
    
    if not data or 'message' not in data:
        return jsonify({'error': 'Нет сообщения'}), 400
    
    message = ChatMessage(
        sender_type='admin',
        sender_name='Администратор',
        message=data['message'],
        user_role='администратор',
        is_read=True
    )
    
    db.session.add(message)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message_id': message.id
    })

@app.route('/chat/admin/mark_read/<int:message_id>', methods=['POST'])
def mark_message_read(message_id):
    if session.get('admin_logged_in') != True:
        return jsonify({'error': 'Требуется вход администратора'}), 403
    
    message = ChatMessage.query.get(message_id)
    if message:
        message.is_read = True
        db.session.commit()
        return jsonify({'success': True})
    
    return jsonify({'error': 'Сообщение не найдено'}), 404

@app.route('/chat/admin/unread_count')
def get_unread_count():
    count = ChatMessage.query.filter_by(
        sender_type='user',
        is_read=False
    ).count()
    
    return jsonify({
        'success': True,
        'unread_count': count
    })

@app.route('/admin/chat')
def admin_chat_panel():
    if session.get('admin_logged_in') != True:
        flash('⚠️ Требуется вход администратора')
        return redirect(url_for('admin_login'))
    
    messages = ChatMessage.query.order_by(ChatMessage.timestamp.desc()).limit(100).all()
    
    return render_template('admin_chat.html', messages=messages)

# ===== МАРШРУТЫ АДМИНИСТРАТОРА =====

@app.route('/delete_review/<int:id>', methods=['POST'])
def delete_review(id):
    if session.get('admin_logged_in') != True:
        flash('⚠️ Для удаления нужна авторизация администратора')
        return redirect(url_for('reviews_page'))
    
    review = Review.query.get_or_404(id)
    db.session.delete(review)
    db.session.commit()
    flash('✅ Отзыв удалён!')
    return redirect(url_for('reviews_page'))

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        password = request.form.get('password')
        if password == 'admin123':
            session['admin_logged_in'] = True
            flash('✅ Вход выполнен!')
            return redirect(url_for('reviews_page'))
        else:
            flash('❌ Неверный пароль!')
    return render_template('admin_login.html')

@app.route('/admin_logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    flash('✅ Выход выполнен!')
    return redirect(url_for('index'))

@app.route('/admin/reviews')
def admin_reviews():
    if session.get('admin_logged_in') != True:
        flash('⚠️ Требуется вход администратора')
        return redirect(url_for('admin_login'))
    
    reviews = Review.query.order_by(Review.created_at.desc()).all()
    
    return render_template('admin_reviews.html', reviews=reviews)

# ===== МАРШРУТЫ ДЛЯ АДМИН-ПАНЕЛИ ВИДЕО =====

@app.route('/admin/video_history')
def admin_video_history():
    if session.get('admin_logged_in') != True:
        flash('⚠️ Требуется вход администратора')
        return redirect(url_for('admin_login'))
    
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    checks = VideoCheck.query.order_by(VideoCheck.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return render_template('admin_video_history.html', checks=checks)

@app.route('/admin/video/<int:check_id>')
def admin_video_detail(check_id):
    if session.get('admin_logged_in') != True:
        flash('⚠️ Требуется вход администратора')
        return redirect(url_for('admin_login'))
    
    check = VideoCheck.query.get_or_404(check_id)
    return render_template('admin_video_detail.html', check=check)

@app.route('/admin/video/delete/<int:check_id>', methods=['POST'])
def admin_delete_video(check_id):
    if session.get('admin_logged_in') != True:
        flash('⚠️ Требуется вход администратора')
        return redirect(url_for('admin_login'))
    
    check = VideoCheck.query.get_or_404(check_id)
    
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], check.filename)
    if os.path.exists(filepath):
        os.remove(filepath)
    
    db.session.delete(check)
    db.session.commit()
    
    flash('✅ Запись и файл удалены!')
    return redirect(url_for('admin_video_history'))

@app.route('/admin/video/stats')
def admin_video_stats():
    if session.get('admin_logged_in') != True:
        flash('⚠️ Требуется вход администратора')
        return redirect(url_for('admin_login'))
    
    total_checks = VideoCheck.query.count()
    completed_checks = VideoCheck.query.filter_by(status='completed').count()
    error_checks = VideoCheck.query.filter_by(status='error').count()
    
    with_marking = VideoCheck.query.filter_by(has_marking=True).count()
    without_marking = VideoCheck.query.filter_by(has_marking=False).count()
    
    low_risk = VideoCheck.query.filter_by(risk_level='low').count()
    medium_risk = VideoCheck.query.filter_by(risk_level='medium').count()
    high_risk = VideoCheck.query.filter_by(risk_level='high').count()
    
    recent_checks = VideoCheck.query.order_by(VideoCheck.created_at.desc()).limit(10).all()
    
    stats = {
        'total': total_checks,
        'completed': completed_checks,
        'errors': error_checks,
        'with_marking': with_marking,
        'without_marking': without_marking,
        'low_risk': low_risk,
        'medium_risk': medium_risk,
        'high_risk': high_risk,
        'recent': recent_checks
    }
    
    return render_template('admin_video_stats.html', stats=stats)

@app.route('/db/table/<table_name>')
def db_table(table_name):
    if session.get('admin_logged_in') != True:
        return jsonify({'error': 'Требуется вход администратора'}), 403
    
    allowed_tables = ['reviews', 'chat_messages', 'video_check']
    if table_name not in allowed_tables:
        return jsonify({'error': 'Недопустимая таблица'}), 404
    
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    if table_name == 'reviews':
        model = Review
    elif table_name == 'chat_messages':
        model = ChatMessage
    else:
        model = VideoCheck
    
    total = model.query.count()
    total_pages = (total + per_page - 1) // per_page
    
    items = model.query.order_by(model.id.desc()).offset((page - 1) * per_page).limit(per_page).all()
    
    rows = [item.to_dict() if hasattr(item, 'to_dict') else item.__dict__ for item in items]
    for row in rows:
        if '_sa_instance_state' in row:
            del row['_sa_instance_state']
    
    return jsonify({
        'success': True,
        'rows': rows,
        'totalPages': total_pages,
        'currentPage': page
    })

@app.route('/db_viewer')
def db_viewer():
    if session.get('admin_logged_in') != True:
        flash('⚠️ Требуется вход администратора')
        return redirect(url_for('admin_login'))
    
    total_reviews = Review.query.count()
    total_chat = ChatMessage.query.count()
    total_video = VideoCheck.query.count()
    
    return render_template('db_viewer.html', 
                           total_reviews=total_reviews,
                           total_chat=total_chat,
                           total_video=total_video)

@app.route('/favicon.ico')
def favicon():
    return '', 204

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if Review.query.count() == 0:
            demo_reviews = [
                Review(name="Анна К.", rating=5, message="Отличный сервис! Проверили мой аккаунт за 10 минут и нашли 3 немаркированных поста. Спасибо за оперативность!"),
                Review(name="Михаил П.", rating=5, message="Очень доволен работой. Интерфейс простой, всё понятно даже новичку. Теперь спокоен за свой блог!"),
                Review(name="Елена С.", rating=4, message="Хороший сервис, но хотелось бы больше деталей в отчёте. В остальном — всё быстро и качественно.")
            ]
            db.session.add_all(demo_reviews)
            db.session.commit()
            print("✅ Добавлены 3 демо-отзыва")
    
    print("\n" + "="*60)
    print("🚀 C&i - Сервис проверки маркировки рекламы")
    print("="*60)
    print(f"📁 Рабочая папка: {os.getcwd()}")
    print(f"🌐 Адрес: http://127.0.0.1:5000/")
    print(f"🔑 Пароль администратора: admin123")
    print("="*60 + "\n")
    app.run(debug=True)