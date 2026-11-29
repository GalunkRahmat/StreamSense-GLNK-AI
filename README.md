# ⚡ StreamSense AI - YouTube Live & Video Intelligence Platform

> **Ubah rekaman Live Streaming dan Video YouTube berjam-jam menjadi ringkasan cerdas, intisari poin penting, dan diskusikan langsung bersama AI Agent cerdas.**

![StreamSense AI](https://img.shields.io/badge/Powered%20By-Google%20Gemini%20AI-blue?style=for-the-badge)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-red?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.11+-brightgreen?style=for-the-badge)

---

## 🌟 Fitur Utama

- ⚡ **Ekstraksi Transkrip Cepat:** Mengambil transkrip percakapan YouTube secara langsung beserta *timestamp* (menit/detik) dalam 2–3 detik tanpa mengunduh video.
- 📋 **Laporan Rangkuman Eksekutif (TL;DR):** Inti tayangan dipadatkan dalam format yang rapi dan elegan.
- 🎯 **Poin Kunci & Garis Bawah:** Insight, data, dan argumen penting pembicara.
- ⏱️ **Daftar Bab & Timeline Breakdown:** Memudahkan Anda melompat ke menit spesifik pembahasan.
- 🤖 **Interactive AI Agent (Chat with Video):**
  - AI mempelajari seluruh transkrip video.
  - Tanya jawab langsung mengenai topik spesifik.
  - Tombol aksi 1-klik: *Buat Thread Twitter/X, Draf Email Tim, Kutipan Terbaik, & Kuis Q&A*.
- 🔍 **Pencari Kata Kunci (Transcript Explorer):** Cari kata tertentu dalam percakapan secara *real-time*.
- 📥 **Pusat Unduh:** Simpan hasil rangkuman ke format Markdown (`.md`) atau teks mentah (`.txt`).

---

## 🚀 Cara Menjalankan Secara Lokal

1. **Clone repository ini:**
   ```bash
   git clone https://github.com/USERNAME/StreamSense-AI.git
   cd StreamSense-AI
   ```

2. **Pasang dependensi:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Buat file `.env` untuk API Key:**
   ```env
   GEMINI_API_KEY=KUNCI_GEMINI_API_ANDA
   ```

4. **Jalankan Aplikasi:**
   ```bash
   streamlit run app.py
   ```
   Atau di Windows, cukup klik dua kali file `jalankan_web.bat`.

---

## 🌐 Deploy Online 24 Jam (Gratis via Streamlit Community Cloud)

1. Push repository ini ke akun GitHub Anda.
2. Buka [share.streamlit.io](https://share.streamlit.io/) dan login dengan GitHub.
3. Klik **"New app"** -> Pilih repository `StreamSense-AI` dan file `app.py`.
4. Di bagian **Advanced settings -> Secrets**, tambahkan:
   ```toml
   GEMINI_API_KEY = "KUNCI_GEMINI_API_ANDA"
   ```
5. Klik **Deploy!** Aplikasi Anda langsung aktif online 24 jam dengan URL publik gratis (misal: `https://streamsense-ai.streamlit.app`).

---

## 📄 Lisensi
MIT License © 2026
