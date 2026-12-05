@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PYEXE="
if exist ".venv\Scripts\python.exe" set "PYEXE=.venv\Scripts\python.exe"

if not defined PYEXE (
  where python >nul 2>nul && set "PYEXE=python"
)
if not defined PYEXE (
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PYEXE (
  if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
)
if not defined PYEXE goto :err_python

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] إنشاء بيئة افتراضية...
  "%PYEXE%" -m venv .venv || goto :err
  set "PYEXE=.venv\Scripts\python.exe"
)

echo [2/3] التحقق من المكتبات...
"%PYEXE%" -m pip install --disable-pip-version-check -r requirements.txt || goto :err

if not exist "statement.xlsx" (
  echo [3/3] توليد بيانات الاختبار...
  "%PYEXE%" make_test_data.py
)

echo.
echo تشغيل الواجهة على http://localhost:8501  (Ctrl+C للإيقاف)
"%PYEXE%" -m streamlit run app.py
goto :eof

:err_python
echo.
echo [!] لم يتم العثور على Python. نزّله من https://www.python.org/downloads/
echo     واختر "Add python.exe to PATH" أثناء التثبيت.
pause
goto :eof

:err
echo.
echo [!] حدث خطأ أثناء التثبيت أو التشغيل. راجع الرسائل أعلاه.
pause
