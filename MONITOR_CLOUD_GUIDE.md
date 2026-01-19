Checking Logs

  Frontend logs:
  gcloud run services logs read luminate-frontend --region=us-central1 --limit=50

  Backend logs:
  gcloud run services logs read luminate-backend --region=us-central1 --limit=50

  Live log streaming:
  gcloud run services logs tail luminate-frontend --region=us-central1

  Access Control

  Currently: Yes, anyone can use it - you deployed with --allow-unauthenticated

  To restrict access:
  # Remove public access
  gcloud run services remove-iam-policy-binding luminate-frontend \
    --region=us-central1 \
    --member="allUsers" \
    --role="roles/run.invoker"

  # Add specific users/groups
  gcloud run services add-iam-policy-binding luminate-frontend \
    --region=us-central1 \
    --member="user:email@example.com" \
    --role="roles/run.invoker"

  Changing Frontend URL

  Option 1: Custom Domain
  # Map a custom domain
  gcloud run domain-mappings create --service=luminate-frontend --domain=learn-luminate.com --region=us-central1

  Option 2: Different Service Name
  # Deploy with new name
  gcloud run deploy my-custom-name --source . --region=us-central1
  --allow-unauthenticated

  Option 3: Different Region
  # Deploy to different region (changes URL)
  gcloud run deploy luminate-frontend --source . --region=us-east1
  --allow-unauthenticated

  Your current URLs:
  - Frontend: https://luminate-frontend-915201595309.us-central1.run.app
  - Backend: https://luminate-backend-915201595309.us-central1.run.app

  The number 915201595309 is your Google Cloud project number and can't be changed.