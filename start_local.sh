#!/bin/bash

echo "🚀 10-K Risk Radar - Local Testing Setup"
echo "========================================="

# Check if we're in the right directory
if [ ! -f "local_test_app.py" ]; then
    echo "❌ Error: local_test_app.py not found. Make sure you're in the project root directory."
    exit 1
fi

echo "📦 Setting up local testing environment..."

# Try to install minimal requirements
echo "Installing basic requirements..."
python3 -m pip install fastapi uvicorn requests > /dev/null 2>&1

if [ $? -eq 0 ]; then
    echo "✅ FastAPI installed successfully"
    echo "🚀 Starting FastAPI server..."
    python3 local_test_app.py
else
    echo "⚠️  FastAPI installation failed, using simple HTTP server..."
    echo "🚀 Starting simple HTTP server..."
    python3 local_test_app.py
fi
