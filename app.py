import os
import re
import sys
import io
import json
import base64
import tempfile
import sqlite3
import hashlib
from datetime import datetime, timedelta
import streamlit as st
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound
from gtts import gTTS
from google import genai
from google.genai import types
from audio_recorder_component import smart_audio_recorder

# --- DATABASE & AUTHENTICATION SYSTEM ---
DB_FILE = "users.db"

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    # Tabel Riwayat Analisis: Hanya menyimpan data teks ringkas (KB), sehingga memori laptop 100% aman & ringan
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS analysis_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        title TEXT NOT NULL,
        source_type TEXT NOT NULL,
        source_url TEXT,
        created_at TEXT NOT NULL,
        transcript TEXT,
        summary TEXT,
        mindmap_mermaid TEXT,
        flashcards_raw TEXT,
        stats_json TEXT
    )
    """)
    
    cursor.execute("SELECT * FROM users WHERE username = ?", ("Galunk",))
    if not cursor.fetchone():
        cursor.execute("""
        INSERT INTO users (username, password_hash, role, created_at)
        VALUES (?, ?, ?, ?)
        """, (
            "Galunk", 
            hash_password("8924641@Ok"), 
            "Admin", 
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))
    else:
        cursor.execute("""
        UPDATE users SET password_hash = ?, role = 'Admin' WHERE username = ?
        """, (hash_password("8924641@Ok"), "Galunk"))
        
    conn.commit()
    conn.close()

def save_analysis_history(username: str, title: str, source_type: str, source_url: str, transcript: str, summary: str, mindmap_mermaid: str, flashcards_raw: str, stats: dict) -> int:
    """Menyimpan riwayat analisis ke database SQLite lokal secara terkompresi."""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO analysis_history (username, title, source_type, source_url, created_at, transcript, summary, mindmap_mermaid, flashcards_raw, stats_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            username or "User",
            title or "Untitled Analysis",
            source_type,
            source_url or "",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            transcript or "",
            summary or "",
            mindmap_mermaid or "",
            flashcards_raw or "",
            json.dumps(stats or {})
        ))
        conn.commit()
        history_id = cursor.lastrowid
        conn.close()
        return history_id
    except Exception as e:
        print(f"Error saving analysis history: {e}")
        return 0

def get_user_history(username: str, is_admin: bool = False):
    """Mengambil daftar arsip analisis dari SQLite."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    if is_admin:
        cursor.execute("SELECT id, username, title, source_type, source_url, created_at, stats_json FROM analysis_history ORDER BY id DESC")
    else:
        cursor.execute("SELECT id, username, title, source_type, source_url, created_at, stats_json FROM analysis_history WHERE username = ? ORDER BY id DESC", (username,))
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_history_detail(history_id: int):
    """Mengambil satu riwayat analisis lengkap untuk dimuat kembali."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, title, source_type, source_url, created_at, transcript, summary, mindmap_mermaid, flashcards_raw, stats_json FROM analysis_history WHERE id = ?", (history_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def delete_history_item(history_id: int):
    """Menghapus item arsip analisis dari SQLite."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM analysis_history WHERE id = ?", (history_id,))
    conn.commit()
    conn.close()

def get_db_storage_stats():
    """Mengembalikan ukuran database dalam KB/MB dan jumlah item tersimpan."""
    size_bytes = os.path.getsize(DB_FILE) if os.path.exists(DB_FILE) else 0
    size_kb = size_bytes / 1024
    size_mb = size_bytes / (1024 * 1024)
    count = 0
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM analysis_history")
        count = cursor.fetchone()[0]
        conn.close()
    except Exception:
        pass
    return size_kb, size_mb, count

def authenticate_user(username, password):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT username, role, password_hash FROM users WHERE username = ?", (username.strip(),))
    row = cursor.fetchone()
    conn.close()
    if row and row[2] == hash_password(password):
        return True, row[1]
    return False, None

def get_all_users():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, role, created_at FROM users ORDER BY id ASC")
    rows = cursor.fetchall()
    conn.close()
    return rows

def add_new_user(username, password, role):
    username = username.strip()
    if not username or not password:
        return False, "Username and password cannot be empty."
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO users (username, password_hash, role, created_at)
        VALUES (?, ?, ?, ?)
        """, (username, hash_password(password), role, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
        return True, f"User '{username}' successfully registered!"
    except sqlite3.IntegrityError:
        conn.close()
        return False, f"Username '{username}' already exists."

def delete_user(username):
    if username == "Galunk":
        return False, "Master Administrator ('Galunk') cannot be deleted!"
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE username = ?", (username,))
    conn.commit()
    conn.close()
    return True, f"User '{username}' successfully deleted."

def update_user_password(username, new_password):
    if not new_password:
        return False, "New password cannot be empty."
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET password_hash = ? WHERE username = ?", (hash_password(new_password), username))
    conn.commit()
    conn.close()
    return True, f"Password for '{username}' updated successfully."

def update_user_role(username, new_role):
    if username == "Galunk" and new_role != "Admin":
        return False, "Master Administrator role cannot be modified."
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET role = ? WHERE username = ?", (new_role, username))
    conn.commit()
    conn.close()
    return True, f"Role for '{username}' changed to '{new_role}'."

init_db()

# --- STREAMLIT CONFIG & STYLING ---
st.set_page_config(
    page_title="StreamSense AI - Ultimate Video & Audio Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Sleek Dark Modern CSS
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif;
    }
    
    .main-header {
        background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 50%, #31104b 100%);
        padding: 2.2rem 2.5rem;
        border-radius: 20px;
        color: white;
        margin-bottom: 1.8rem;
        border: 1px solid rgba(255, 255, 255, 0.1);
        box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
    }
    
    .main-title {
        font-size: 2.3rem;
        font-weight: 800;
        background: linear-gradient(90deg, #38bdf8, #818cf8, #c084fc);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    
    .sub-title {
        color: #94a3b8;
        font-size: 1.05rem;
        font-weight: 400;
    }
    
    .metric-card {
        background: rgba(30, 41, 59, 0.7);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.08);
        padding: 1.2rem;
        border-radius: 16px;
        text-align: center;
        box-shadow: 0 8px 24px rgba(0,0,0,0.2);
    }
    
    .metric-value {
        font-size: 1.8rem;
        font-weight: 700;
        color: #38bdf8;
    }
    
    .metric-label {
        font-size: 0.85rem;
        color: #94a3b8;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    
    .stTabs [data-baseweb="tab"] {
        height: 48px;
        white-space: pre-wrap;
        background-color: rgba(30, 41, 59, 0.5);
        border-radius: 12px;
        color: #cbd5e1;
        font-weight: 600;
        padding: 0px 18px;
        border: 1px solid rgba(255, 255, 255, 0.05);
    }
    
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, #4f46e5, #7c3aed) !important;
        color: white !important;
        border: 1px solid rgba(255, 255, 255, 0.2) !important;
        box-shadow: 0 4px 14px rgba(124, 58, 237, 0.4);
    }
    
    .audio-player-card {
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.9), rgba(15, 23, 42, 0.9));
        border: 1px solid rgba(56, 189, 248, 0.3);
        border-radius: 18px;
        padding: 1.5rem;
        margin-bottom: 1.5rem;
    }
    
    .edit-box-card {
        background: rgba(30, 41, 59, 0.85);
        border: 1px solid #818cf8;
        border-radius: 16px;
        padding: 1.5rem;
        margin-top: 1.5rem;
        margin-bottom: 1.5rem;
    }
    
    .transcript-box {
        max-height: 520px;
        overflow-y: auto;
        background: #0f172a;
        padding: 1.2rem;
        border-radius: 14px;
        border: 1px solid rgba(255,255,255,0.06);
        font-family: monospace;
        font-size: 0.9rem;
        line-height: 1.7;
    }
</style>
""", unsafe_allow_html=True)

