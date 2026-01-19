#!/bin/bash

echo "🚀 Starting Luminate Backend..."
echo "📋 Environment variables:"
echo "  PORT: ${PORT:-8080}"
echo "  PYTHONPATH: ${PYTHONPATH:-/app}"
echo "  K_SERVICE: ${K_SERVICE:-local}"
echo "  GCS_BUCKET_NAME: ${GCS_BUCKET_NAME:-not-set}"

echo "🔍 Testing Python imports..."
python -c "
try:
    import fastapi
    print('✅ FastAPI imported successfully')
except Exception as e:
    print(f'❌ FastAPI import failed: {e}')
    exit(1)

try:
    import uvicorn
    print('✅ Uvicorn imported successfully')
except Exception as e:
    print(f'❌ Uvicorn import failed: {e}')
    exit(1)

try:
    from app import app
    print('✅ App imported successfully')
except Exception as e:
    print(f'❌ App import failed: {e}')
    print('This is likely due to missing environment variables or dependencies')
    exit(1)
"

if [ $? -eq 0 ]; then
    echo "🎯 All imports successful, starting server..."
    exec python -m uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}
else
    echo "❌ Import test failed, exiting..."
    exit 1
fi