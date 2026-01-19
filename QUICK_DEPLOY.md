# Quick Deploy to Google Cloud

## Automated Deployment (Recommended)

1. **Set your project ID in the deploy script:**
   ```bash
   export PROJECT_ID="your-unique-project-id"
   sed -i '' "s/luminate-app/$PROJECT_ID/g" deploy.sh
   ```

2. **Run the automated deployment:**
   ```bash
   ./deploy.sh
   ```

The script will:
- Enable required APIs
- Create Cloud Storage bucket
- Create secrets from your .env file
- Deploy backend and frontend
- Configure networking

## Manual Steps Required

After running the script, you need to:

1. **Enable billing** in the Google Cloud Console for your project
2. **Test the deployment** by visiting the frontend URL
3. **Monitor logs** for any issues

## What Gets Deployed

- **Backend**: FastAPI server on Cloud Run with 2GB memory
- **Frontend**: Next.js app on Cloud Run with 1GB memory
- **Storage**: Cloud Storage bucket for persistent data
- **Secrets**: API keys stored in Secret Manager

## URLs

After deployment, you'll get:
- Frontend URL: `https://luminate-frontend-[hash]-uc.a.run.app`
- Backend URL: `https://luminate-backend-[hash]-uc.a.run.app`

## Troubleshooting

If deployment fails:
1. Check that billing is enabled
2. Verify your API keys in the `.env` file
3. Check the logs: `gcloud run logs tail luminate-backend --region us-central1`

## Cost Estimate

- Cloud Run: Pay per request (likely $1-5/month for light usage)
- Cloud Storage: ~$0.02/GB/month
- Secrets Manager: $0.06/secret/month

Total estimated cost for light usage: $5-10/month