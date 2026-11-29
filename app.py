import os
import re
import sys
from datetime import timedelta
import streamlit as st
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound

# --- CONFIG & STYLING ---
st.set_page_config(
    page_title="StreamSense AI - YouTube Intelligence & Agent",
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
        font-size: 2.4rem;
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
        gap: 12px;
    }
    
    .stTabs [data-baseweb="tab"] {
        height: 50px;
        white-space: pre-wrap;
        background-color: rgba(30, 41, 59, 0.5);
        border-radius: 12px;
        color: #cbd5e1;
        font-weight: 600;
        padding: 0px 24px;
        border: 1px solid rgba(255, 255, 255, 0.05);
    }
    
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, #4f46e5, #7c3aed) !important;
        color: white !important;
        border: 1px solid rgba(255, 255, 255, 0.2) !important;
        box-shadow: 0 4px 14px rgba(124, 58, 237, 0.4);
    }
    
    .badge {
        display: inline-block;
        padding: 0.25rem 0.75rem;
        border-radius: 9999px;
        font-size: 0.8rem;
        font-weight: 600;
        background: rgba(99, 102, 241, 0.2);
        color: #a5b4fc;
        border: 1px solid rgba(99, 102, 241, 0.4);
        margin-right: 0.5rem;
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

# --- HELPER FUNCTIONS ---
def load_api_key():
    # 1. Cek dari Streamlit Cloud Secrets (saat di-deploy online 24 jam)
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
        
    # 2. Cek dari environment variable
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        return api_key
        
    # 3. Cek dari file lokal .env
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
            
    if not transcript:
        return None, None
        
    fetched = transcript.fetch()
    return fetched.to_raw_data(), transcript.language

def generate_ai_summary(transcript_text: str, api_key: str):
    from google import genai
    client = genai.Client(api_key=api_key)
    
    prompt = f"""
Anda adalah analis video dan kecerdasan konten tingkat lanjut (Video Intelligence AI Agent). 
Tugas Anda adalah membaca transkrip tayangan video/live streaming YouTube berikut dan menghasilkan laporan rangkuman eksekutif tingkat tinggi yang kaya insight, terstruktur, dan elegan.

Sajikan dalam format Markdown profesional:

# 📋 RINGKASAN EKSEKUTIF (EXECUTIVE SUMMARY)
- Tuliskan intisari tayangan dalam 2-3 paragraf mendalam yang menjelaskan apa yang dibahas, latar belakangnya, dan tujuan utamanya.

# 🎯 POIN-POIN KUNCI & GARIS BAWAH (KEY TAKEAWAYS)
- Rinci minimal 5 poin kunci paling berharga dari tayangan ini.
- Gunakan format: **[Topik Kunci]**: Penjelasan detail dan insight yang bisa dipelajari.

# ⏱️ DAFTAR BAB & TIMELINE HIGHLIGHTS
- Buat daftar menit penting (format [HH:MM:SS] atau [MM:SS]) beserta topik spesifik yang dibahas agar pembaca mudah melompat ke menit tersebut.

# ⚡ KEPUTUSAN, KESIMPULAN & ACTION ITEMS
- Keputusan penting yang diambil pembicara.
- Langkah nyata (actionable checklist) bagi penonton atau tim pelaksana.

---
TRANSKRIP LENGKAP BESERTA WAKTU:
{transcript_text}
"""
    response = client.models.generate_content(
        model='gemini-3.1-flash-lite',
        contents=prompt
    )
    return response.text

def chat_with_video_agent(history: list, question: str, transcript_context: str, api_key: str):
    from google import genai
    client = genai.Client(api_key=api_key)
    
    system_instruction = f"""
Anda adalah AI Video Agent khusus yang bertugas menjawab pertanyaan pengguna seputar video YouTube ini.
Anda memiliki akses ke seluruh transkrip percakapan video. 

Aturan Anda:
1. Jawab pertanyaan pengguna secara akurat berdasarkan transkrip yang ada.
2. Jika ditanyakan kapan suatu topik dibahas, sertakan timestamp [MM:SS] atau [HH:MM:SS] yang tepat dari transkrip.
3. Jika diminta membuat konten turunan (seperti thread Twitter/X, draft email, kuis, atau artikel), buatkan dengan format yang menarik dan siap pakai.
4. Bersikaplah ramah, cerdas, proaktif, dan gunakan bahasa Indonesia yang elegan.

TRANSKRIP VIDEO:
{transcript_context[:100000]}
"""
    
    # Format message history
    formatted_contents = [system_instruction]
    for msg in history:
        formatted_contents.append(f"{msg['role'].upper()}: {msg['content']}")
    formatted_contents.append(f"USER: {question}\nASSISTANT:")
    
    response = client.models.generate_content(
        model='gemini-3.1-flash-lite',
        contents="\n\n".join(formatted_contents)
    )
    return response.text

# --- SESSION STATE INITIALIZATION ---
if "transcript_data" not in st.session_state:
    st.session_state.transcript_data = None
if "summary_result" not in st.session_state:
    st.session_state.summary_result = None
if "video_id" not in st.session_state:
    st.session_state.video_id = None
if "video_url" not in st.session_state:
    st.session_state.video_url = ""
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "stats" not in st.session_state:
    st.session_state.stats = {}

# --- SIDEBAR ---
with st.sidebar:
    st.markdown("### ⚡ StreamSense AI")
    st.markdown("*YouTube Live Stream & Video Intelligence*")
    st.markdown("---")
    
    api_key = load_api_key()
    if api_key:
        st.success("🟢 Gemini AI Agent: **Siap & Aktif**")
    else:
        api_key_input = st.text_input("Gemini API Key", type="password")
        if api_key_input:
            api_key = api_key_input
            
    st.markdown("---")
    
    if st.session_state.video_id:
        st.markdown("#### 📺 Video Saat Ini")
        st.image(f"https://img.youtube.com/vi/{st.session_state.video_id}/hqdefault.jpg", use_container_width=True)
        st.markdown(f"**Video ID:** `{st.session_state.video_id}`")
        if st.session_state.stats:
            st.markdown(f"- ⏱️ **Durasi:** {st.session_state.stats.get('duration', '-')}")
            st.markdown(f"- 📝 **Total Kata:** {st.session_state.stats.get('words', 0):,} kata")
            st.markdown(f"- 🌐 **Bahasa:** {st.session_state.stats.get('lang', '-')}")
            
        if st.button("🔄 Analisis Video Lain", use_container_width=True):
            st.session_state.transcript_data = None
            st.session_state.summary_result = None
            st.session_state.video_id = None
            st.session_state.chat_history = []
            st.session_state.stats = {}
            st.rerun()
            
    st.markdown("---")
    st.markdown("💡 **Tips:** Bekerja untuk rekaman Live Stream, Podcast, Webinar, Kajian, & Tutorial panjang.")

# --- MAIN HERO HEADER ---
st.markdown("""
<div class="main-header">
    <div class="main-title">StreamSense AI Intelligence</div>
    <div class="sub-title">Ubah tayangan Live Streaming dan Video YouTube berjam-jam menjadi intisari teks siap baca, poin-poin kunci, dan diskusikan langsung dengan AI Agent Anda.</div>
</div>
""", unsafe_allow_html=True)

# --- INPUT SECTION (If no video analyzed yet) ---
if not st.session_state.summary_result:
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
            st.error("❌ Gemini API Key belum terpasang. Periksa sidebar atau file .env.")
        else:
            with st.status("🚀 AI Agent sedang memproses tayangan...", expanded=True) as status:
                st.write("1️⃣ Mengambil transkrip & data percakapan YouTube...")
                try:
                    data, lang = fetch_transcript_data(vid_id)
                except Exception as e:
                    data, lang = None, None
                    st.error(f"Gagal mengambil transkrip: {e}")
                    
                if not data:
                    status.update(label="❌ Gagal mengekstrak transkrip dari video ini.", state="error")
                else:
                    st.write(f"✓ Berhasil mengekstrak {len(data)} baris percakapan ({lang}).")
                    
                    # Hitung stats
                    total_words = sum(len(item['text'].split()) for item in data)
                    duration_secs = data[-1]['start'] + data[-1]['duration']
                    dur_str = format_timestamp(duration_secs)
                    
                    st.session_state.stats = {
                        "duration": dur_str,
                        "words": total_words,
                        "lang": lang
                    }
                    
                    # Format teks
                    formatted_lines = []
                    for item in data:
                        t_str = format_timestamp(item['start'])
                        formatted_lines.append(f"[{t_str}] {item['text'].replace(chr(10), ' ')}")
                    formatted_transcript = "\n".join(formatted_lines)
                    
                    st.write("2️⃣ AI Agent sedang membaca & menganalisis seluruh isi video...")
                    summary = generate_ai_summary(formatted_transcript, api_key)
                    
                    st.session_state.transcript_data = data
                    st.session_state.formatted_transcript = formatted_transcript
                    st.session_state.summary_result = summary
                    st.session_state.video_id = vid_id
                    st.session_state.video_url = url_input
                    
                    status.update(label="✅ Analisis Selesai! Selamat membaca.", state="complete")
                    st.rerun()

# --- DISPLAY DASHBOARD WHEN READY ---
if st.session_state.summary_result:
    # Quick Metrics Bar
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
    
    # Core Tabs
    tab_summary, tab_agent, tab_transcript, tab_export = st.tabs([
        "📋 Rangkuman & Intelijen",
        "🤖 Tanya AI Agent (Chat Video)",
        "📜 Transkrip Lengkap",
        "📥 Unduh & Simpan"
    ])
    
    # --- TAB 1: SUMMARY ---
    with tab_summary:
        st.markdown(st.session_state.summary_result)
        
    # --- TAB 2: AI AGENT CHAT ---
    with tab_agent:
        st.markdown("### 🤖 Diskusikan Video Ini dengan AI Agent")
        st.caption("AI Agent telah mempelajari seluruh transkrip percakapan video ini dan siap menjawab apa pun.")
        
        # Quick Action Buttons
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

        # Display Chat History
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
                    reply = chat_with_video_agent(
                        st.session_state.chat_history,
                        active_prompt,
                        st.session_state.formatted_transcript,
                        api_key
                    )
                    st.markdown(reply)
                    st.session_state.chat_history.append({"role": "assistant", "content": reply})

    # --- TAB 3: TRANSCRIPT EXPLORER ---
    with tab_transcript:
        st.markdown("### 📜 Pencari Transkrip & Timestamp")
        search_query = st.text_input("🔍 Cari kata kunci percakapan:", placeholder="Ketik kata yang ingin Anda cari...")
        
        if st.session_state.transcript_data:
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

    # --- TAB 4: EXPORT ---
    with tab_export:
        st.markdown("### 📥 Ekspor Hasil Rangkuman & Data")
        st.markdown("Simpan hasil rangkuman dan data transkrip untuk dokumentasi Anda.")
        
        col_dl1, col_dl2 = st.columns(2)
        with col_dl1:
            st.download_button(
                label="📄 Unduh Rangkuman AI (.md)",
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
