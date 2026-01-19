#!/bin/bash
# This script updates the API keys for the Luminate app from a .env file.

# Check if .env file exists in backend directory
if [ ! -f ".env" ]; then
    echo "❌ Error: .env file not found in backend directory"
    echo "Please create a .env file in the backend directory with your API keys:"
    echo "OPENAI_API_KEY=your_openai_key"
    echo "ANTHROPIC_API_KEY=your_anthropic_key"
    echo "GOOGLE_API_KEY=your_google_key"
    echo "MISTRAL_API_KEY=your_mistral_key"
    echo "AZURE_DOCUMENT_KEY=your_azure_key"
    exit 1
fi

# Source the .env file to load variables
source .env

# Check if required API keys are set
if [ -z "$OPENAI_API_KEY" ]; then
    echo "❌ Error: OPENAI_API_KEY not found in .env file"
    exit 1
fi

if [ -z "$ANTHROPIC_API_KEY" ]; then
    echo "❌ Error: ANTHROPIC_API_KEY not found in .env file"
    exit 1
fi

if [ -z "$GOOGLE_API_KEY" ]; then
    echo "❌ Error: GOOGLE_API_KEY not found in .env file"
    exit 1
fi

if [ -z "$MISTRAL_API_KEY" ]; then
    echo "❌ Error: MISTRAL_API_KEY not found in .env file"
    exit 1
fi

if [ -z "$AZURE_DOCUMENT_KEY" ]; then
    echo "❌ Error: AZURE_DOCUMENT_KEY not found in .env file"
    exit 1
fi

echo "✅ All API keys found in .env file"
echo "🔄 Updating Google Cloud secrets..."

# Update Google Cloud secrets
echo -n "$OPENAI_API_KEY" | gcloud secrets versions add OPENAI_API_KEY --data-file=-
echo -n "$ANTHROPIC_API_KEY" | gcloud secrets versions add ANTHROPIC_API_KEY --data-file=-
echo -n "$GOOGLE_API_KEY" | gcloud secrets versions add GOOGLE_API_KEY --data-file=-
echo -n "$MISTRAL_API_KEY" | gcloud secrets versions add MISTRAL_API_KEY --data-file=-
echo -n "$AZURE_DOCUMENT_KEY" | gcloud secrets versions add AZURE_DOCUMENT_KEY --data-file=-

echo "✅ API keys successfully updated in Google Cloud secrets"