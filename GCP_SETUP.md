# Google Cloud Document AI Setup Guide

This guide walks you through setting up Google Cloud Document AI for OCR processing in your Luminate application.

## Prerequisites

1. A Google Cloud Platform account
2. A GCP project with billing enabled
3. The `gcloud` CLI tool installed (optional but recommended)

## Step 1: Enable Document AI API

1. Go to the [Google Cloud Console](https://console.cloud.google.com/)
2. Select your project or create a new one
3. Navigate to **APIs & Services** > **Library**
4. Search for "Document AI API"
5. Click on it and press **Enable**

## Step 2: Create a Document AI Processor

1. Go to **Document AI** in the Cloud Console
2. Click **Create Processor**
3. Choose **Document OCR** as the processor type
4. Select a region (recommend `us` for general use)
5. Name your processor (e.g., "luminate-ocr-processor")
6. Click **Create**
7. Note down the **Processor ID** from the processor details page

## Step 3: Create Service Account and Keys

### Option A: Using Cloud Console (Recommended)

1. Go to **IAM & Admin** > **Service Accounts**
2. Click **Create Service Account**
3. Enter a name (e.g., "luminate-document-ai")
4. Add description: "Service account for Luminate Document AI processing"
5. Click **Create and Continue**
6. Add the role: **Document AI API User**
7. Click **Continue** and **Done**
8. Click on the created service account
9. Go to **Keys** tab
10. Click **Add Key** > **Create New Key**
11. Choose **JSON** format
12. Download the key file and save it securely

### Option B: Using gcloud CLI

```bash
# Set your project ID
export PROJECT_ID="your-project-id"

# Create service account
gcloud iam service-accounts create luminate-document-ai \
    --description="Service account for Luminate Document AI processing" \
    --display-name="Luminate Document AI"

# Grant necessary permissions
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:luminate-document-ai@$PROJECT_ID.iam.gserviceaccount.com" \
    --role="roles/documentai.apiUser"

# Create and download key
gcloud iam service-accounts keys create luminate-document-ai-key.json \
    --iam-account=luminate-document-ai@$PROJECT_ID.iam.gserviceaccount.com
```

## Step 4: Configure Environment Variables

Create or update your `.env` file in the backend directory:

```bash
# GCP Document AI Configuration
GCP_PROJECT_ID=your-project-id
GCP_DOCUMENT_AI_PROCESSOR_ID=your-processor-id
GCP_DOCUMENT_AI_LOCATION=us  # or your chosen region
GCP_DOCUMENT_AI_ENABLED=true

# Path to your service account key file
GOOGLE_APPLICATION_CREDENTIALS=/path/to/your/luminate-document-ai-key.json

# OCR Configuration (optional)
ENABLE_OCR_FALLBACK=true  # Enable EasyOCR fallback if GCP fails
```

### Environment Variable Details

- **GCP_PROJECT_ID**: Your Google Cloud project ID
- **GCP_DOCUMENT_AI_PROCESSOR_ID**: The processor ID from Step 2
- **GCP_DOCUMENT_AI_LOCATION**: The region where you created the processor
- **GOOGLE_APPLICATION_CREDENTIALS**: Path to your service account JSON key file
- **GCP_DOCUMENT_AI_ENABLED**: Set to `true` to enable Document AI (default: true)
- **ENABLE_OCR_FALLBACK**: Set to `true` to fallback to EasyOCR if GCP fails (default: true)

## Step 5: Install Dependencies

Install the required Python packages:

```bash
cd backend
pip install google-cloud-documentai>=2.20.0 google-auth>=2.23.0
```

Or use the updated requirements.txt:

```bash
pip install -r requirements.txt
```

## Step 6: Test the Setup

Run the test script to verify everything is working:

```bash
cd backend
python test_gcp_document_ai.py
```

This will check your configuration and test the Document AI service.

## Step 7: Start Your Application

Start your backend server:

```bash
cd backend
uvicorn app:app --reload --port 8000
```

The application will now use Google Cloud Document AI for OCR processing with EasyOCR as a fallback.

## Troubleshooting

### Common Issues

1. **Authentication Error**
   - Ensure `GOOGLE_APPLICATION_CREDENTIALS` points to a valid JSON key file
   - Check that the service account has the correct permissions

2. **Processor Not Found**
   - Verify the `GCP_DOCUMENT_AI_PROCESSOR_ID` is correct
   - Ensure the processor is in the same region as specified in `GCP_DOCUMENT_AI_LOCATION`

3. **API Not Enabled**
   - Make sure the Document AI API is enabled in your GCP project
   - Check that billing is enabled for your project

4. **Permission Denied**
   - Ensure the service account has the `Document AI API User` role
   - Check that the project ID is correct

### Logs and Monitoring

- Check the application logs for Document AI processing information
- Monitor usage in the GCP Console under **Document AI** > **Usage**
- Set up billing alerts to monitor costs

## Cost Considerations

- Document AI charges per page processed
- Current pricing: ~$1.50 per 1,000 pages for Document OCR
- Use the fallback to EasyOCR for development/testing to minimize costs
- Consider implementing caching for frequently processed documents

## Security Best Practices

1. **Key Management**
   - Store service account keys securely
   - Rotate keys regularly
   - Never commit keys to version control

2. **Access Control**
   - Use least privilege principle for service accounts
   - Regularly audit permissions
   - Consider using Workload Identity for production deployments

3. **Network Security**
   - Use VPC Service Controls for additional security
   - Monitor API access logs

## Production Deployment

For production deployments, consider:

1. **Workload Identity**: Instead of service account keys, use Workload Identity if deploying on GKE
2. **Regional Considerations**: Choose the region closest to your users for better performance
3. **Quotas and Limits**: Monitor and adjust quotas as needed
4. **Caching**: Implement caching to reduce API calls and costs
5. **Error Handling**: Ensure robust error handling and fallback mechanisms

## Support

- [Document AI Documentation](https://cloud.google.com/document-ai/docs)
- [Document AI Pricing](https://cloud.google.com/document-ai/pricing)
- [Google Cloud Support](https://cloud.google.com/support)