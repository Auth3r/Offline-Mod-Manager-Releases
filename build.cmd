@echo off
setlocal
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe" "%~dp0ModManager.csproj" /t:Build /v:minimal %*
exit /b %ERRORLEVEL%
