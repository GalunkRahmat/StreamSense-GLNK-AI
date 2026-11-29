import os
import re
import sys
import io
import sqlite3
import hashlib
from datetime import datetime, timedelta
import streamlit as st
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound
from gtts import gTTS

# --- DATABASE & AUTHENTICATION SYSTEM ---
DB_FILE = "users.db"

def hash_password(password: str) -> str:
    """Mengenkripsi password menggunakan SHA-256"""
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def init_db():
    """Inisialisasi database SQLite dan membuat akun Administrator default"""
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
        return False, "Username dan password tidak boleh kosong."
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO users (username, password_hash, role, created_at)
        VALUES (?, ?, ?, ?)
        """, (username, hash_password(password), role, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
        return True, f"User '{username}' berhasil ditambahkan!"
    except sqlite3.IntegrityError:
        conn.close()
        return False, f"Username '{username}' sudah terdaftar."

def delete_user(username):
    if username == "Galunk":
        return False, "Akun Administrator Utama (Galunk) tidak dapat dihapus!"
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE username = ?", (username,))
    conn.commit()
    conn.close()
    return True, f"User '{username}' berhasil dihapus."

def update_user_password(username, new_password):
    if not new_password:
        return False, "Password baru tidak boleh kosong."
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET password_hash = ? WHERE username = ?", (hash_password(new_password), username))
    conn.commit()
    conn.close()
    return True, f"Password untuk '{username}' berhasil diperbarui."

def update_user_role(username, new_role):
    if username == "Galunk" and new_role != "Admin":
        return False, "Role Administrator Utama tidak dapat diubah."
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET role = ? WHERE username = ?", (new_role, username))
    conn.commit()
    conn.close()
    return True, f"Role user '{username}' diubah menjadi '{new_role}'."

init_db()

# --- STREAMLIT CONFIG & STYLING ---
st.set_page_config(
    page_title="StreamSense AI - Ultimate Video Intelligence",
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
    
    .flashcard {
        background: rgba(30, 41, 59, 0.9);
        border-left: 5px solid #38bdf8;
        border-radius: 12px;
        padding: 1.2rem;
        margin-bottom: 1rem;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
    }
    
    .audio-player-card {
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.9), rgba(15, 23, 42, 0.9));
        border: 1px solid rgba(56, 189, 248, 0.3);
        border-radius: 18px;
        padding: 1.5rem;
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

# --- SESSION STATE INITIALIZATION ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "username" not in st.session_state:
    st.session_state.username = None
if "role" not in st.session_state:
    st.session_state.role = None
if "app_nav" not in st.session_state:
    st.session_state.app_nav = "Intelligence"

# --- LOGIN SCREEN IF NOT AUTHENTICATED ---
if not st.session_state.logged_in:
    col_l1, col_l2, col_l3 = st.columns([1, 1.3, 1])
    with col_l2:
        st.markdown("""
        <div style="text-align: center; margin-top: 2rem; margin-bottom: 1.5rem;">
            <div style="font-size: 3rem; margin-bottom: 0.5rem;">⚡</div>
            <h1 style="font-size: 2.2rem; font-weight: 800; background: linear-gradient(90deg, #38bdf8, #818cf8); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">StreamSense AI</h1>
            <p style="color: #94a3b8; font-size: 0.95rem;">Platform Intelijen Video & AI Agent Terlengkap.</p>
        </div>
        """, unsafe_allow_html=True)
        
        with st.form("login_form", clear_on_submit=False):
            st.markdown("### 🔐 Masuk ke Akun")
            input_username = st.text_input("Username", placeholder="Masukkan username Anda")
            input_password = st.text_input("Password", type="password", placeholder="Masukkan password Anda")
            submit_btn = st.form_submit_button("Masuk Sekarang 🚀", use_container_width=True, type="primary")
            
            if submit_btn:
                if not input_username or not input_password:
                    st.error("⚠️ Username dan password wajib diisi!")
                else:
                    success, role = authenticate_user(input_username, input_password)
                    if success:
                        st.session_state.logged_in = True
                        st.session_state.username = input_username
                        st.session_state.role = role
                        st.success(f"Selamat datang kembali, {input_username}!")
                        st.rerun()
                    else:
                        st.error("❌ Username atau password salah. Silakan coba lagi.")
                        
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

def generate_audio_speech(text: str, lang_code: str = 'id') -> bytes:
    """Mengubah teks ringkasan menjadi audio MP3 suara AI menggunakan gTTS"""
    try:
        # Bersihkan format markdown sebelum dibaca oleh AI
        clean_text = re.sub(r'#|\*|_|\[.*?\]\(.*?\)|`', '', text)
        clean_text = clean_text[:4000] # Batasi untuk narasi audio ~3-5 menit
        
        # Mapping bahasa
        lang_map = {
            "Bahasa Indonesia": "id",
            "English": "en",
            "Arabic": "ar",
            "Japanese": "ja"
        }
        g_lang = lang_map.get(lang_code, "id")
        
        tts = gTTS(text=clean_text, lang=g_lang, slow=False)
        fp = io.BytesIO()
        tts.write_to_fp(fp)
        fp.seek(0)
        return fp.read()
    except Exception as e:
        print(f"Error generating audio: {e}")
        return None

def parse_multi_section_output(raw_output: str):
    """Memisahkan Rangkuman Utama, Mind Map Mermaid, dan Flashcards dari respons AI"""
    summary_text = raw_output
    mindmap_mermaid = ""
    flashcards_raw = ""
    
    # Ekstrak Mindmap
    if "```mermaid" in raw_output:
        parts = raw_output.split("```mermaid")
        summary_text = parts[0]
        rest = parts[1]
        if "```" in rest:
            mindmap_mermaid = rest.split("```")[0].strip()
            summary_text += rest.split("```", 1)[1]
            
    # Ekstrak Flashcards
    if "### FLASHCARDS_START" in summary_text and "### FLASHCARDS_END" in summary_text:
        fc_parts = summary_text.split("### FLASHCARDS_START")
        main_summary = fc_parts[0]
        fc_content = fc_parts[1].split("### FLASHCARDS_END")[0].strip()
        summary_text = main_summary + fc_parts[1].split("### FLASHCARDS_END", 1)[1]
        flashcards_raw = fc_content
        
    return summary_text.strip(), mindmap_mermaid, flashcards_raw

def generate_comprehensive_intelligence(content_input: str, is_url: bool, tone_mode: str, target_lang: str, api_key: str):
    """Menghasilkan Rangkuman, Mind Map, dan Flashcards sekaligus dalam 1 panggilan cepat"""
    from google import genai
    client = genai.Client(api_key=api_key)
    
    tone_instructions = {
        "👔 Eksekutif & Bisnis": "Gaya bahasa sangat padat, profesional, to the point, fokus pada data, strategi, dan keputusan bisnis penting.",
        "🎓 Mahasiswa & Akademik": "Gaya bahasa mendalam, komprehensif, menjelaskan definisi konsep, teori, metodologi, dan telaah kritis.",
        "📱 Kreator Konten": "Gaya bahasa menarik, sertakan 'Hook 3 Detik Pertama', 'Naskah Skrip Video Singkat TikTok/Reels', dan 'Struktur 5 Slide Carousel Instagram'.",
        "👶 ELI5 (Jelaskan Sederhana)": "Gaya bahasa super santai, menggunakan analogi sehari-hari yang mudah dipahami siapa saja tanpa istilah teknis rumit."
    }
    
    selected_instruction = tone_instructions.get(tone_mode, tone_instructions["👔 Eksekutif & Bisnis"])
    
    base_prompt = f"""