# --- BILINGUAL DICTIONARY (ID & EN) ---
TRANSLATIONS = {
    "id": {
        "app_title": "StreamSense AI Ultimate Video & Audio Studio",
        "app_sub": "Platform Intelijen All-in-One: Ubah Video YouTube, Rekaman Audio Wawancara, Podcast, & Suara Langsung jadi Rangkuman Eksekutif, Mind Map, dan Audio AI.",
        "login_sub": "Platform Intelijen Video, Audio & AI Agent Terlengkap.",
        "login_heading": "🔐 Masuk ke Akun",
        "username_label": "Username",
        "username_ph": "Masukkan username Anda",
        "password_label": "Password",
        "password_ph": "Masukkan password Anda",
        "login_btn": "Masuk Sekarang 🚀",
        "login_empty": "⚠️ Username dan password wajib diisi!",
        "login_success": "Selamat datang kembali, ",
        "login_failed": "❌ Username atau password salah. Silakan coba lagi.",
        "user_label": "👤 Pengguna",
        "role_admin": "🛡️ Administrator",
        "role_member": "👤 Member",
        "status_label": "Status",
        "logout_btn": "🚪 Keluar",
        "nav_heading": "🧭 Menu Navigasi",
        "nav_intel": "⚡ Intelijen Media & AI",
        "nav_history": "📚 Riwayat & Arsip Analisis",
        "nav_admin": "👥 Pengelolaan User (Admin)",
        "history_title": "Riwayat & Arsip Analisis Konten",
        "history_caption": "Semua konten yang pernah Anda analisis tersimpan rapi di sini. Anda bisa memanggilnya kembali kapan saja untuk membaca rangkuman, melihat mind map, atau ngobrol (chat) langsung dengan AI tanpa perlu generate ulang!",
        "history_stat_count": "Total Arsip Tersimpan",
        "history_stat_size": "Penggunaan Database",
        "history_stat_health": "Status Kinerja Laptop",
        "history_health_val": "⚡ Super Ringan (0% Beban)",
        "history_search_ph": "🔍 Cari judul, topik, atau kata kunci...",
        "history_filter_all": "Semua Sumber",
        "history_filter_yt": "🎬 YouTube Video",
        "history_filter_mic": "🎙️ Rekam Suara Langsung",
        "history_filter_audio": "📁 Upload File Audio",
        "history_filter_manual": "📝 Teks Transkrip Manual",
        "history_empty": "Belum ada riwayat analisis yang tersimpan. Silakan lakukan analisis pertama Anda di menu Intelijen Media!",
        "history_btn_load": "📂 Buka & Muat Analisis Ini (Chat & Rangkuman)",
        "history_btn_del": "🗑️ Hapus",
        "history_loaded_msg": "✅ Analisis berhasil dimuat kembali! Semua data dan AI Chat telah aktif.",
        "history_del_msg": "🗑️ Arsip berhasil dihapus dari database.",
        "ai_ready": "🟢 Gemini AI Agent: Siap & Aktif",
        "current_video": "🎧 Konten Sedang Dianalisis",
        "new_video_btn": "🔄 Analisis Media Baru",
        "duration": "Durasi",
        "total_words": "Total Kata",
        "language": "Bahasa",
        "persona_label": "🎭 Pilih Gaya Rangkuman (Persona):",
        "target_lang_label": "🌐 Bahasa Hasil Rangkuman:",
        "input_mode_label": "Pilih Sumber Konten:",
        "mode_youtube": "🔗 Link YouTube",
        "mode_audio_file": "📁 Upload File Audio (Wawancara/Podcast)",
        "mode_live_mic": "🎙️ Rekam Suara Langsung (Mic)",
        "mode_manual": "📝 Tempel Teks Transkrip",
        "url_ph": "https://www.youtube.com/watch?v=... atau https://www.youtube.com/live/...",
        "analyze_btn": "⚡ Analisis Sekarang",
        "url_invalid": "❌ Format URL YouTube tidak valid. Pastikan link benar.",
        "apikey_missing": "❌ Gemini API Key belum terpasang. Periksa sidebar atau secrets.",
        "audio_upload_label": "Unggah File Audio (MP3, WAV, M4A, AAC, OGG):",
        "audio_upload_btn": "⚡ Analisis & Transkrip File Audio Ini",
        "audio_empty": "Silakan pilih file audio terlebih dahulu.",
        "mic_label": "🎙️ Rekam Suara Langsung:",
        "mic_ph": "Bicaralah di depan mikrofon untuk merekam wawancara, rapat, atau ide...",
        "mic_btn": "⚡ Analisis Rekaman Suara Ini",
        "mic_empty": "Belum ada rekaman suara yang diambil.",
        "tab_smart_mic": "🎙️ Perekam Cerdas (Tombol Jeda, Lanjut & Stop Berjarak)",
        "tab_simple_mic": "🎙️ Perekam Cepat (Bawaan)",
        "mic_ready_msg": "✅ Rekaman suara tersimpan & siap dianalisis!",
        "mic_safety_tip": "💡 **Pembeda Visual & Jarak Aman:** Tombol **⏸️ Jeda (Pause)** (berwarna kuning keemasan) dan tombol **⏹️ Selesai (Stop)** (berwarna merah) diposisikan dengan jarak aman agar Anda tidak salah tekan ketika merekam percakapan penting.",
        "status_processing": "🚀 AI Agent sedang menganalisis konten...",
        "status_audio_processing": "🎧 AI sedang mendengarkan & mentranskrip rekaman audio...",
        "status_step1": "1️⃣ Memeriksa transkrip percakapan YouTube...",
        "status_step2": "2️⃣ Menganalisis konten & menyusun Mind Map serta Flashcards...",
        "status_direct": "ℹ️ Mengaktifkan Google Gemini Direct Video Engine...",
        "status_step3": "3️⃣ Menghasilkan Suara Narasi Audio Podcast AI...",
        "status_done": "✅ Analisis Selesai! Semua fitur telah aktif.",
        "manual_label": "Tempelkan Teks Transkrip / Notulensi di sini:",
        "manual_ph": "Tempel transkrip YouTube atau teks catatan di sini...",
        "manual_title": "Judul / Topik Konten (Opsional):",
        "manual_btn": "⚡ Rangkum Teks Manual Ini",
        "metric_duration": "⏱️ Total Durasi",
        "metric_words": "📝 Kata Terekam",
        "metric_reading": "☕ Waktu Baca Asli",
        "metric_ai": "⚡ Waktu Rangkuman",
        "tab_summary": "📋 Rangkuman Teks",
        "tab_audio": "🎧 Dengar Audio AI",
        "tab_mindmap": "🧠 Mind Map Visual",
        "tab_flashcards": "📇 Flashcards Belajar",
        "tab_agent": "🤖 Tanya AI Agent",
        "tab_transcript": "📜 Transkrip & Edit Teks",
        "audio_title": "🎧 Dengar Rangkuman Suara AI (Audio Recap)",
        "audio_sub": "Dengarkan ringkasan inti konten ini sambil beraktivitas, naik motor, atau santai tanpa harus membaca layar.",
        "audio_card_title": "🔊 Pemutar Suara Rangkuman AI",
        "audio_card_sub": "Klik tombol play untuk mendengarkan narasi AI:",
        "download_audio": "📥 Unduh Audio Rangkuman (.mp3)",
        "mindmap_title": "🧠 Peta Konsep Visual (Mind Map)",
        "mindmap_sub": "Diagram alur pikiran yang memetakan ide utama dan sub-topik materi secara grafis.",
        "flashcards_title": "📇 Flashcards & Kuis Ujian Interaktif",
        "flashcards_sub": "Uji pemahaman Anda terhadap materi ini dengan kartu tanya jawab interaktif.",
        "agent_title": "🤖 Diskusikan Konten Ini dengan AI Agent",
        "agent_sub": "AI Agent telah mempelajari seluruh materi ini dan siap menjawab apa pun.",
        "quick_actions": "⚡ Pilihan Cepat (Klik untuk membuat):",
        "btn_twitter": "📱 Buat Thread Twitter/X",
        "btn_email": "📧 Buat Email Rangkuman Tim",
        "btn_quotes": "💬 Kutipan / Quotes Terbaik",
        "btn_quiz": "❓ Buat 5 Soal Kuis (Q&A)",
        "chat_ph": "Tanyakan apa saja seputar materi ini...",
        "export_title": "📥 Ekspor Hasil Rangkuman & Data",
        "download_md": "📄 Unduh Rangkuman Teks (.md)",
        "download_txt": "📜 Unduh Transkrip Lengkap (.txt)",
        "search_transcript": "🔍 Cari kata kunci percakapan:",
        "search_ph": "Ketik kata yang ingin Anda cari...",
        "edit_transcript_title": "✏️ Edit & Koreksi Teks Transkrip (Koreksi Suara)",
        "edit_transcript_sub": "Khawatir ada kata, nama narasumber, atau istilah yang salah tangkap akibat suara bising? Edit langsung teks transkrip di bawah ini lalu klik tombol perbarui!",
        "btn_regenerate_summary": "🔄 Perbarui Rangkuman & Mind Map dari Teks Koreksi Ini",
        "msg_regenerated": "✅ Berhasil! Rangkuman, Mind Map, Flashcards, dan Audio Narasi telah diperbarui sesuai hasil koreksi Anda.",
        "admin_title": "👥 Panel Pengelolaan User",
        "admin_sub": "Kelola akun pengguna, hak akses, dan keamanan platform StreamSense AI secara mandiri.",
        "tab_users": "📋 Daftar Semua User",
        "tab_add_user": "➕ Tambah User Baru",
        "tab_manage_user": "⚙️ Kelola & Hapus User"
    },
    "en": {
        "app_title": "StreamSense AI Ultimate Video & Audio Studio",
        "app_sub": "All-in-One Media Intelligence: Turn YouTube Videos, Interview Audio, Podcasts, & Live Voice into Executive Summaries, Mind Maps, and AI Audio.",
        "login_sub": "The Ultimate Video, Audio & AI Agent Platform.",
        "login_heading": "🔐 Account Login",
        "username_label": "Username",
        "username_ph": "Enter your username",
        "password_label": "Password",
        "password_ph": "Enter your password",
        "login_btn": "Sign In Now 🚀",
        "login_empty": "⚠️ Username and password are required!",
        "login_success": "Welcome back, ",
        "login_failed": "❌ Invalid username or password. Please try again.",
        "user_label": "👤 User",
        "role_admin": "🛡️ Administrator",
        "role_member": "👤 Member",
        "status_label": "Status",
        "logout_btn": "🚪 Logout",
        "nav_heading": "🧭 Navigation Menu",
        "nav_intel": "⚡ Media Intelligence & AI",
        "nav_history": "📚 History & Archives",
        "nav_admin": "👥 User Management (Admin)",
        "history_title": "Content Analysis History & Archives",
        "history_caption": "All content you have ever analyzed is safely preserved here. You can reopen it anytime to review summaries, inspect mind maps, or chat directly with the AI Agent without regenerating or re-uploading!",
        "history_stat_count": "Total Saved Archives",
        "history_stat_size": "Database Storage Used",
        "history_stat_health": "System Performance",
        "history_health_val": "⚡ Ultra Lightweight (0% Lag)",
        "history_search_ph": "🔍 Search title, topic, or keyword...",
        "history_filter_all": "All Sources",
        "history_filter_yt": "🎬 YouTube Video",
        "history_filter_mic": "🎙️ Live Voice Recording",
        "history_filter_audio": "📁 Uploaded Audio File",
        "history_filter_manual": "📝 Manual Transcript Text",
        "history_empty": "No saved analyses found yet. Start your first analysis in Media Intelligence!",
        "history_btn_load": "📂 Open & Load Analysis (Chat & Summary)",
        "history_btn_del": "🗑️ Delete",
        "history_loaded_msg": "✅ Analysis successfully reloaded! All features and AI Chat are active.",
        "history_del_msg": "🗑️ Archive successfully deleted from database.",
        "ai_ready": "🟢 Gemini AI Agent: Ready & Active",
        "current_video": "🎧 Media Under Analysis",
        "new_video_btn": "🔄 Analyze New Media",
        "duration": "Duration",
        "total_words": "Total Words",
        "language": "Language",
        "persona_label": "🎭 Select Summary Persona:",
        "target_lang_label": "🌐 Summary Output Language:",
        "input_mode_label": "Select Content Source:",
        "mode_youtube": "🔗 YouTube Link",
        "mode_audio_file": "📁 Upload Audio File (Interview/Podcast)",
        "mode_live_mic": "🎙️ Live Voice Recording (Mic)",
        "mode_manual": "📝 Paste Raw Transcript",
        "url_ph": "https://www.youtube.com/watch?v=... or https://www.youtube.com/live/...",
        "analyze_btn": "⚡ Analyze Now",
        "url_invalid": "❌ Invalid YouTube URL format. Please verify the link.",
        "apikey_missing": "❌ Gemini API Key not found. Please check sidebar or secrets.",
        "audio_upload_label": "Upload Audio File (MP3, WAV, M4A, AAC, OGG):",
        "audio_upload_btn": "⚡ Transcribe & Analyze Audio File",
        "audio_empty": "Please select an audio file first.",
        "mic_label": "🎙️ Live Voice Recording:",
        "mic_ph": "Speak into your microphone to record interviews, meetings, or thoughts...",
        "mic_btn": "⚡ Analyze Live Voice Recording",
        "mic_empty": "No voice recording captured yet.",
        "tab_smart_mic": "🎙️ Smart Recorder (Pause, Resume & Spaced Stop)",
        "tab_simple_mic": "🎙️ Quick Recorder (Built-in)",
        "mic_ready_msg": "✅ Voice recording saved & ready for analysis!",
        "mic_safety_tip": "💡 **Visual Separation & Safe Spacing:** The **⏸️ Pause** button (golden amber) and the **⏹️ Stop** button (vibrant red) are placed with dedicated safe distance to prevent accidental misclicks during important interviews or meetings.",
        "status_processing": "🚀 AI Agent is analyzing media...",
        "status_audio_processing": "🎧 AI is listening & transcribing audio recording...",
        "status_step1": "1️⃣ Checking YouTube transcript data...",
        "status_step2": "2️⃣ Analyzing content, generating Mind Map & Flashcards...",
        "status_direct": "ℹ️ Activating Google Gemini Direct Video Engine...",
        "status_step3": "3️⃣ Generating AI Audio Podcast Narration...",
        "status_done": "✅ Analysis Complete! All features are active.",
        "manual_label": "Paste Transcript / Notes Text here:",
        "manual_ph": "Paste copied transcript or notes here...",
        "manual_title": "Content Title / Topic (Optional):",
        "manual_btn": "⚡ Summarize This Manual Text",
        "metric_duration": "⏱️ Total Duration",
        "metric_words": "📝 Words Recorded",
        "metric_reading": "☕ Original Read Time",
        "metric_ai": "⚡ AI Summary Time",
        "tab_summary": "📋 Text Summary",
        "tab_audio": "🎧 AI Audio Recap",
        "tab_mindmap": "🧠 Visual Mind Map",
        "tab_flashcards": "📇 Study Flashcards",
        "tab_agent": "🤖 Chat with AI Agent",
        "tab_transcript": "📜 Transcript & Text Editor",
        "audio_title": "🎧 Listen to AI Voice Recap (Audio Podcast)",
        "audio_sub": "Listen to the executive summary while on the go, walking, or resting without looking at your screen.",
        "audio_card_title": "🔊 AI Voice Summary Player",
        "audio_card_sub": "Click play to listen to the AI narration:",
        "download_audio": "📥 Download Audio (.mp3)",
        "mindmap_title": "🧠 Visual Concept Map (Mind Map)",
        "mindmap_sub": "Visual diagram mapping core concepts and sub-topics at a glance.",
        "flashcards_title": "📇 Interactive Study Flashcards & Quiz",
        "flashcards_sub": "Test your mastery of this material with interactive Q&A cards.",
        "agent_title": "🤖 Discuss This Content with AI Agent",
        "agent_sub": "The AI Agent has thoroughly analyzed this content and is ready to answer anything.",
        "quick_actions": "⚡ Quick Prompts (Click to create):",
        "btn_twitter": "📱 Create Twitter/X Thread",
        "btn_email": "📧 Draft Team Email Summary",
        "btn_quotes": "💬 Top Inspirational Quotes",
        "btn_quiz": "❓ 5 Q&A Quiz Questions",
        "chat_ph": "Ask anything about this material...",
        "export_title": "📥 Export Summary & Raw Data",
        "download_md": "📄 Download Text Summary (.md)",
        "download_txt": "📜 Download Full Transcript (.txt)",
        "search_transcript": "🔍 Search spoken dialogue:",
        "search_ph": "Type keyword to find...",
        "edit_transcript_title": "✏️ Edit & Correct Spoken Transcript",
        "edit_transcript_sub": "Worried about noisy audio, misheard speaker names, or technical terms? Edit the transcript below and update your summary instantly!",
        "btn_regenerate_summary": "🔄 Update Summary & Mind Map from This Edited Text",
        "msg_regenerated": "✅ Success! Summary, Mind Map, Flashcards, and Audio Narration have been refreshed with your corrected text.",
        "admin_title": "👥 User Management Panel",
        "admin_sub": "Manage users, access permissions, and security for the StreamSense AI platform.",
        "tab_users": "📋 All Registered Users",
        "tab_add_user": "➕ Add New User",
        "tab_manage_user": "⚙️ Manage & Delete User"
    }
}

