@echo off
title StreamSense AI - YouTube Intelligence Platform
color 0B
echo ========================================================
echo        MEMULAI STREAMSENSE AI INTELLIGENCE WEB          
echo ========================================================
echo.
echo Sedang membuka aplikasi web di browser Anda...
echo Silakan tunggu sebentar...
echo.
cd /d "%~dp0"
python -m streamlit run app.py
pause
