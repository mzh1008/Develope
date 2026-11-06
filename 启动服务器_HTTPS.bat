@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem ==========================================================================
rem  以 HTTPS 启动（手机录音用）
rem ==========================================================================
rem  浏览器规定：只有 https:// 页面或 localhost 才允许调用麦克风。
rem  手机连同一个 WiFi 用 http://192.168.x.x:5000 打开时，点"开始录音"会失败。
rem  这个脚本用自签名证书跑 HTTPS，手机访问 https://192.168.x.x:5000 录音即可用。
rem  首次访问浏览器会提示"证书不安全"，点"高级 → 继续前往"即可（本机自用）。
rem ==========================================================================

set "CERT=instance\dev_cert.pem"
set "KEY=instance\dev_key.pem"
if not exist "instance" mkdir "instance"

if exist "%CERT%" if exist "%KEY%" goto :run

echo 正在生成自签名证书（只做一次）...
set "OPENSSL="
where openssl >nul 2>nul && set "OPENSSL=openssl"
if not defined OPENSSL if exist "D:\Anaconda\Library\bin\openssl.exe" set "OPENSSL=D:\Anaconda\Library\bin\openssl.exe"
if not defined OPENSSL if exist "C:\Program Files\Git\usr\bin\openssl.exe" set "OPENSSL=C:\Program Files\Git\usr\bin\openssl.exe"
if not defined OPENSSL goto :noopenssl

rem Anaconda 的 openssl 会去找 C:\Program Files\Common Files\ssl\openssl.cnf，
rem 那个文件通常不存在，所以显式指定一份配置；找不到就别传 -config
set "SSL_CONF="
if exist "D:\Anaconda\Library\ssl\openssl.cnf" set "SSL_CONF=-config D:\Anaconda\Library\ssl\openssl.cnf"
if not defined SSL_CONF if exist "C:\Program Files\Git\usr\ssl\openssl.cnf" set "SSL_CONF=-config C:\Program Files\Git\usr\ssl\openssl.cnf"
set "OPENSSL_CONF="

"%OPENSSL%" req -x509 -newkey rsa:2048 -nodes -days 825 -keyout "%KEY%" -out "%CERT%" -subj "/CN=dialect-dev" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" %SSL_CONF% >nul 2>nul
if not exist "%CERT%" goto :certfail
echo 证书已生成：%CERT%

:run
echo.
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do (
    set "IP=%%a"
    call :showip
)
echo 正在以 HTTPS 启动服务器（首次访问请点"高级 → 继续前往"）...
set HTTPS=1
python app.py
pause
exit /b 0

:showip
echo   手机访问： https://%IP: =%:5000
exit /b 0

:noopenssl
echo [错误] 没找到 openssl，无法生成证书。
echo        请确认 D:\Anaconda\Library\bin\openssl.exe 存在，
echo        或已安装 Git（自带 C:\Program Files\Git\usr\bin\openssl.exe）。
pause
exit /b 1

:certfail
echo [错误] 证书生成失败。可继续用「启动服务器.bat」以 HTTP 运行（手机无法录音）。
pause
exit /b 1