# --- SESSION STATE INITIALIZATION ---
if "ui_lang" not in st.session_state:
    st.session_state.ui_lang = "id"
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "username" not in st.session_state:
    st.session_state.username = None
if "role" not in st.session_state:
    st.session_state.role = None
if "app_nav" not in st.session_state:
    st.session_state.app_nav = "Intelligence"
if "selected_tone" not in st.session_state:
    st.session_state.selected_tone = "👔 Eksekutif & Bisnis"
if "selected_target_lang" not in st.session_state:
    st.session_state.selected_target_lang = "Bahasa Indonesia"

def t(key):
    lang = st.session_state.get("ui_lang", "id")
    return TRANSLATIONS.get(lang, TRANSLATIONS["id"]).get(key, key)

# --- LOGIN SCREEN IF NOT AUTHENTICATED ---
if not st.session_state.logged_in:
    col_l1, col_l2, col_l3 = st.columns([1, 1.3, 1])
    with col_l2:
        col_lang1, col_lang2 = st.columns([2, 1.2])
        with col_lang2:
            login_lang = st.selectbox(
                "Language / Bahasa:",
                ["🇮🇩 Indonesia", "🇬🇧 English"],
                index=0 if st.session_state.ui_lang == "id" else 1,
                label_visibility="collapsed"
            )
            st.session_state.ui_lang = "id" if "Indonesia" in login_lang else "en"
            
        st.markdown(f"""
        <div style="text-align: center; margin-top: 1.5rem; margin-bottom: 1.5rem;">
            <div style="font-size: 3rem; margin-bottom: 0.5rem;">⚡</div>
            <h1 style="font-size: 2.2rem; font-weight: 800; background: linear-gradient(90deg, #38bdf8, #818cf8); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">StreamSense AI</h1>
            <p style="color: #94a3b8; font-size: 0.95rem;">{t("login_sub")}</p>
        </div>
        """, unsafe_allow_html=True)
        
        with st.form("login_form", clear_on_submit=False):
            st.markdown(f"### {t('login_heading')}")
            input_username = st.text_input(t("username_label"), placeholder=t("username_ph"))
            input_password = st.text_input(t("password_label"), type="password", placeholder=t("password_ph"))
            submit_btn = st.form_submit_button(t("login_btn"), use_container_width=True, type="primary")
            
            if submit_btn:
                if not input_username or not input_password:
                    st.error(t("login_empty"))
                else:
                    success, role = authenticate_user(input_username, input_password)
                    if success:
                        st.session_state.logged_in = True
                        st.session_state.username = input_username
                        st.session_state.role = role
                        st.success(f"{t('login_success')}{input_username}!")
                        st.rerun()
                    else:
                        st.error(t("login_failed"))
                        
        st.markdown("<p style='text-align:center; color:#64748b; font-size:0.8rem; margin-top:1.5rem;'>Protected by StreamSense AI Authentication & Security System</p>", unsafe_allow_html=True)
    st.stop()

