import re
import os
import sys
from datetime import timedelta
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound

def load_api_key():
    """Membaca GEMINI_API_KEY dari .env atau environment variable"""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key and os.path.exists(".env"):
        try:
            with open(".env", "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("GEMINI_API_KEY="):
                        api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                        break
        except Exception:
            pass
    return api_key

def extract_video_id(url: str) -> str:
    """
    Mengekstrak Video ID dari berbagai format link YouTube:
    - https://www.youtube.com/watch?v=VIDEO_ID
    - https://youtu.be/VIDEO_ID
    - https://www.youtube.com/live/VIDEO_ID
    - https://www.youtube.com/shorts/VIDEO_ID
    """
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
    """Format detik ke format HH:MM:SS atau MM:SS"""
    td = timedelta(seconds=int(seconds))
    total_seconds = int(td.total_seconds())
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"

def get_youtube_transcript(video_id: str):
    """
    Mengambil transkrip dari YouTube (mencoba bahasa Indonesia dulu, lalu Inggris, atau otomatis)
    """
    print(f"[*] Mengambil transkrip untuk Video ID: {video_id}...")
    try:
        ytt_api = YouTubeTranscriptApi()
        transcript_list = ytt_api.list(video_id)
        
        transcript = None
        # Prioritas 1: Cari Bahasa Indonesia
        try:
            transcript = transcript_list.find_transcript(['id'])
        except Exception:
            pass
            
        # Prioritas 2: Cari Bahasa Inggris
        if not transcript:
            try:
                transcript = transcript_list.find_transcript(['en'])
            except Exception:
                pass
                
        # Prioritas 3: Ambil transkrip pertama apa pun yang tersedia
        if not transcript:
            for t in transcript_list:
                transcript = t
                break
                
        if not transcript:
            print("[!] Error: Tidak ditemukan transkrip pada video ini.")
            return None, None
            
        fetched = transcript.fetch()
        data = fetched.to_raw_data()
        return data, transcript.language
        
    except TranscriptsDisabled:
        print("[!] Error: Transkrip/subtitle dinonaktifkan pada video ini oleh pemilik channel.")
        return None, None
    except NoTranscriptFound:
        print("[!] Error: Tidak ditemukan transkrip pada video ini.")
        return None, None
    except Exception as e:
        print(f"[!] Terjadi kesalahan saat mengambil transkrip: {e}")
        return None, None

def save_transcript_to_file(video_id: str, data: list, language: str) -> str:
    """Menyimpan transkrip mentah dengan timestamp"""
    output_filename = f"transkrip_{video_id}.txt"
    with open(output_filename, "w", encoding="utf-8") as f:
        f.write(f"=== TRANSKRIP LENGKAP YOUTUBE ===\n")
        f.write(f"Video ID : {video_id}\n")
        f.write(f"Bahasa   : {language}\n")
        f.write(f"Link     : https://www.youtube.com/watch?v={video_id}\n")
        f.write("=" * 45 + "\n\n")
        
        for item in data:
            start_time = format_timestamp(item['start'])
            text = item['text'].replace('\n', ' ')
            f.write(f"[{start_time}] {text}\n")
            
    print(f"[✓] Transkrip teks berhasil disimpan ke: {output_filename}")
    return output_filename

def summarize_with_gemini(transcript_text_with_timestamps: str, video_id: str, api_key: str = None) -> str:
    """
    Merangkum dan menggarisbawahi poin-poin penting menggunakan Gemini API
    """
    if not api_key:
        api_key = load_api_key()
        
    if not api_key:
        print("\n[i] GEMINI_API_KEY belum terpasang.")
        api_key = input("Ketik/Paste Gemini API Key Anda (atau tekan Enter untuk lewati rangkuman AI): ").strip()
        
    if not api_key:
        print("[*] Melewati proses rangkuman AI. File transkrip teks lengkap tetap tersimpan.")
        return None
        
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        
        print("\n[*] Sedang menganalisis & merangkum seluruh video dengan Gemini AI...")
        
        prompt = f"""
Anda adalah analis konten video profesional. Tugas Anda adalah membaca transkrip video/live stream YouTube berikut ini dan membuat rangkuman yang sangat komprehensif, rapi, dan mudah dibaca.

Sajikan rangkuman dalam format Markdown dengan struktur berikut:

# 📋 RANGKUMAN EKSEKUTIF (TL;DR)
- Berikan gambaran umum mengenai apa yang dibahas dalam video ini (2-3 paragraf padat).

# 🔑 POIN-POIN PENTING & GARIS BAWAH (KEY HIGHLIGHTS)
- Garisbawahi konsep, strategi, fakta, atau argumen kunci yang disampaikan pembicara.
- Gunakan bullet points tebal untuk topik penting.

# ⏱️ SOROTAN WAKTU & TOPIK (TIMELINE BREAKDOWN)
- Tuliskan waktu penting (misal [05:20]) beserta topik bahasan spesifiknya agar pembaca tahu di menit keberapa hal tersebut dibicarakan.

# 💡 KESIMPULAN & ACTION ITEMS
- Kesimpulan akhir dari tayangan/live stream ini.
- Tindakan atau langkah nyata yang disarankan bagi penonton.

---
TRANSKRIP LENGKAP DENGAN WAKTU:
{transcript_text_with_timestamps}
"""

        response = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=prompt,
        )
        
        summary_filename = f"rangkuman_{video_id}.md"
        with open(summary_filename, "w", encoding="utf-8") as f:
            f.write(response.text)
            
        print(f"[✓] RANGKUMAN AI SELESAI!")
        print(f"[✓] File rangkuman disimpan ke: {summary_filename}\n")
        return response.text
        
    except Exception as e:
        print(f"[!] Gagal membuat rangkuman dengan AI: {e}")
        return None

def main():
    print("=" * 60)
    print("   YOUTUBE LIVE STREAM & VIDEO SUMMARIZER (AI POWERED)   ")
    print("=" * 60)
    
    if len(sys.argv) > 1:
        url = sys.argv[1]
    else:
        url = input("Masukkan Link YouTube atau Video ID: ").strip()
        
    if not url:
        print("[!] URL tidak boleh kosong.")
        return
        
    video_id = extract_video_id(url)
    if not video_id:
        print("[!] Format URL YouTube tidak valid.")
        return
        
    data, language = get_youtube_transcript(video_id)
    if not data:
        print("[!] Gagal mengambil data transkrip.")
        return
        
    save_transcript_to_file(video_id, data, language)
    
    total_words = sum(len(item['text'].split()) for item in data)
    duration_secs = data[-1]['start'] + data[-1]['duration']
    
    print("\n--- STATISTIK VIDEO ---")
    print(f"Durasi Terdeteksi : {format_timestamp(duration_secs)}")
    print(f"Total Kata        : {total_words:,} kata")
    print(f"Bahasa Transkrip  : {language}")
    print("-" * 30)
    
    formatted_transcript = ""
    for item in data:
        start_time = format_timestamp(item['start'])
        text = item['text'].replace('\n', ' ')
        formatted_transcript += f"[{start_time}] {text}\n"
        
    summary = summarize_with_gemini(formatted_transcript, video_id)
    if summary:
        print("=" * 60)
        print("HASIL RANGKUMAN AI:")
        print("=" * 60)
        print(summary)
        print("=" * 60)

if __name__ == "__main__":
    main()