Anda adalah Video Intelligence AI Agent tingkat dunia. Analisis materi video berikut dan hasilkan laporan lengkap dalam bahasa: **{target_lang}**.
Sesuaikan gaya bahasa Anda dengan mode: **{tone_mode}** ({selected_instruction}).

Sajikan output dengan 3 bagian wajib berikut:

# BAGIAN 1: LAPORAN RANGKUMAN UTAMA
# 📋 RINGKASAN EKSEKUTIF (TL;DR)
- Tuliskan intisari tayangan secara padat dan elegan.

# 🎯 POIN-POIN KUNCI & INSIGHT UTAMA
- Rinci minimal 5 poin kunci paling berharga dari tayangan ini.
- Gunakan format: **[Topik Kunci]**: Penjelasan detail.

# ⏱️ DAFTAR BAB & TIMELINE HIGHLIGHTS
- Tuliskan menit penting (format [MM:SS] atau [HH:MM:SS]) beserta topik pembahasannya.

# ⚡ KESIMPULAN & ACTION ITEMS
- Keputusan penting dan langkah nyata yang disarankan.

---
# BAGIAN 2: MIND MAP VISUAL (Wajib dalam blok code mermaid)
Buat peta konsep visual alur pikiran video dalam format Mermaid graph TD:
```mermaid
graph TD
    A["Topik Utama Video"] --> B["Poin Kunci 1"]
    A --> C["Poin Kunci 2"]
    A --> D["Poin Kunci 3"]
    B --> B1["Detail / Sub-ide"]
    B --> B2["Detail / Sub-ide"]
    C --> C1["Detail / Sub-ide"]
    D --> D1["Detail / Sub-ide"]
```
(Gunakan teks singkat dan jelas di setiap node).