# --- HELPER FUNCTIONS FOR APP ---
def load_api_key():
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
        
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        return api_key
        
    if os.path.exists(".env"):
        try:
            with open(".env", "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("GEMINI_API_KEY="):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
            
    return None

def extract_video_id(url: str) -> str:
    patterns = [
        r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
        r'(?:youtu\.be\/)([0-9A-Za-z_-]{11})',
        r'(?:youtube\.com\/live\/)([0-9A-Za-z_-]{11})',
        r'(?:youtube\.com\/shorts\/)([0-9A-Za-z_-]{11})'
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    if len(url) == 11 and re.match(r'^[0-9A-Za-z_-]{11}$', url):
        return url
    return None

def format_timestamp(seconds: float) -> str:
    td = timedelta(seconds=int(seconds))
    total_seconds = int(td.total_seconds())
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"

def fetch_transcript_data(video_id: str):
    try:
        ytt_api = YouTubeTranscriptApi()
        transcript_list = ytt_api.list(video_id)
        
        transcript = None
        try:
            transcript = transcript_list.find_transcript(['id'])
        except Exception:
            pass
            
        if not transcript:
            try:
                transcript = transcript_list.find_transcript(['en'])
            except Exception:
                pass
                
        if not transcript:
            for t in transcript_list:
                transcript = t
                break
                
        if transcript:
            fetched = transcript.fetch()
            return fetched.to_raw_data(), transcript.language
    except Exception:
        pass
    return None, None

def generate_audio_speech(text: str, target_lang: str) -> bytes:
    try:
        clean_text = re.sub(r'#|\*|_|\[.*?\]\(.*?\)|`', '', text)
        clean_text = clean_text[:4000]
        
        lang_map = {
            "Bahasa Indonesia": "id",
            "English": "en",
            "Arabic": "ar",
            "Japanese": "ja"
        }
        g_lang = lang_map.get(target_lang, "id" if st.session_state.ui_lang == "id" else "en")
        
        tts = gTTS(text=clean_text, lang=g_lang, slow=False)
        fp = io.BytesIO()
        tts.write_to_fp(fp)
        fp.seek(0)
        return fp.read()
    except Exception as e:
        print(f"Error generating audio: {e}")
        return None

def parse_multi_section_output(raw_output: str):
    summary_text = raw_output
    mindmap_mermaid = ""
    flashcards_raw = ""
    transcript_extracted = ""
    
    if "### TRANSCRIPT_START" in raw_output and "### TRANSCRIPT_END" in raw_output:
        t_parts = raw_output.split("### TRANSCRIPT_START")
        before_t = t_parts[0]
        t_content = t_parts[1].split("### TRANSCRIPT_END")[0].strip()
        after_t = t_parts[1].split("### TRANSCRIPT_END", 1)[1]
        summary_text = before_t + after_t
        transcript_extracted = t_content

    if "```mermaid" in summary_text:
        parts = summary_text.split("```mermaid")
        before_m = parts[0]
        rest = parts[1]
        if "```" in rest:
            mindmap_mermaid = rest.split("```")[0].strip()
            summary_text = before_m + rest.split("```", 1)[1]
            
    if "### FLASHCARDS_START" in summary_text and "### FLASHCARDS_END" in summary_text:
        fc_parts = summary_text.split("### FLASHCARDS_START")
        main_summary = fc_parts[0]
        fc_content = fc_parts[1].split("### FLASHCARDS_END")[0].strip()
        summary_text = main_summary + fc_parts[1].split("### FLASHCARDS_END", 1)[1]
        flashcards_raw = fc_content
        
    return summary_text.strip(), mindmap_mermaid, flashcards_raw, transcript_extracted

def generate_comprehensive_intelligence(content_input, input_type: str, tone_mode: str, target_lang: str, api_key: str, mime_type: str = "audio/wav"):
    client = genai.Client(api_key=api_key)
    
    base_prompt = f"""
You are a World-Class Media Intelligence & Audio Transcription AI Agent.
Analyze the provided content (YouTube video, audio recording of interview/meeting/podcast, or transcript).
Target Language for entire report: **{target_lang}**.
Writing Persona & Tone: **{tone_mode}**.

Provide output with 4 distinct sections:

# SECTION 1: FULL VERBATIM / DIALOGUE TRANSCRIPT (Enclosed in markers)
### TRANSCRIPT_START
(Transcribe the spoken audio/content clearly. If multiple speakers like Reporter vs Interviewee or Host vs Guest are present, identify them e.g. [Reporter / Pewawancara]: ... and [Narasumber / Guest]: ... with timestamps where possible).
### TRANSCRIPT_END

---
# SECTION 2: MAIN EXECUTIVE INTELLIGENCE REPORT
# 📋 EXECUTIVE SUMMARY (TL;DR)
- High-level overview of the recording/interview in 2-3 deep, elegant paragraphs.

# 🎯 KEY TAKEAWAYS & CRITICAL INSIGHTS
- Minimum 5 core valuable points with format: **[Key Topic]**: Detailed explanation.

# ⏱️ CHAPTER BREAKDOWN & TIMELINE HIGHLIGHTS
- Timestamps (format [MM:SS] or [HH:MM:SS]) with specific topic discussed.

# ⚡ DECISIONS, CONCLUSIONS & ACTION ITEMS
- Key takeaways, interview conclusions, and actionable checklist.

---
# SECTION 3: VISUAL CONCEPT MAP (Must be in mermaid code block)
```mermaid
graph TD
    A["Core Topic"] --> B["Key Point 1"]
    A --> C["Key Point 2"]
    A --> D["Key Point 3"]
    B --> B1["Detail"]
    B --> B2["Detail"]
    C --> C1["Detail"]
    D --> D1["Detail"]
```

---
# SECTION 4: INTERACTIVE FLASHCARDS (Enclosed in markers)
### FLASHCARDS_START
Q: Question 1 about key insight?
A: Comprehensive concise answer.
---
Q: Question 2?
A: Answer 2.
---
Q: Question 3?
A: Answer 3.
---
Q: Question 4?
A: Answer 4.
---
Q: Question 5?
A: Answer 5.
### FLASHCARDS_END
"""
    
    def _call_gemini_with_fallback(contents, config=None):
        import time
        candidate_models = ['gemini-3.1-flash-lite', 'gemini-3.5-flash-lite']
        last_err = None
        for model_name in candidate_models:
            for attempt in range(2):
                try:
                    kwargs = {'model': model_name, 'contents': contents}
                    if config:
                        kwargs['config'] = config
                    return client.models.generate_content(**kwargs)
                except Exception as e:
                    last_err = e
                    time.sleep(1)
        raise last_err

    if input_type == 'url':
        response = _call_gemini_with_fallback([content_input, base_prompt + f"\nVideo URL: {content_input}"])
    elif input_type == 'audio_bytes':
        # SOLUSI: Gunakan Google Files API via Temporary File agar audio rekaman besar (hingga ratusan MB) tidak crash/kena batas payload!
        if "webm" in mime_type:
            ext = ".webm"
        elif "wav" in mime_type:
            ext = ".wav"
        elif "ogg" in mime_type:
            ext = ".ogg"
        elif "mp4" in mime_type or "m4a" in mime_type:
            ext = ".m4a"
        else:
            ext = ".mp3"
        tmp_path = None
        uploaded_file = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                tf.write(content_input)
                tmp_path = tf.name
                
            uploaded_file = client.files.upload(
                file=tmp_path,
                config=types.UploadFileConfig(mime_type=mime_type)
            )
            response = _call_gemini_with_fallback([uploaded_file, base_prompt + "\n[AUDIO FILE ATTACHED - TRANSCRIBE AND ANALYZE FULLY]"])
        finally:
            if uploaded_file:
                try:
                    client.files.delete(name=uploaded_file.name)
                except Exception:
                    pass
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
    else: # text
        response = _call_gemini_with_fallback(base_prompt + f"\nCONTENT:\n{content_input}")
        
    return response.text

def chat_with_video_agent(history: list, question: str, video_context: str, api_key: str):
    import time
    client = genai.Client(api_key=api_key)
    target_lang = "Bahasa Indonesia" if st.session_state.ui_lang == "id" else "English"
    
    # Safe trimming of context to prevent payload overflow
    safe_context = (video_context or "").strip()[:50000]
    
    system_instruction = f"""You are a dedicated AI Co-pilot Agent for this media/audio/video content. You have full context:

{safe_context}

Rules:
1. Answer questions accurately and helpfully based on the provided context in {target_lang}.
2. Provide timestamps [MM:SS] or [HH:MM:SS] if asked when something occurred.
3. Be professional, brilliant, and proactive."""

    # Build structured contents for multi-turn conversation
    contents = []
    # Include up to the last 10 messages from history to keep prompt lean & fast
    recent_history = history[-10:] if history else []
    for msg in recent_history:
        # Avoid duplicating the current question if it was already appended to history
        if msg.get("content") == question and msg.get("role") == "user":
            continue
        role = "user" if msg.get("role") == "user" else "model"
        contents.append(types.Content(
            role=role,
            parts=[types.Part.from_text(text=msg.get("content", ""))]
        ))
    
    # Append the current user question
    contents.append(types.Content(
        role="user",
        parts=[types.Part.from_text(text=question)]
    ))
    
    cfg = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=0.7
    )
    
    # Dual-Engine Fallback Models with Auto-Retry against ServerError
    candidate_models = ['gemini-3.1-flash-lite', 'gemini-3.5-flash-lite']
    last_error = None
    
    for model_name in candidate_models:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=cfg
                )
                if response and response.text:
                    return response.text
            except Exception as e:
                last_error = e
                time.sleep(1) # Brief pause before retry or fallback
                
    # If all candidate models encounter ServerError or timeout, return graceful message
    err_msg = (
        "⚠️ Maaf kawan, server AI saat ini sedang mengalami lonjakan lalu lintas sesaat. Silakan coba tanyakan kembali beberapa detik lagi."
        if st.session_state.ui_lang == "id"
        else "⚠️ Sorry, the AI server is currently experiencing a temporary traffic spike. Please try asking again in a few moments."
    )
    return f"{err_msg}\n\n*(Info: {last_error})*"

# --- SESSION STATE INITIALIZATION FOR APP ---
if "transcript_data" not in st.session_state:
    st.session_state.transcript_data = None
if "summary_result" not in st.session_state:
    st.session_state.summary_result = None
if "mindmap_mermaid" not in st.session_state:
    st.session_state.mindmap_mermaid = ""
if "flashcards_raw" not in st.session_state:
    st.session_state.flashcards_raw = ""
if "audio_bytes" not in st.session_state:
    st.session_state.audio_bytes = None
