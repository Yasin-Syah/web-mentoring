$env:HF_HUB_DISABLE_XET = "1"
& "$PSScriptRoot\.venv\Scripts\uvicorn.exe" app.main:app `
  --reload `
  --reload-dir app `
  --port 8000
