@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0polyctl.ps1" status %*