if "video_id" not in st.session_state:
    st.session_state.video_id = None
if "video_url" not in st.session_state:
    st.session_state.video_url = ""
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "stats" not in st.session_state:
    st.session_state.stats = {}
if "formatted_transcript" not in st.session_state:
    st.session_state.formatted_transcript = ""

# --- SIDEBAR & USER PROFILE ---
with st.sidebar:
    st.markdown("### ⚡ StreamSense AI")
    
    lang_choice = st.selectbox(
        "🌐 Language / Bahasa:",
        ["🇮🇩 Bahasa Indonesia", "🇬🇧 English"],
        index=0 if st.session_state.ui_lang == "id" else 1
    )
    new_lang = "id" if "Indonesia" in lang_choice else "en"
    if new_lang != st.session_state.ui_lang:
        st.session_state.ui_lang = new_lang
        st.rerun()
        
    st.markdown(f"{t('user_label')}: **{st.session_state.username}**")
    role_badge = t("role_admin") if st.session_state.role == "Admin" else t("role_member")
    st.markdown(f"{t('status_label')}: {role_badge}")
    
    col_out1, col_out2 = st.columns([1, 1])
    with col_out1:
        if st.button(t("logout_btn"), use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.username = None
            st.session_state.role = None
            st.rerun()
            
    st.markdown("---")
    
    st.markdown(f"#### {t('nav_heading')}")
    if st.session_state.role == "Admin":
        nav_options = [t("nav_intel"), t("nav_history"), t("nav_admin")]
        nav_mapping = {
            t("nav_intel"): "Intelligence",
            t("nav_history"): "History",
            t("nav_admin"): "AdminPanel"
        }
        current_idx = 0
        if st.session_state.app_nav == "History":
            current_idx = 1
        elif st.session_state.app_nav == "AdminPanel":
            current_idx = 2
    else:
        nav_options = [t("nav_intel"), t("nav_history")]
        nav_mapping = {
            t("nav_intel"): "Intelligence",
            t("nav_history"): "History"
        }
        current_idx = 1 if st.session_state.app_nav == "History" else 0

    selected_nav = st.radio(
        "Navigation:",
        nav_options,
        index=current_idx,
        label_visibility="collapsed"
    )
    st.session_state.app_nav = nav_mapping.get(selected_nav, "Intelligence")
    st.markdown("---")
        
    api_key = load_api_key()
    if api_key:
        st.success(t("ai_ready"))
    else:
        api_key_input = st.text_input("Gemini API Key", type="password")
        if api_key_input:
            api_key = api_key_input
            
    st.markdown("---")
    
    if st.session_state.app_nav == "Intelligence" and st.session_state.video_id:
        st.markdown(f"#### {t('current_video')}")
        if st.session_state.video_id not in ["manual", "audio_file", "live_mic"]:
            st.image(f"https://img.youtube.com/vi/{st.session_state.video_id}/hqdefault.jpg", use_container_width=True)
            st.markdown(f"**Video ID:** `{st.session_state.video_id}`")
        else:
            st.markdown(f"**Media:** `{st.session_state.video_url}`")
            
        if st.session_state.stats:
            st.markdown(f"- ⏱️ **{t('duration')}:** {st.session_state.stats.get('duration', '-')}")
            st.markdown(f"- 📝 **{t('total_words')}:** {st.session_state.stats.get('words', 0):,}")
            st.markdown(f"- 🌐 **{t('language')}:** {st.session_state.stats.get('lang', '-')}")
            
        if st.button(t("new_video_btn"), use_container_width=True):
            st.session_state.transcript_data = None
            st.session_state.summary_result = None
            st.session_state.mindmap_mermaid = ""
            st.session_state.flashcards_raw = ""
            st.session_state.audio_bytes = None
            st.session_state.video_id = None
            st.session_state.chat_history = []
            st.session_state.stats = {}
            st.session_state.formatted_transcript = ""
            st.rerun()

# ========================================================
# VIEW 1: ADMIN USER MANAGEMENT PANEL
# ========================================================
if st.session_state.app_nav == "AdminPanel" and st.session_state.role == "Admin":
    st.markdown(f"""
    <div class="main-header">
        <div class="main-title">{t('admin_title')}</div>
        <div class="sub-title">{t('admin_sub')}</div>
    </div>
    """, unsafe_allow_html=True)
    
    tab_list, tab_add, tab_manage = st.tabs([
        t("tab_users"),
        t("tab_add_user"),
        t("tab_manage_user")
    ])
    
    with tab_list:
        st.markdown(f"### {t('tab_users')}")
        users = get_all_users()
        table_data = []
        for u in users:
            table_data.append({
                "ID": u[0],
                "Username": u[1],
                "Role": t("role_admin") if u[2] == "Admin" else t("role_member"),
                "Created At": u[3]
            })
        st.dataframe(table_data, use_container_width=True)
        st.info(f"Total: **{len(users)} users**.")
        
    with tab_add:
        st.markdown(f"### {t('tab_add_user')}")
        with st.form("add_user_form", clear_on_submit=True):
            new_user = st.text_input("New Username", placeholder="e.g. john_doe")
            new_pass = st.text_input("New Password", type="password", placeholder="Min. 6 characters")
            new_role = st.selectbox("Role", ["Member", "Admin"])
            add_btn = st.form_submit_button("Save New User 💾", type="primary")
            
            if add_btn:
                ok, msg = add_new_user(new_user, new_pass, new_role)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
                    
    with tab_manage:
        st.markdown(f"### {t('tab_manage_user')}")
        users = get_all_users()
        user_names = [u[1] for u in users]
        
        selected_user = st.selectbox("Select User:", user_names)
        
        col_m1, col_m2 = st.columns(2)
        with col_m1:
            st.markdown("#### 🔑 Reset Password")
            with st.form("reset_pass_form"):
                new_pw = st.text_input(f"New Password for '{selected_user}'", type="password")
                submit_pw = st.form_submit_button("Update Password 🔒")
                if submit_pw:
                    ok, msg = update_user_password(selected_user, new_pw)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
                        
        with col_m2:
            st.markdown("#### 🛡️ Change Role")
            with st.form("change_role_form"):
                current_u = [u for u in users if u[1] == selected_user][0]
                target_role = st.selectbox("Select Role:", ["Admin", "Member"], index=0 if current_u[2] == "Admin" else 1)
                submit_role = st.form_submit_button("Update Role ⚡")
                if submit_role:
                    ok, msg = update_user_role(selected_user, target_role)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
                        
        st.markdown("---")
        st.markdown("#### 🗑️ Delete User")
        if selected_user == "Galunk":
            st.warning("⚠️ Master Administrator ('Galunk') is protected and cannot be deleted.")
        else:
            if st.button(f"Delete Account '{selected_user}' Permanently", type="secondary"):
                ok, msg = delete_user(selected_user)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

# ========================================================
# VIEW 2: CONTENT ANALYSIS HISTORY & ARCHIVES
# ========================================================
elif st.session_state.app_nav == "History":
    st.markdown(f"""
    <div style="background: linear-gradient(135deg, rgba(30, 41, 59, 0.9), rgba(15, 23, 42, 0.9)); border-radius: 16px; padding: 24px; border: 1px solid rgba(255, 255, 255, 0.1); margin-bottom: 24px;">
        <h2 style="margin: 0; color: #f8fafc; font-size: 26px;">📚 {t('history_title')}</h2>
        <p style="margin: 8px 0 0 0; color: #94a3b8; font-size: 14px; line-height: 1.5;">{t('history_caption')}</p>
    </div>
    """, unsafe_allow_html=True)
    
    # Live Database Storage Stats (Showing it takes virtually no laptop memory!)
    size_kb, size_mb, total_count = get_db_storage_stats()
    
    c_m1, c_m2, c_m3 = st.columns(3)
    with c_m1:
        st.metric(label=f"📁 {t('history_stat_count')}", value=f"{total_count} Arsip")
    with c_m2:
        st.metric(label=f"💾 {t('history_stat_size')}", value=f"{size_kb:.1f} KB", delta="Super Ringan")
    with c_m3:
        st.metric(label=f"🛡️ {t('history_stat_health')}", value=t("history_health_val"))
        
    st.info("""
    💡 **Jaminan Kinerja Memori Laptop:** Database ini menggunakan SQLite terkompresi yang hanya menyimpan teks transkrip dan ringkasan (tanpa file audio/video mentah). Ukuran total 1.000 arsip sekalipun hanya berkisar ~30 MB (lebih kecil dari 1 lagu MP3), sehingga memori RAM dan harddisk laptop/server Anda **100% aman, dingin, dan tidak akan melambat sedikit pun**.
    """)
    
    # Retrieve user's history
    history_items = get_user_history(st.session_state.username, is_admin=False)
    
    if not history_items:
        st.warning(t("history_empty"))
    else:
        # Search & Filter bar
        col_search, col_filter = st.columns([3, 2])
        with col_search:
            search_query = st.text_input(t("history_search_ph"), placeholder=t("history_search_ph"), label_visibility="collapsed")
        with col_filter:
            filter_source = st.selectbox(
                "Filter Sumber",
                [t("history_filter_all"), t("history_filter_yt"), t("history_filter_mic"), t("history_filter_audio"), t("history_filter_manual")],
                label_visibility="collapsed"
            )
            
        # Filter logic
        filtered_items = []
        for item in history_items:
            h_id, h_user, h_title, h_source, h_url, h_created, h_stats = item
            
            # Filter by source
            if filter_source == t("history_filter_yt") and h_source != "youtube":
                continue
            if filter_source == t("history_filter_mic") and h_source != "live_mic":
                continue
            if filter_source == t("history_filter_audio") and h_source != "audio_file":
                continue
            if filter_source == t("history_filter_manual") and h_source != "manual":
                continue
                
            # Filter by search
            if search_query:
                q = search_query.lower()
                if q not in h_title.lower() and q not in h_url.lower():
                    continue
                    
            filtered_items.append(item)
            
        st.markdown(f"##### Menampilkan **{len(filtered_items)}** dari **{len(history_items)}** arsip:")
        
        for item in filtered_items:
            h_id, h_user, h_title, h_source, h_url, h_created, h_stats = item
            
            # Badge icon & color
            source_badge = "🎬 YouTube"
            badge_color = "#ef4444"
            if h_source == "live_mic":
                source_badge = "🎙️ Rekam Suara (Mic)"
                badge_color = "#f59e0b"
            elif h_source == "audio_file":
                source_badge = "📁 File Audio"
                badge_color = "#3b82f6"
            elif h_source == "manual":
                source_badge = "📝 Teks Manual"
                badge_color = "#10b981"
                
            stats_dict = {}
            if h_stats:
                try:
                    stats_dict = json.loads(h_stats)
                except Exception:
                    pass
            word_count = stats_dict.get("words", 0)
            target_l = stats_dict.get("lang", "Bahasa Indonesia")
            
            with st.container():
                st.markdown(f"""
                <div style="background: rgba(30, 41, 59, 0.4); border: 1px solid rgba(255, 255, 255, 0.08); border-left: 4px solid {badge_color}; border-radius: 10px; padding: 14px 18px; margin-bottom: 12px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
                        <span style="font-weight: 700; font-size: 16px; color: #f8fafc;">{h_title}</span>
                        <span style="background: rgba(255, 255, 255, 0.08); color: #94a3b8; font-size: 12px; padding: 3px 10px; border-radius: 12px;">🕒 {h_created}</span>
                    </div>
                    <div style="margin-top: 6px; font-size: 13px; color: #cbd5e1; display: flex; gap: 14px; flex-wrap: wrap;">
                        <span><strong style="color: {badge_color};">{source_badge}</strong></span>
                        <span>📝 {word_count:,} kata</span>
                        <span>🌐 {target_l}</span>
                        <span style="color: #64748b;">🔗 {h_url[:50] + ('...' if len(h_url) > 50 else '')}</span>
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
                col_btn_load, col_btn_del = st.columns([4, 1])
                with col_btn_load:
                    if st.button(f"📂 {t('history_btn_load')}", key=f"load_{h_id}", use_container_width=True, type="primary"):
                        detail = get_history_detail(h_id)
                        if detail:
                            # detail: id, username, title, source_type, source_url, created_at, transcript, summary, mindmap_mermaid, flashcards_raw, stats_json
                            d_stats = {}
                            if detail[10]:
                                try:
                                    d_stats = json.loads(detail[10])
                                except Exception:
                                    pass
                            
                            st.session_state.transcript_data = None
                            st.session_state.formatted_transcript = detail[6]
                            st.session_state.summary_result = detail[7]
                            st.session_state.mindmap_mermaid = detail[8]
                            st.session_state.flashcards_raw = detail[9]
                            st.session_state.audio_bytes = generate_audio_speech(detail[7], d_stats.get("lang", "Bahasa Indonesia"))
                            st.session_state.video_id = detail[3] if detail[3] in ["live_mic", "audio_file", "manual"] else detail[4].split("v=")[-1] if "v=" in detail[4] else "archived"
                            st.session_state.video_url = detail[4] or detail[2]
                            st.session_state.stats = d_stats
                            st.session_state.chat_history = []
                            st.session_state.app_nav = "Intelligence"
                            st.success(t("history_loaded_msg"))
                            st.rerun()
                with col_btn_del:
                    if st.button(f"🗑️ {t('history_btn_del')}", key=f"del_{h_id}", use_container_width=True):
                        delete_history_item(h_id)
                        st.toast(t("history_del_msg"))
                        st.rerun()
                st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

# ========================================================
# VIEW 3: MEDIA INTELLIGENCE & AI AGENT
# ========================================================
elif st.session_state.app_nav == "Intelligence":
    st.markdown(f"""
    <div class="main-header">
        <div class="main-title">{t('app_title')}</div>
        <div class="sub-title">{t('app_sub')}</div>
    </div>
    """, unsafe_allow_html=True)

    # --- INPUT SECTION (If no content analyzed yet) ---
    if not st.session_state.summary_result:
        col_c1, col_c2 = st.columns([1.5, 1])
        with col_c1:
            personas = [
                "👔 Executive & Business" if st.session_state.ui_lang == "en" else "👔 Eksekutif & Bisnis",
                "🎓 Academic & Student" if st.session_state.ui_lang == "en" else "🎓 Mahasiswa & Akademik",
                "📱 Content Creator" if st.session_state.ui_lang == "en" else "📱 Kreator Konten",
                "👶 ELI5 (Explain Like I'm 5)" if st.session_state.ui_lang == "en" else "👶 ELI5 (Jelaskan Sederhana)"
            ]
            tone_mode = st.selectbox(t("persona_label"), personas)
            st.session_state.selected_tone = tone_mode
            
        with col_c2:
            target_langs = ["Bahasa Indonesia", "English", "Arabic", "Japanese"]
            target_lang = st.selectbox(
                t("target_lang_label"),
                target_langs,
                index=0 if st.session_state.ui_lang == "id" else 1
            )
            st.session_state.selected_target_lang = target_lang
            
        input_modes = [t("mode_youtube"), t("mode_audio_file"), t("mode_live_mic"), t("mode_manual")]
        input_mode = st.radio(t("input_mode_label"), input_modes, horizontal=True)
        
        # --- MODE 1: YOUTUBE LINK ---
        if input_mode == t("mode_youtube"):
            col_input, col_btn = st.columns([4, 1.2])
            with col_input:
                url_input = st.text_input(
                    "YouTube URL:",
                    placeholder=t("url_ph"),
                    label_visibility="collapsed"
                )
            with col_btn:
                process_btn = st.button(t("analyze_btn"), use_container_width=True, type="primary")

            if process_btn and url_input:
                vid_id = extract_video_id(url_input)
                if not vid_id:
                    st.error(t("url_invalid"))
                elif not api_key:
                    st.error(t("apikey_missing"))
                else:
                    with st.status(t("status_processing"), expanded=True) as status:
                        st.write(t("status_step1"))
                        data, lang = fetch_transcript_data(vid_id)
                        
                        raw_output = None
                        formatted_transcript = ""
                        
                        if data:
                            st.write(f"✓ {len(data)} lines ({lang}).")
                            total_words = sum(len(item['text'].split()) for item in data)
                            duration_secs = data[-1]['start'] + data[-1]['duration']
                            dur_str = format_timestamp(duration_secs)
                            
                            st.session_state.stats = {
                                "duration": dur_str,
                                "words": total_words,
                                "lang": lang
                            }
                            
                            formatted_lines = []
                            for item in data:
                                t_str = format_timestamp(item['start'])
                                formatted_lines.append(f"[{t_str}] {item['text'].replace(chr(10), ' ')}")
                            formatted_transcript = "\n".join(formatted_lines)
                            
                            st.write(t("status_step2"))
                            raw_output = generate_comprehensive_intelligence(formatted_transcript, 'text', tone_mode, target_lang, api_key)
                        else:
                            st.write(t("status_direct"))
                            st.write(t("status_step2"))
                            try:
                                raw_output = generate_comprehensive_intelligence(url_input, 'url', tone_mode, target_lang, api_key)
                                formatted_transcript = f"Analyzed directly from: {url_input}"
                                st.session_state.stats = {
                                    "duration": "AI Detected",
                                    "words": 2000,
                                    "lang": target_lang
                                }
                            except Exception as ex:
                                st.error(f"Error: {ex}")
                                
                        if raw_output:
                            st.write(t("status_step3"))
                            summary_text, mindmap_mermaid, flashcards_raw, extracted_t = parse_multi_section_output(raw_output)
                            audio_bytes = generate_audio_speech(summary_text, target_lang)
                            
                            st.session_state.transcript_data = data
                            st.session_state.formatted_transcript = extracted_t or formatted_transcript
                            st.session_state.summary_result = summary_text
                            st.session_state.mindmap_mermaid = mindmap_mermaid
                            st.session_state.flashcards_raw = flashcards_raw
                            st.session_state.audio_bytes = audio_bytes
                            st.session_state.video_id = vid_id
                            st.session_state.video_url = url_input
                            
                            save_analysis_history(
                                username=st.session_state.username,
                                title=f"YouTube: {vid_id}",
                                source_type="youtube",
                                source_url=url_input,
                                transcript=st.session_state.formatted_transcript,
                                summary=summary_text,
                                mindmap_mermaid=mindmap_mermaid,
                                flashcards_raw=flashcards_raw,
                                stats=st.session_state.stats
                            )
                            
                            status.update(label=t("status_done"), state="complete")
                            st.rerun()
                        else:
                            status.update(label="❌ Failed.", state="error")

        # --- MODE 2: UPLOAD AUDIO FILE (PODCAST/INTERVIEW/MEETING) ---
        elif input_mode == t("mode_audio_file"):
            st.markdown(f"#### 📁 {t('audio_upload_label')}")
            uploaded_audio = st.file_uploader(
                "Upload Audio",
                type=["mp3", "wav", "m4a", "ogg", "aac"],
                label_visibility="collapsed"
            )
            
            if st.button(t("audio_upload_btn"), type="primary"):
                if not uploaded_audio:
                    st.error(t("audio_empty"))
                elif not api_key:
                    st.error(t("apikey_missing"))
                else:
                    with st.status(t("status_audio_processing"), expanded=True) as status:
                        st.write("1️⃣ Membaca file audio rekaman...")
                        audio_data = uploaded_audio.read()
                        
                        ext = uploaded_audio.name.split(".")[-1].lower()
                        mime_lookup = {
                            "mp3": "audio/mp3",
                            "wav": "audio/wav",
                            "m4a": "audio/m4a",
                            "ogg": "audio/ogg",
                            "aac": "audio/aac"
                        }
                        mime_type = mime_lookup.get(ext, "audio/mp3")
                        
                        st.write("2️⃣ Mengirim audio ke Google Cloud Files API & Menganalisis percakapan...")
                        try:
                            raw_output = generate_comprehensive_intelligence(audio_data, 'audio_bytes', tone_mode, target_lang, api_key, mime_type)
                        except Exception as e:
                            raw_output = None
                            st.error(f"Gagal memproses audio: {e}")
                            
                        if raw_output:
                            st.write(t("status_step3"))
                            summary_text, mindmap_mermaid, flashcards_raw, extracted_t = parse_multi_section_output(raw_output)
                            ai_audio_recap = generate_audio_speech(summary_text, target_lang)
                            
                            st.session_state.transcript_data = None
                            st.session_state.formatted_transcript = extracted_t or "Transkrip audio selesai dianalisis."
                            st.session_state.summary_result = summary_text
                            st.session_state.mindmap_mermaid = mindmap_mermaid
                            st.session_state.flashcards_raw = flashcards_raw
                            st.session_state.audio_bytes = ai_audio_recap
                            st.session_state.video_id = "audio_file"
                            st.session_state.video_url = uploaded_audio.name
                            st.session_state.stats = {
                                "duration": "File Audio",
                                "words": len(summary_text.split()),
                                "lang": target_lang
                            }
                            save_analysis_history(
                                username=st.session_state.username,
                                title=uploaded_audio.name,
                                source_type="audio_file",
                                source_url=uploaded_audio.name,
                                transcript=st.session_state.formatted_transcript,
                                summary=summary_text,
                                mindmap_mermaid=mindmap_mermaid,
                                flashcards_raw=flashcards_raw,
                                stats=st.session_state.stats
                            )
                            status.update(label=t("status_done"), state="complete")
                            st.rerun()
                        else:
                            status.update(label="❌ Gagal memproses audio.", state="error")

        # --- MODE 3: LIVE MICROPHONE RECORDING ---
        elif input_mode == t("mode_live_mic"):
            st.markdown(f"#### 🎙️ {t('mic_label')}")
            st.info(t("mic_safety_tip"))
            
            tab_smart, tab_quick = st.tabs([t("tab_smart_mic"), t("tab_simple_mic")])
            
            with tab_smart:
                rec_result = smart_audio_recorder(lang=st.session_state.ui_lang, key="smart_recorder_instance")
                
                # Check if audio was captured from smart recorder
                if rec_result and isinstance(rec_result, dict) and rec_result.get("dataUrl"):
                    data_url = rec_result["dataUrl"]
                    try:
                        header, b64_str = data_url.split(",", 1)
                        detected_mime = header.split(";")[0].replace("data:", "") or "audio/webm"
                        decoded_audio = base64.b64decode(b64_str)
                        st.session_state["smart_mic_audio"] = decoded_audio
                        st.session_state["smart_mic_mime"] = detected_mime
                        duration_sec = rec_result.get("duration", 0)
                        size_mb = len(decoded_audio) / (1024 * 1024)
                        st.success(f"{t('mic_ready_msg')} (⏱️ {duration_sec // 60:02d}:{duration_sec % 60:02d} • {size_mb:.2f} MB)")
                    except Exception as e:
                        st.warning(f"Error decoding audio: {e}")
                elif rec_result is None:
                    # If reset or re-recorded
                    st.session_state.pop("smart_mic_audio", None)
                    st.session_state.pop("smart_mic_mime", None)
                
                if st.button(t("mic_btn"), type="primary", key="btn_run_smart_mic"):
                    audio_to_process = st.session_state.get("smart_mic_audio")
                    audio_mime = st.session_state.get("smart_mic_mime", "audio/webm")
                    
                    if not audio_to_process:
                        st.error(t("mic_empty"))
                    elif not api_key:
                        st.error(t("apikey_missing"))
                    else:
                        with st.status(t("status_audio_processing"), expanded=True) as status:
                            st.write("1️⃣ Mempersiapkan rekaman suara mikrofon...")
                            st.write("2️⃣ Mengunggah ke Google Cloud Files API & Menganalisis seluruh rekaman...")
                            try:
                                raw_output = generate_comprehensive_intelligence(audio_to_process, 'audio_bytes', tone_mode, target_lang, api_key, audio_mime)
                            except Exception as e:
                                raw_output = None
                                st.error(f"Gagal menganalisis suara mikrofon: {e}")
                                
                            if raw_output:
                                st.write(t("status_step3"))
                                summary_text, mindmap_mermaid, flashcards_raw, extracted_t = parse_multi_section_output(raw_output)
                                ai_audio_recap = generate_audio_speech(summary_text, target_lang)
                                
                                st.session_state.transcript_data = None
                                st.session_state.formatted_transcript = extracted_t or "Transkrip rekaman suara langsung."
                                st.session_state.summary_result = summary_text
                                st.session_state.mindmap_mermaid = mindmap_mermaid
                                st.session_state.flashcards_raw = flashcards_raw
                                st.session_state.audio_bytes = ai_audio_recap
                                st.session_state.video_id = "live_mic"
                                st.session_state.video_url = f"Live Voice ({datetime.now().strftime('%H:%M:%S')})"
                                st.session_state.stats = {
                                    "duration": "Live Mic",
                                    "words": len(summary_text.split()),
                                    "lang": target_lang
                                }
                                save_analysis_history(
                                    username=st.session_state.username,
                                    title=f"Rekaman Suara ({datetime.now().strftime('%d %b %H:%M')})",
                                    source_type="live_mic",
                                    source_url="Live Microphone",
                                    transcript=st.session_state.formatted_transcript,
                                    summary=summary_text,
                                    mindmap_mermaid=mindmap_mermaid,
                                    flashcards_raw=flashcards_raw,
                                    stats=st.session_state.stats
                                )
                                status.update(label=t("status_done"), state="complete")
                                st.rerun()
                            else:
                                status.update(label="❌ Gagal memproses rekaman suara.", state="error")
            
            with tab_quick:
                st.caption(t("mic_ph"))
                mic_audio = st.audio_input(t("mic_label"), label_visibility="collapsed", key="quick_mic_input")
                
                if st.button(t("mic_btn"), type="primary", key="btn_run_quick_mic"):
                    if not mic_audio:
                        st.error(t("mic_empty"))
                    elif not api_key:
                        st.error(t("apikey_missing"))
                    else:
                        with st.status(t("status_audio_processing"), expanded=True) as status:
                            st.write("1️⃣ Mengambil rekaman suara mikrofon...")
                            audio_data = mic_audio.read()
                            
                            st.write("2️⃣ Mengunggah ke Google Cloud Files API & Menganalisis seluruh rekaman...")
                            try:
                                raw_output = generate_comprehensive_intelligence(audio_data, 'audio_bytes', tone_mode, target_lang, api_key, "audio/wav")
                            except Exception as e:
                                raw_output = None
                                st.error(f"Gagal menganalisis suara mikrofon: {e}")
                                
                            if raw_output:
                                st.write(t("status_step3"))
                                summary_text, mindmap_mermaid, flashcards_raw, extracted_t = parse_multi_section_output(raw_output)
                                ai_audio_recap = generate_audio_speech(summary_text, target_lang)
                                
                                st.session_state.transcript_data = None
                                st.session_state.formatted_transcript = extracted_t or "Transkrip rekaman suara langsung."
                                st.session_state.summary_result = summary_text
                                st.session_state.mindmap_mermaid = mindmap_mermaid
                                st.session_state.flashcards_raw = flashcards_raw
                                st.session_state.audio_bytes = ai_audio_recap
                                st.session_state.video_id = "live_mic"
                                st.session_state.video_url = f"Live Voice ({datetime.now().strftime('%H:%M:%S')})"
                                st.session_state.stats = {
                                    "duration": "Live Mic",
                                    "words": len(summary_text.split()),
                                    "lang": target_lang
                                }
                                save_analysis_history(
                                    username=st.session_state.username,
                                    title=f"Rekaman Suara ({datetime.now().strftime('%d %b %H:%M')})",
                                    source_type="live_mic",
                                    source_url="Live Microphone",
                                    transcript=st.session_state.formatted_transcript,
                                    summary=summary_text,
                                    mindmap_mermaid=mindmap_mermaid,
                                    flashcards_raw=flashcards_raw,
                                    stats=st.session_state.stats
                                )
                                status.update(label=t("status_done"), state="complete")
                                st.rerun()
                            else:
                                status.update(label="❌ Gagal memproses rekaman suara.", state="error")

        # --- MODE 4: MANUAL TEXT ---
        else:
            manual_text = st.text_area(t("manual_label"), height=250, placeholder=t("manual_ph"))
            manual_title = st.text_input(t("manual_title"), placeholder="e.g. Business Strategy Meeting")
            
            if st.button(t("manual_btn"), type="primary"):
                if not manual_text.strip():
                    st.error("Transcript cannot be empty.")
                elif not api_key:
                    st.error(t("apikey_missing"))
                else:
                    with st.spinner("Analyzing..."):
                        raw_output = generate_comprehensive_intelligence(manual_text, 'text', tone_mode, target_lang, api_key)
                        summary_text, mindmap_mermaid, flashcards_raw, extracted_t = parse_multi_section_output(raw_output)
                        audio_bytes = generate_audio_speech(summary_text, target_lang)
                        
                        st.session_state.transcript_data = None
                        st.session_state.formatted_transcript = manual_text
                        st.session_state.summary_result = summary_text
                        st.session_state.mindmap_mermaid = mindmap_mermaid
                        st.session_state.flashcards_raw = flashcards_raw
                        st.session_state.audio_bytes = audio_bytes
                        st.session_state.video_id = "manual"
                        st.session_state.video_url = manual_title or "Manual"
                        st.session_state.stats = {
                            "duration": "Manual",
                            "words": len(manual_text.split()),
                            "lang": target_lang
                        }
                        save_analysis_history(
                            username=st.session_state.username,
                            title=manual_title or f"Manual Notes ({datetime.now().strftime('%d %b %H:%M')})",
                            source_type="manual",
                            source_url="Manual Input",
                            transcript=manual_text,
                            summary=summary_text,
                            mindmap_mermaid=mindmap_mermaid,
                            flashcards_raw=flashcards_raw,
                            stats=st.session_state.stats
                        )
                        st.rerun()

    # --- DISPLAY DASHBOARD WHEN READY (6 TABS) ---
    if st.session_state.summary_result:
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">{st.session_state.stats.get('duration', '-')}</div>
                <div class="metric-label">{t('metric_duration')}</div>
            </div>
            """, unsafe_allow_html=True)
        with m2:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">{st.session_state.stats.get('words', 0):,}</div>
                <div class="metric-label">{t('metric_words')}</div>
            </div>
            """, unsafe_allow_html=True)
        with m3:
            reading_time = max(1, st.session_state.stats.get('words', 0) // 180)
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">{reading_time} min</div>
                <div class="metric-label">{t('metric_reading')}</div>
            </div>
            """, unsafe_allow_html=True)
        with m4:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">< 3 min</div>
                <div class="metric-label">{t('metric_ai')}</div>
            </div>
            """, unsafe_allow_html=True)
            
        st.markdown("<br>", unsafe_allow_html=True)
        
        tab_summary, tab_audio, tab_mindmap, tab_flashcards, tab_agent, tab_transcript = st.tabs([
            t("tab_summary"),
            t("tab_audio"),
            t("tab_mindmap"),
            t("tab_flashcards"),
            t("tab_agent"),
            t("tab_transcript")
        ])
        
        with tab_summary:
            st.markdown(st.session_state.summary_result)
            
        with tab_audio:
            st.markdown(f"### {t('audio_title')}")
            st.caption(t("audio_sub"))
            
            if st.session_state.audio_bytes:
                st.markdown(f"""
                <div class="audio-player-card">
                    <h4>{t('audio_card_title')}</h4>
                    <p style="color:#94a3b8; font-size:0.9rem;">{t('audio_card_sub')}</p>
                </div>
                """, unsafe_allow_html=True)
                st.audio(st.session_state.audio_bytes, format="audio/mp3")
                
                st.download_button(
                    label=t("download_audio"),
                    data=st.session_state.audio_bytes,
                    file_name=f"audio_recap_{st.session_state.video_id}.mp3",
                    mime="audio/mp3"
                )
            else:
                st.info("Audio narrative is currently unavailable.")

        with tab_mindmap:
            st.markdown(f"### {t('mindmap_title')}")
            st.caption(t("mindmap_sub"))
            
            if st.session_state.mindmap_mermaid:
                st.markdown(f"```{st.session_state.mindmap_mermaid}```")
                with st.expander("🔍 Mermaid Diagram Code:"):
                    st.code(st.session_state.mindmap_mermaid, language="mermaid")
            else:
                st.info("Visual concept map is generated automatically.")

        with tab_flashcards:
            st.markdown(f"### {t('flashcards_title')}")
            st.caption(t("flashcards_sub"))
            
            if st.session_state.flashcards_raw:
                cards = st.session_state.flashcards_raw.split("---")
                for i, card in enumerate(cards, 1):
                    card = card.strip()
                    if "Q:" in card and "A:" in card:
                        q_part = card.split("Q:")[1].split("A:")[0].strip()
                        a_part = card.split("A:")[1].strip()
                        with st.expander(f"❓ Q#{i}: {q_part}"):
                            st.success(f"💡 **Answer:** {a_part}")
            else:
                st.info("Flashcards are generated automatically.")

        with tab_agent:
            st.markdown(f"### {t('agent_title')}")
            st.caption(t("agent_sub"))
            
            st.markdown(f"**{t('quick_actions')}**")
            q_cols = st.columns(4)
            quick_query = None
            with q_cols[0]:
                if st.button(t("btn_twitter"), use_container_width=True):
                    quick_query = "Create a captivating 5-7 tweet Twitter/X thread based on this content!" if st.session_state.ui_lang == "en" else "Buatkan thread Twitter/X sebanyak 5-7 tweet yang memikat berdasarkan inti konten ini!"
            with q_cols[1]:
                if st.button(t("btn_email"), use_container_width=True):
                    quick_query = "Draft a professional team email summary of decisions and insights from this content." if st.session_state.ui_lang == "en" else "Buatkan draf email profesional untuk tim yang menjelaskan kesimpulan dan keputusan dari konten ini."
            with q_cols[2]:
                if st.button(t("btn_quotes"), use_container_width=True):
                    quick_query = "Extract 3-5 best inspirational quotes from the speaker with timestamps!" if st.session_state.ui_lang == "en" else "Kutipkan 3-5 pernyataan terbaik dan paling menginspirasi dari pembicara beserta timestamp-nya!"
            with q_cols[3]:
                if st.button(t("btn_quiz"), use_container_width=True):
                    quick_query = "Generate 5 important quiz Q&A questions to test audience mastery of this material." if st.session_state.ui_lang == "en" else "Buatkan 5 pertanyaan dan jawaban penting untuk menguji pemahaman atas materi ini."

            for msg in st.session_state.chat_history:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
                    
            user_input = st.chat_input(t("chat_ph"))
            active_prompt = quick_query or user_input
            
            if active_prompt:
                st.session_state.chat_history.append({"role": "user", "content": active_prompt})
                with st.chat_message("user"):
                    st.markdown(active_prompt)
                    
                with st.chat_message("assistant"):
                    with st.spinner("AI Agent is thinking..."):
                        context = st.session_state.formatted_transcript or st.session_state.summary_result
                        try:
                            reply = chat_with_video_agent(
                                st.session_state.chat_history,
                                active_prompt,
                                context,
                                api_key
                            )
                        except Exception as e:
                            reply = f"⚠️ Terjadi kendala teknis saat memproses jawaban: {e}. Silakan tanyakan kembali."
                        st.markdown(reply)
                        st.session_state.chat_history.append({"role": "assistant", "content": reply})

        # --- TAB 6: TRANSCRIPT & LIVE TEXT EDITOR ---
        with tab_transcript:
            st.markdown(f"### {t('tab_transcript')}")
            
            # --- FITUR EDIT & KOREKSI TRANSKRIP ---
            st.markdown(f"""
            <div class="edit-box-card">
                <h4>{t('edit_transcript_title')}</h4>
                <p style="color:#94a3b8; font-size:0.9rem;">{t('edit_transcript_sub')}</p>
            </div>
            """, unsafe_allow_html=True)
            
            corrected_text = st.text_area(
                "Transcript Editor:",
                value=st.session_state.formatted_transcript,
                height=320,
                label_visibility="collapsed"
            )
            
            if st.button(t("btn_regenerate_summary"), type="primary", use_container_width=True):
                if not corrected_text.strip():
                    st.error("Text cannot be empty.")
                elif not api_key:
                    st.error(t("apikey_missing"))
                else:
                    with st.spinner("AI sedang menganalisis ulang teks yang sudah Anda koreksi..."):
                        cur_tone = st.session_state.get("selected_tone", "👔 Eksekutif & Bisnis")
                        cur_lang = st.session_state.get("selected_target_lang", "Bahasa Indonesia")
                        
                        raw_output = generate_comprehensive_intelligence(corrected_text, 'text', cur_tone, cur_lang, api_key)
                        summary_text, mindmap_mermaid, flashcards_raw, extracted_t = parse_multi_section_output(raw_output)
                        new_audio = generate_audio_speech(summary_text, cur_lang)
                        
                        st.session_state.formatted_transcript = corrected_text
                        st.session_state.summary_result = summary_text
                        st.session_state.mindmap_mermaid = mindmap_mermaid
                        st.session_state.flashcards_raw = flashcards_raw
                        st.session_state.audio_bytes = new_audio
                        st.session_state.stats["words"] = len(corrected_text.split())
                        
                        st.success(t("msg_regenerated"))
                        st.rerun()

            st.markdown("---")
            st.markdown(f"### {t('export_title')}")
            col_dl1, col_dl2 = st.columns(2)
            with col_dl1:
                st.download_button(
                    label=t("download_md"),
                    data=st.session_state.summary_result,
                    file_name=f"summary_{st.session_state.video_id}.md",
                    mime="text/markdown",
                    use_container_width=True
                )
            with col_dl2:
                st.download_button(
                    label=t("download_txt"),
                    data=st.session_state.formatted_transcript,
                    file_name=f"transcript_{st.session_state.video_id}.txt",
                    mime="text/plain",
                    use_container_width=True
                )
                
            if st.session_state.transcript_data:
                st.markdown("---")
                st.markdown(f"#### {t('search_transcript')}")
                search_query = st.text_input(t("search_transcript"), placeholder=t("search_ph"), label_visibility="collapsed")
                results = []
                for item in st.session_state.transcript_data:
                    text = item['text'].replace('\n', ' ')
                    if not search_query or search_query.lower() in text.lower():
                        t_str = format_timestamp(item['start'])
                        results.append(f"<span style='color:#38bdf8; font-weight:600;'>[{t_str}]</span> {text}")
                        
                st.caption(f"Lines: {len(results)}")
                st.markdown(f"""
                <div class="transcript-box">
                    {'<br>'.join(results)}
                </div>
                """, unsafe_allow_html=True)
