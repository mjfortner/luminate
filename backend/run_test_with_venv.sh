#!/bin/bash

# Activate virtual environment and run the preference pipeline test
echo "🔧 Activating virtual environment..."
source venv/bin/activate

echo "🧪 Running preference pipeline tests..."
python test_preference_pipeline.py

echo "✅ Test completed!" 