---
# BAGIAN 3: FLASHCARDS KUIS BELAJAR (Diapit penanda khusus)
### FLASHCARDS_START
Q: Pertanyaan 1 seputar materi penting video?
A: Jawaban lengkap dan ringkas untuk pertanyaan 1.
---
Q: Pertanyaan 2 seputar konsep atau strategi yang dibahas?
A: Jawaban lengkap dan ringkas untuk pertanyaan 2.
---
Q: Pertanyaan 3 seputar kesimpulan atau fakta menarik?
A: Jawaban lengkap dan ringkas untuk pertanyaan 3.
---
Q: Pertanyaan 4?
A: Jawaban 4.
---
Q: Pertanyaan 5?
A: Jawaban 5.
### FLASHCARDS_END

MATERI VIDEO:
"""
    
    if is_url:
        response = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=[content_input, base_prompt + f"\nLink Video: {content_input}"]
        )
    else:
        response = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=base_prompt + f"\n{content_input}"
        )
        
    return response.text

def chat_with_video_agent(history: list, question: str, video_context: str, api_key: str):
    from google import genai
    client = genai.Client(api_key=api_key)
    
    system_instruction = f"""
Anda adalah AI Video Agent khusus yang bertugas menjawab pertanyaan pengguna seputar video ini.
Anda memiliki akses ke konteks isi video berikut:

{video_context[:100000]}

