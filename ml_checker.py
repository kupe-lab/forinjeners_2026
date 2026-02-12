import cv2
import pytesseract
import numpy as np
import os
import re
import time
import subprocess
import tempfile

class VideoChecker:
    def __init__(self):
        # Настройка Tesseract
        self.tesseract_config = r'--oem 3 --psm 6 -l rus+eng'
        self.tesseract_config_sparse = r'--oem 3 --psm 11 -l rus+eng'  # Для мелкого/разреженного текста
        self.min_text_length = 3  # ООО = 3 символа, снижено для лучшего обнаружения
        
        # Параметры видео
        self.frame_skip = 2  # Меньше пропуск — больше кадров для точности
        
        # Явные маркеры маркировки — только они дают «маркировка есть»
        # (ООО, ИП, АО убраны — часто на этикетках и дают ложные срабатывания)
        self.primary_markers = [
            r'на\s+правах\s+рекламы',
            r'\bреклама\b',
            r'\badv\b',
            r'\bad\b',
            r'\bпромо\b',
            r'\bрекламный\b',
            r'на\s+правах',
            r'paid\s+partnership',
            r'#реклама',
            r'#ad',
            r'\bмаркировка\b',
        ]
        self.required_markers = self.primary_markers
        
        # Признаки рекламы (только явные)
        self.ad_indicators = [
            r'купить\s+за',
            r'только\s+сегодня',
            r'акция',
            r'скидка',
            r'подарок',
            r'бесплатно',
            r'подписывайтесь',
            r'попробуйте',
            r'популярный',
            r'лучший',
            r'самый\s+лучший',
            r'заказать',
            r'приобрести',
            r'оформить\s+заказ'
        ]
    
    def preprocess_frame(self, frame):
        """Улучшенная предобработка для уменьшения шума"""
        if not isinstance(frame, np.ndarray):
            return frame
        
        try:
            # Конвертация в серый
            if len(frame.shape) == 3:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            else:
                gray = frame
            
            # Увеличение контраста
            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
            contrast = clahe.apply(gray)
            
            # Удаление шума
            denoised = cv2.fastNlMeansDenoising(contrast, None, 10, 7, 21)
            
            # Бинаризация
            _, thresh = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            return thresh
        except Exception as e:
            print(f"Ошибка предобработки: {e}")
            return gray
    
    def preprocess_frame_inverted(self, frame):
        """Предобработка для светлого текста на тёмном фоне (типичная маркировка)"""
        if not isinstance(frame, np.ndarray):
            return frame
        try:
            if len(frame.shape) == 3:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            else:
                gray = frame
            # Инверсия — маркировка часто светлая на тёмном
            inverted = cv2.bitwise_not(gray)
            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
            contrast = clahe.apply(inverted)
            denoised = cv2.fastNlMeansDenoising(contrast, None, 10, 7, 21)
            _, thresh = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            return thresh
        except Exception:
            return frame
    
    def extract_text_from_frame(self, frame, use_roi=False, use_inverted=False, use_sparse=False):
        """Извлечение текста с кадра. use_roi — нижняя часть (часто маркировка), use_inverted — светлый текст на тёмном."""
        if not isinstance(frame, np.ndarray):
            return ""
        
        work_frame = frame.copy()
        h, w = work_frame.shape[:2]
        
        # ROI: нижние 35% кадра — типичное место маркировки
        if use_roi:
            y_start = int(h * 0.65)
            work_frame = work_frame[y_start:h, 0:w]
        
        if use_inverted:
            processed = self.preprocess_frame_inverted(work_frame)
        else:
            processed = self.preprocess_frame(work_frame)
        
        config = self.tesseract_config_sparse if use_sparse else self.tesseract_config
        text = pytesseract.image_to_string(processed, config=config).strip()
        
        if len(text) < self.min_text_length:
            return ""
        
        # Не удаляем короткие слова для маркеров типа ООО, ИП, АО
        text = re.sub(r'\b(и|в|на|с|о|для|за|как|не|но|я|ты|он|она|мы|вы|они|что|кто|где|когда|почему)\b', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\s+', ' ', text).strip()
        
        return text.lower()
    
    def _analyze_frames_from_video(self, cap, fps, total_frames, duration):
        """Общая логика анализа кадров из VideoCapture"""
        frame_count = 0
        analyzed_frames = 0
        all_text = []
        found_markers = []
        ad_indicators = []
        
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            frame_count += 1
            current_time = frame_count / fps if fps > 0 else 0
            in_critical_zone = current_time < 3 or (duration > 0 and current_time > duration - 3)
            effective_skip = 1 if in_critical_zone else self.frame_skip
            if frame_count % effective_skip != 0:
                continue
            
            texts_to_check = []
            for t in [self.extract_text_from_frame(frame),
                      self.extract_text_from_frame(frame, use_roi=True),
                      self.extract_text_from_frame(frame, use_roi=True, use_inverted=True),
                      self.extract_text_from_frame(frame, use_roi=True, use_sparse=True)]:
                if t:
                    texts_to_check.append(t)
            
            if texts_to_check:
                analyzed_frames += 1
                all_text.append(' '.join(texts_to_check))
                for text in texts_to_check:
                    for marker in self.required_markers:
                        if re.search(marker, text, re.IGNORECASE):
                            found_markers.append(marker)
                    for indicator in self.ad_indicators:
                        if re.search(indicator, text, re.IGNORECASE):
                            ad_indicators.append(indicator)
        
        return frame_count, analyzed_frames, all_text, found_markers, ad_indicators
    
    def _analyze_video_with_ffmpeg(self, video_file):
        """Fallback: извлечение кадров через ffmpeg (для HEVC, iPhone и др.)"""
        try:
            subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=5)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        frames_dir = tempfile.mkdtemp(prefix='video_frames_')
        try:
            cmd = [
                'ffmpeg', '-y', '-i', video_file,
                '-vf', 'fps=2',  # 2 кадра в секунду
                '-q:v', '2',
                os.path.join(frames_dir, 'frame_%04d.jpg')
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
            if result.returncode != 0:
                return None
            
            frame_files = sorted([f for f in os.listdir(frames_dir) if f.endswith('.jpg')])
            if not frame_files:
                return None
            
            frame_count = 0
            analyzed_frames = 0
            all_text = []
            found_markers = []
            ad_indicators = []
            
            for i, fname in enumerate(frame_files):
                frame_path = os.path.join(frames_dir, fname)
                frame = cv2.imread(frame_path)
                if frame is None:
                    continue
                frame_count += 1
                
                texts_to_check = []
                for t in [self.extract_text_from_frame(frame),
                          self.extract_text_from_frame(frame, use_roi=True),
                          self.extract_text_from_frame(frame, use_roi=True, use_inverted=True),
                          self.extract_text_from_frame(frame, use_roi=True, use_sparse=True)]:
                    if t:
                        texts_to_check.append(t)
                
                if texts_to_check:
                    analyzed_frames += 1
                    all_text.append(' '.join(texts_to_check))
                    for text in texts_to_check:
                        for marker in self.required_markers:
                            if re.search(marker, text, re.IGNORECASE):
                                found_markers.append(marker)
                        for indicator in self.ad_indicators:
                            if re.search(indicator, text, re.IGNORECASE):
                                ad_indicators.append(indicator)
            
            # Длительность приблизительно
            duration = len(frame_files) / 2.0  # fps=2
            fps = 2.0
            return (frame_count, analyzed_frames, all_text, found_markers, ad_indicators, duration, fps)
        finally:
            for f in os.listdir(frames_dir):
                try:
                    os.remove(os.path.join(frames_dir, f))
                except OSError:
                    pass
            try:
                os.rmdir(frames_dir)
            except OSError:
                pass
    
    def analyze_video(self, video_bytes, video_path):
        """Анализ видео с fallback через ffmpeg для HEVC/iPhone"""
        temp_file = None
        try:
            # Сначала пробуем сохранённый файл, если он существует
            if video_path and os.path.exists(video_path) and os.path.getsize(video_path) > 0:
                video_file = os.path.abspath(video_path)
            else:
                temp_file = f"temp_{int(time.time())}.mp4"
                with open(temp_file, 'wb') as f:
                    f.write(video_bytes)
                video_file = os.path.abspath(temp_file)
            
            cap = cv2.VideoCapture(video_file)
            if not cap.isOpened():
                cap.release()
                # Fallback: ffmpeg для HEVC/iPhone и других форматов
                ffmpeg_result = self._analyze_video_with_ffmpeg(video_file)
                if ffmpeg_result:
                    frame_count, analyzed_frames, all_text, found_markers, ad_indicators, duration, fps = ffmpeg_result
                    has_marking = len(found_markers) > 0
                    confidence = min(100, (analyzed_frames / max(1, frame_count)) * 50 + 50)
                    if has_marking:
                        risk_level, recommendation = 'low', "✅ Маркировка обнаружена. Видео соответствует требованиям."
                    elif len(ad_indicators) > 0:
                        risk_level = 'medium' if len(ad_indicators) < 2 else 'high'
                        recommendation = "⚠️ Обнаружены признаки рекламы, но маркировка отсутствует. Требуется добавить маркировку."
                    else:
                        risk_level, recommendation = 'high', "❓ Текст не обнаружен или не содержит признаков рекламы. Требуется ручная проверка."
                    return {
                        'success': True, 'has_marking': has_marking, 'confidence': confidence / 100.0,
                        'risk_level': risk_level, 'recommendation': recommendation,
                        'found_markers': list(set(found_markers)), 'ad_indicators': list(set(ad_indicators)),
                        'full_text': '\n'.join(all_text[:5]), 'video_duration': duration, 'fps': fps,
                        'frame_count': frame_count, 'analyzed_frames': analyzed_frames
                    }
                return self._create_error_result(
                    "Не удалось открыть видео (возможно HEVC/iPhone). Установите ffmpeg для поддержки таких файлов."
                )
            
            fps = cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = total_frames / fps if fps > 0 else 0
            
            if duration > 120:
                cap.release()
                return self._create_error_result("Видео слишком длинное (максимум 2 минуты)")
            
            frame_count, analyzed_frames, all_text, found_markers, ad_indicators = \
                self._analyze_frames_from_video(cap, fps, total_frames, duration)
            cap.release()
            
            if temp_file and os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except OSError:
                    pass
            
            # Определяем результат
            has_marking = len(found_markers) > 0
            confidence = min(100, (analyzed_frames / max(1, frame_count)) * 50 + 50)
            
            # Улучшенное определение уровня риска
            if has_marking:
                risk_level = 'low'
                recommendation = "✅ Маркировка обнаружена. Видео соответствует требованиям."
            elif len(ad_indicators) > 0:
                # Добавляем проверку на количество признаков
                if len(ad_indicators) < 2:
                    risk_level = 'medium'
                    recommendation = "⚠️ Обнаружены признаки рекламы, но маркировка отсутствует. Требуется добавить маркировку."
                else:
                    risk_level = 'high'
                    recommendation = "⚠️ Найдено несколько признаков рекламы, но маркировка отсутствует. Требуется добавить маркировку."
            else:
                risk_level = 'high'
                recommendation = "❓ Текст не обнаружен или не содержит признаков рекламы. Требуется ручная проверка."
            
            # Возвращаем результат
            return {
                'success': True,
                'has_marking': has_marking,
                'confidence': confidence / 100.0,
                'risk_level': risk_level,
                'recommendation': recommendation,
                'found_markers': list(set(found_markers)),
                'ad_indicators': list(set(ad_indicators)),
                'full_text': '\n'.join(all_text[:5]),
                'video_duration': duration,
                'fps': fps,
                'frame_count': frame_count,
                'analyzed_frames': analyzed_frames
            }
            
        except Exception as e:
            if temp_file and os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except OSError:
                    pass
            return self._create_error_result(f"Ошибка при анализе: {str(e)}")
    
    def _create_error_result(self, error_msg):
        """Создает структурированный ответ об ошибке"""
        return {
            'success': False,
            'error': error_msg,
            'has_marking': False,
            'confidence': 0.0,
            'risk_level': 'high',
            'recommendation': f'Произошла ошибка при анализе видео: {error_msg} Требуется ручная проверка.',
            'found_markers': [],
            'ad_indicators': [],
            'full_text': '',
            'video_duration': 0,
            'fps': 0,
            'frame_count': 0,
            'analyzed_frames': 0
        }

# Создаем экземпляр для импорта
checker = VideoChecker()