# Luminate GCP Deployment Guide

This guide will help you deploy the Luminate application to Google Cloud Platform using Cloud Run.

## Prerequisites

1. Google Cloud account with billing enabled
2. Google Cloud CLI installed and authenticated
3. Docker installed (optional, Cloud Build will handle this)

## Step 1: Initial Setup

1. **Authenticate with Google Cloud:**
   ```bash
   gcloud auth login
   ```

2. **Create a new GCP project (if needed):**
   ```bash
   gcloud projects create luminate-app-[UNIQUE-ID] --name="Luminate App"
   export PROJECT_ID=luminate-app-[UNIQUE-ID]
   gcloud config set project $PROJECT_ID
   ```

3. **Enable billing for your project** (required for Cloud Run)
   - Go to the [Google Cloud Console](https://console.cloud.google.com)
   - Select your project
   - Go to Billing and link a billing account

## Step 2: Enable Required APIs

```bash
gcloud services enable run.googleapis.com
gcloud services enable cloudbuild.googleapis.com
gcloud services enable secretmanager.googleapis.com
gcloud services enable storage.googleapis.com
```

## Step 3: Create Cloud Storage Bucket

Create a bucket for persistent data storage:

```bash
PROJECT_ID=$(gcloud config get-value project)
REGION="us-central1"
BUCKET_NAME="${PROJECT_ID}-storage"

gsutil mb -p $PROJECT_ID -c STANDARD -l $REGION gs://$BUCKET_NAME/
```

## Step 4: Create Secrets for API Keys

Create secrets for your API keys:

```bash
# Create secrets from your .env file
echo "YOUR_OPENAI_API_KEY" | gcloud secrets create openai-api-key --data-file=-
echo "YOUR_ANTHROPIC_API_KEY" | gcloud secrets create anthropic-api-key --data-file=-
echo "YOUR_GOOGLE_API_KEY" | gcloud secrets create google-api-key --data-file=-
```

## Step 5: Deploy Backend

```bash
cd backend

gcloud run deploy luminate-backend \
    --source . \
    --platform managed \
    --region us-central1 \
    --allow-unauthenticated \
    --memory 2Gi \
    --cpu 1 \
    --timeout 3600 \
    --max-instances 10 \
    --set-env-vars="PYTHONPATH=/app,GCS_BUCKET_NAME=$BUCKET_NAME" \
    --set-secrets="OPENAI_API_KEY=openai-api-key:latest,ANTHROPIC_API_KEY=anthropic-api-key:latest,GOOGLE_API_KEY=google-api-key:latest"
```

**Get the backend URL:**
```bash
BACKEND_URL=$(gcloud run services describe luminate-backend --platform managed --region us-central1 --format 'value(status.url)')
echo "Backend URL: $BACKEND_URL"
```

## Step 6: Deploy Frontend

```bash
cd ../frontend

gcloud run deploy luminate-frontend \
    --source . \
    --platform managed \
    --region us-central1 \
    --allow-unauthenticated \
    --memory 1Gi \
    --cpu 1 \
    --max-instances 5 \
    --set-env-vars="NEXT_PUBLIC_API_URL=$BACKEND_URL"
```

**Get the frontend URL:**
```bash
FRONTEND_URL=$(gcloud run services describe luminate-frontend --platform managed --region us-central1 --format 'value(status.url)')
echo "Frontend URL: $FRONTEND_URL"
```

## Step 7: Update CORS Settings

Update the backend to allow the frontend domain:

```bash
gcloud run services update luminate-backend \
    --region us-central1 \
    --set-env-vars="FRONTEND_URL=$FRONTEND_URL"
```

## Step 8: Test Your Deployment

1. Visit your frontend URL
2. Try uploading a PDF and generating a course
3. Monitor logs:
   ```bash
   gcloud run logs tail luminate-backend --region us-central1
   gcloud run logs tail luminate-frontend --region us-central1
   ```

## Troubleshooting

### Common Issues:

1. **Authentication errors:** Ensure your API keys are correctly set in secrets
2. **CORS errors:** Make sure the frontend URL is added to CORS_ORIGINS
3. **Memory issues:** Increase memory allocation for the backend service
4. **Cold start timeouts:** Consider using Cloud Run's minimum instances feature

### Useful Commands:

```bash
# View service details
gcloud run services describe luminate-backend --region us-central1

# Update environment variables
gcloud run services update luminate-backend --set-env-vars="NEW_VAR=value" --region us-central1

# Scale services
gcloud run services update luminate-backend --min-instances=1 --region us-central1
```

## Cost Optimization

- Cloud Run charges only for actual usage
- Consider setting max-instances to control costs
- Use minimum instances only if you need to avoid cold starts
- Monitor usage in the GCP Console

## Next Steps

1. Set up custom domain (optional)
2. Add monitoring and alerting
3. Set up CI/CD pipeline
4. Configure load balancing if needed

## Support

If you encounter issues:
1. Check the deployment logs
2. Verify all API keys are working
3. Ensure billing is enabled on your GCP project
4. Check that all required APIs are enabled