Aturan Anda:
1. Jawab pertanyaan pengguna secara akurat berdasarkan isi tayangan video.
2. Jika ditanyakan kapan suatu topik dibahas, sertakan timestamp [MM:SS] atau [HH:MM:SS] yang tepat jika tersedia.
3. Bersikaplah ramah, cerdas, proaktif, dan gunakan bahasa yang elegan.
"""
    formatted_contents = [system_instruction]
    for msg in history:
        formatted_contents.append(f"{msg['role'].upper()}: {msg['content']}")
    formatted_contents.append(f"USER: {question}\nASSISTANT:")
    
    response = client.models.generate_content(
        model='gemini-3.1-flash-lite',
        contents="\n\n".join(formatted_contents)
    )
    return response.text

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
    st.markdown(f"👤 Pengguna: **{st.session_state.username}**")
    role_badge = "🛡️ **Administrator**" if st.session_state.role == "Admin" else "👤 **Member**"
    st.markdown(f"Status: {role_badge}")
    
    col_out1, col_out2 = st.columns([1, 1])
    with col_out1:
        if st.button("🚪 Keluar", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.username = None
            st.session_state.role = None
            st.rerun()
            
    st.markdown("---")
    
    if st.session_state.role == "Admin":
        st.markdown("#### 🧭 Menu Navigasi")
        selected_nav = st.radio(
            "Pilih Halaman:",
            ["⚡ Intelijen Video & AI", "👥 Pengelolaan User (Admin)"],
            index=0 if st.session_state.app_nav == "Intelligence" else 1,
            label_visibility="collapsed"
        )
        if selected_nav == "⚡ Intelijen Video & AI":
            st.session_state.app_nav = "Intelligence"
        else:
            st.session_state.app_nav = "AdminPanel"
        st.markdown("---")
    else:
        st.session_state.app_nav = "Intelligence"
        
    api_key = load_api_key()
    if api_key:
        st.success("🟢 Gemini AI Agent: **Siap & Aktif**")
    else:
        api_key_input = st.text_input("Gemini API Key", type="password")
        if api_key_input:
            api_key = api_key_input
            
    st.markdown("---")
    
    if st.session_state.app_nav == "Intelligence" and st.session_state.video_id:
        st.markdown("#### 📺 Video Saat Ini")
        if st.session_state.video_id != "manual":
            st.image(f"https://img.youtube.com/vi/{st.session_state.video_id}/hqdefault.jpg", use_container_width=True)
            st.markdown(f"**Video ID:** `{st.session_state.video_id}`")
        if st.session_state.stats:
            st.markdown(f"- ⏱️ **Durasi:** {st.session_state.stats.get('duration', '-')}")
            st.markdown(f"- 📝 **Total Kata:** {st.session_state.stats.get('words', 0):,} kata")
            st.markdown(f"- 🌐 **Bahasa:** {st.session_state.stats.get('lang', '-')}")
            
        if st.button("🔄 Analisis Video Baru", use_container_width=True):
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
    st.markdown("""
    <div class="main-header">
        <div class="main-title">👥 Panel Pengelolaan User</div>
        <div class="sub-title">Kelola akun pengguna, hak akses, dan keamanan platform StreamSense AI secara mandiri.</div>
    </div>
    """, unsafe_allow_html=True)
    
    tab_list, tab_add, tab_manage = st.tabs([
        "📋 Daftar Semua User",
        "➕ Tambah User Baru",
        "⚙️ Kelola & Hapus User"
    ])
    
    with tab_list:
        st.markdown("### 📋 Daftar Pengguna Terdaftar")
        users = get_all_users()
        table_data = []
        for u in users:
            table_data.append({
                "ID": u[0],
                "Username": u[1],
                "Role / Hak Akses": "🛡️ Administrator" if u[2] == "Admin" else "👤 Member",
                "Tanggal Dibuat": u[3]
            })
        st.dataframe(table_data, use_container_width=True)
        st.info(f"Total pengguna terdaftar: **{len(users)} pengguna**.")
        
    with tab_add:
        st.markdown("### ➕ Tambah Pengguna Baru")
        with st.form("add_user_form", clear_on_submit=True):
            new_user = st.text_input("Username Baru", placeholder="Contoh: budi_santoso")
            new_pass = st.text_input("Password Baru", type="password", placeholder="Minimal 6 karakter")
            new_role = st.selectbox("Role / Hak Akses", ["Member", "Admin"])
            add_btn = st.form_submit_button("Simpan User Baru 💾", type="primary")
            
            if add_btn:
                ok, msg = add_new_user(new_user, new_pass, new_role)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
                    
    with tab_manage:
        st.markdown("### ⚙️ Ubah Password, Role, atau Hapus User")
        users = get_all_users()
        user_names = [u[1] for u in users]
        
        selected_user = st.selectbox("Pilih Pengguna yang Ingin Dikelola:", user_names)
        
        col_m1, col_m2 = st.columns(2)
        with col_m1:
            st.markdown("#### 🔑 Reset Password")
            with st.form("reset_pass_form"):
                new_pw = st.text_input(f"Password Baru untuk '{selected_user}'", type="password")
                submit_pw = st.form_submit_button("Update Password 🔒")
                if submit_pw:
                    ok, msg = update_user_password(selected_user, new_pw)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
                        
        with col_m2:
            st.markdown("#### 🛡️ Ubah Role")
            with st.form("change_role_form"):
                current_u = [u for u in users if u[1] == selected_user][0]
                target_role = st.selectbox("Pilih Role Baru:", ["Admin", "Member"], index=0 if current_u[2] == "Admin" else 1)
                submit_role = st.form_submit_button("Update Role ⚡")
                if submit_role:
                    ok, msg = update_user_role(selected_user, target_role)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
                        
        st.markdown("---")
        st.markdown("#### 🗑️ Hapus Pengguna")
        if selected_user == "Galunk":
            st.warning("⚠️ Akun Administrator Utama ('Galunk') dilindungi dan tidak dapat dihapus.")
        else:
            if st.button(f"Hapus Akun '{selected_user}' Secara Permanen", type="secondary"):
                ok, msg = delete_user(selected_user)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

# ========================================================
# VIEW 2: YOUTUBE INTELLIGENCE & AI AGENT
# ========================================================
elif st.session_state.app_nav == "Intelligence":
    st.markdown("""
    <div class="main-header">
        <div class="main-title">StreamSense AI Ultimate Intelligence</div>
        <div class="sub-title">Ubah video & live stream berjam-jam jadi Rangkuman Eksekutif, Peta Konsep Visual (Mind Map), Audio Podcast Suara AI, dan Kartu Belajar Cerdas.</div>
    </div>
    """, unsafe_allow_html=True)

    # --- INPUT SECTION (If no video analyzed yet) ---
    if not st.session_state.summary_result:
        col_c1, col_c2 = st.columns([1.5, 1])
        with col_c1:
            tone_mode = st.selectbox(
                "🎭 Pilih Gaya Rangkuman (Persona):",
                ["👔 Eksekutif & Bisnis", "🎓 Mahasiswa & Akademik", "📱 Kreator Konten", "👶 ELI5 (Jelaskan Sederhana)"]
            )
        with col_c2:
            target_lang = st.selectbox(
                "🌐 Bahasa Hasil Rangkuman:",
                ["Bahasa Indonesia", "English", "Arabic", "Japanese"]
            )
            
        input_mode = st.radio("Pilih Metode Input:", ["🔗 Link YouTube (Otomatis)", "📝 Tempel Teks Transkrip Manual"], horizontal=True)
        
        if input_mode == "🔗 Link YouTube (Otomatis)":
            col_input, col_btn = st.columns([4, 1.2])
            with col_input:
                url_input = st.text_input(
                    "Tempel Link YouTube atau Video ID di sini:",
                    placeholder="https://www.youtube.com/watch?v=... atau https://www.youtube.com/live/...",
                    label_visibility="collapsed"
                )
            with col_btn:
                process_btn = st.button("⚡ Analisis Sekarang", use_container_width=True, type="primary")

            if process_btn and url_input:
                vid_id = extract_video_id(url_input)
                if not vid_id:
                    st.error("❌ Format URL YouTube tidak valid. Pastikan link benar.")
                elif not api_key:
                    st.error("❌ Gemini API Key belum terpasang. Periksa sidebar atau secrets.")
                else:
                    with st.status("🚀 AI Agent sedang memproses seluruh tayangan...", expanded=True) as status:
                        st.write("1️⃣ Memeriksa transkrip percakapan YouTube...")
                        data, lang = fetch_transcript_data(vid_id)
                        
                        raw_output = None
                        formatted_transcript = ""
                        
                        if data:
                            st.write(f"✓ Berhasil mengekstrak {len(data)} baris percakapan ({lang}).")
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
                            
                            st.write("2️⃣ Menganalisis konten & menyusun Mind Map serta Flashcards...")
                            raw_output = generate_comprehensive_intelligence(formatted_transcript, False, tone_mode, target_lang, api_key)
                        else:
                            st.write("ℹ️ Mengaktifkan **Google Gemini Direct Video Engine**...")
                            st.write("2️⃣ AI membaca langsung video YouTube, menyusun Mind Map & Flashcards...")
                            try:
                                raw_output = generate_comprehensive_intelligence(url_input, True, tone_mode, target_lang, api_key)
                                formatted_transcript = f"Dianalisis langsung oleh AI dari: {url_input}"
                                st.session_state.stats = {
                                    "duration": "Terdeteksi AI",
                                    "words": 2000,
                                    "lang": target_lang
                                }
                            except Exception as ex:
                                st.error(f"Gagal memproses video: {ex}")
                                
                        if raw_output:
                            st.write("3️⃣ Menghasilkan Suara Narasi Audio Podcast AI...")
                            summary_text, mindmap_mermaid, flashcards_raw = parse_multi_section_output(raw_output)
                            audio_bytes = generate_audio_speech(summary_text, target_lang)
                            
                            st.session_state.transcript_data = data
                            st.session_state.formatted_transcript = formatted_transcript
                            st.session_state.summary_result = summary_text
                            st.session_state.mindmap_mermaid = mindmap_mermaid
                            st.session_state.flashcards_raw = flashcards_raw
                            st.session_state.audio_bytes = audio_bytes
                            st.session_state.video_id = vid_id
                            st.session_state.video_url = url_input
                            
                            status.update(label="✅ Analisis Selesai! Semua fitur telah aktif.", state="complete")
                            st.rerun()
                        else:
                            status.update(label="❌ Gagal menganalisis video ini. Coba gunakan metode manual.", state="error")
                            
        else:
            # MODE MANUAL
            manual_text = st.text_area("Tempelkan Teks Transkrip Video di sini:", height=250, placeholder="Tempel transkrip YouTube yang Anda salin di sini...")
            manual_title = st.text_input("Judul / Topik Video (Opsional):", placeholder="Contoh: Kajian Bisnis")
            
            if st.button("⚡ Rangkum Transkrip Manual Ini", type="primary"):
                if not manual_text.strip():
                    st.error("Teks transkrip tidak boleh kosong.")
                elif not api_key:
                    st.error("Gemini API Key belum terpasang.")
                else:
                    with st.spinner("AI sedang menyusun intelijen video..."):
                        raw_output = generate_comprehensive_intelligence(manual_text, False, tone_mode, target_lang, api_key)
                        summary_text, mindmap_mermaid, flashcards_raw = parse_multi_section_output(raw_output)
                        audio_bytes = generate_audio_speech(summary_text, target_lang)
                        
                        st.session_state.transcript_data = None
                        st.session_state.formatted_transcript = manual_text
                        st.session_state.summary_result = summary_text
                        st.session_state.mindmap_mermaid = mindmap_mermaid
                        st.session_state.flashcards_raw = flashcards_raw
                        st.session_state.audio_bytes = audio_bytes
                        st.session_state.video_id = "manual"
                        st.session_state.video_url = manual_title or "Transkrip Manual"
                        st.session_state.stats = {
                            "duration": "Manual",
                            "words": len(manual_text.split()),
                            "lang": target_lang
                        }
                        st.rerun()

    # --- DISPLAY DASHBOARD WHEN READY (6 ADVANCED TABS) ---
    if st.session_state.summary_result:
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">{st.session_state.stats.get('duration', '-')}</div>
                <div class="metric-label">⏱️ Total Durasi</div>
            </div>
            """, unsafe_allow_html=True)
        with m2:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">{st.session_state.stats.get('words', 0):,}</div>
                <div class="metric-label">📝 Kata Terekam</div>
            </div>
            """, unsafe_allow_html=True)
        with m3:
            reading_time = max(1, st.session_state.stats.get('words', 0) // 180)
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">{reading_time} mnt</div>
                <div class="metric-label">☕ Waktu Baca Asli</div>
            </div>
            """, unsafe_allow_html=True)
        with m4:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-value">< 3 mnt</div>
                <div class="metric-label">⚡ Waktu Rangkuman</div>
            </div>
            """, unsafe_allow_html=True)
            
        st.markdown("<br>", unsafe_allow_html=True)
        
        # 6 POWERFUL TABS
        tab_summary, tab_audio, tab_mindmap, tab_flashcards, tab_agent, tab_transcript = st.tabs([
            "📋 Rangkuman Teks",
            "🎧 Dengar Audio AI",
            "🧠 Mind Map Visual",
            "📇 Flashcards Belajar",
            "🤖 Tanya AI Agent",
            "📜 Transkrip & Ekspor"
        ])
        
        # --- TAB 1: SUMMARY ---
        with tab_summary:
            st.markdown(st.session_state.summary_result)
            
        # --- TAB 2: AUDIO PODCAST RECAP (FEATURE 2) ---
        with tab_audio:
            st.markdown("### 🎧 Dengar Rangkuman Suara AI (Audio Recap)")
            st.caption("Dengarkan ringkasan inti video ini sambil beraktivitas, naik motor, atau santai tanpa harus membaca layar.")
            
            if st.session_state.audio_bytes:
                st.markdown("""
                <div class="audio-player-card">
                    <h4>🔊 Pemutar Suara Rangkuman AI</h4>
                    <p style="color:#94a3b8; font-size:0.9rem;">Klik tombol play untuk mendengarkan narasi AI dari video ini:</p>
                </div>
                """, unsafe_allow_html=True)
                st.audio(st.session_state.audio_bytes, format="audio/mp3")
                
                st.download_button(
                    label="📥 Unduh Audio Rangkuman (.mp3)",
                    data=st.session_state.audio_bytes,
                    file_name=f"audio_rangkuman_{st.session_state.video_id}.mp3",
                    mime="audio/mp3"
                )
            else:
                st.info("Audio narasi sedang tidak tersedia.")

        # --- TAB 3: VISUAL MIND MAP (FEATURE 1) ---
        with tab_mindmap:
            st.markdown("### 🧠 Peta Konsep Visual (Mind Map)")
            st.caption("Diagram alur pikiran yang memetakan ide utama dan sub-topik video secara grafis.")
            
            if st.session_state.mindmap_mermaid:
                st.markdown(f"```{st.session_state.mindmap_mermaid}```")
                with st.expander("🔍 Lihat Kode Diagram Mermaid:"):
                    st.code(st.session_state.mindmap_mermaid, language="mermaid")
            else:
                st.info("Mind map visual untuk video ini sedang disusun secara otomatis.")

        # --- TAB 4: FLASHCARDS (FEATURE 4) ---
        with tab_flashcards:
            st.markdown("### 📇 Flashcards & Kuis Ujian Interaktif")
            st.caption("Uji pemahaman Anda terhadap materi video ini dengan kartu tanya jawab interaktif.")
            
            if st.session_state.flashcards_raw:
                cards = st.session_state.flashcards_raw.split("---")
                for i, card in enumerate(cards, 1):
                    card = card.strip()
                    if "Q:" in card and "A:" in card:
                        q_part = card.split("Q:")[1].split("A:")[0].strip()
                        a_part = card.split("A:")[1].strip()
                        with st.expander(f"❓ Pertanyaan #{i}: {q_part}"):
                            st.success(f"💡 **Jawaban:** {a_part}")
            else:
                st.info("Flashcards untuk materi ini sedang digenerate.")

        # --- TAB 5: AI AGENT CHAT ---
        with tab_agent:
            st.markdown("### 🤖 Diskusikan Video Ini dengan AI Agent")
            st.caption("AI Agent telah mempelajari seluruh materi video ini dan siap menjawab apa pun.")
            
            st.markdown("**⚡ Pilihan Cepat (Klik untuk membuat):**")
            q_cols = st.columns(4)
            quick_query = None
            with q_cols[0]:
                if st.button("📱 Buat Thread Twitter/X", use_container_width=True):
                    quick_query = "Buatkan thread Twitter/X sebanyak 5-7 tweet yang memikat berdasarkan inti video ini!"
            with q_cols[1]:
                if st.button("📧 Buat Email Rangkuman Tim", use_container_width=True):
                    quick_query = "Buatkan draf email profesional untuk tim yang menjelaskan kesimpulan dan keputusan dari video ini."
            with q_cols[2]:
                if st.button("💬 Kutipan / Quotes Terbaik", use_container_width=True):
                    quick_query = "Kutipkan 3-5 pernyataan terbaik dan paling menginspirasi dari pembicara beserta timestamp-nya!"
            with q_cols[3]:
                if st.button("❓ Buat 5 Soal Kuis (Q&A)", use_container_width=True):
                    quick_query = "Buatkan 5 pertanyaan dan jawaban penting untuk menguji pemahaman penonton atas video ini."

            for msg in st.session_state.chat_history:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
                    
            user_input = st.chat_input("Tanyakan apa saja seputar video ini (misal: di menit berapa dia bahas X?)...")
            active_prompt = quick_query or user_input
            
            if active_prompt:
                st.session_state.chat_history.append({"role": "user", "content": active_prompt})
                with st.chat_message("user"):
                    st.markdown(active_prompt)
                    
                with st.chat_message("assistant"):
                    with st.spinner("AI Agent sedang mencari jawaban dari transkrip video..."):
                        context = st.session_state.formatted_transcript or st.session_state.summary_result
                        reply = chat_with_video_agent(
                            st.session_state.chat_history,
                            active_prompt,
                            context,
                            api_key
                        )
                        st.markdown(reply)
                        st.session_state.chat_history.append({"role": "assistant", "content": reply})

        # --- TAB 6: TRANSCRIPT & EXPORT ---
        with tab_transcript:
            st.markdown("### 📥 Ekspor Hasil Rangkuman & Data")
            col_dl1, col_dl2 = st.columns(2)
            with col_dl1:
                st.download_button(
                    label="📄 Unduh Rangkuman Teks (.md)",
                    data=st.session_state.summary_result,
                    file_name=f"rangkuman_{st.session_state.video_id}.md",
                    mime="text/markdown",
                    use_container_width=True
                )
            with col_dl2:
                st.download_button(
                    label="📜 Unduh Transkrip Lengkap (.txt)",
                    data=st.session_state.formatted_transcript,
                    file_name=f"transkrip_{st.session_state.video_id}.txt",
                    mime="text/plain",
                    use_container_width=True
                )
                
            st.markdown("---")
            st.markdown("### 📜 Transkrip & Pencarian Kata Kunci")
            if st.session_state.transcript_data:
                search_query = st.text_input("🔍 Cari kata kunci percakapan:", placeholder="Ketik kata yang ingin Anda cari...")
                results = []
                for item in st.session_state.transcript_data:
                    text = item['text'].replace('\n', ' ')
                    if not search_query or search_query.lower() in text.lower():
                        t_str = format_timestamp(item['start'])
                        results.append(f"<span style='color:#38bdf8; font-weight:600;'>[{t_str}]</span> {text}")
                        
                st.caption(f"Menampilkan {len(results)} baris percakapan:")
                st.markdown(f"""
                <div class="transcript-box">
                    {'<br>'.join(results)}
                </div>
                """, unsafe_allow_html=True)
            else:
                if st.session_state.formatted_transcript:
                    st.text_area("Teks Konteks Video:", st.session_state.formatted_transcript, height=200)
