# Use Node.js 20 Alpine image
FROM node:20-alpine AS base

# Install dependencies only when needed
FROM base AS deps
RUN apk add --no-cache libc6-compat
WORKDIR /app

# Copy package files
COPY package*.json ./
RUN npm ci

# Rebuild the source code only when needed
FROM base AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Set environment variables for build (will be overridden by Cloud Run)
ENV NEXT_PUBLIC_API_URL=https://luminate-backend-915201595309.us-central1.run.app
ENV NEXT_PUBLIC_SUPABASE_URL=https://osocyodnbqhtqtsqaeib.supabase.co
ENV NEXT_PUBLIC_SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im9zb2N5b2RuYnFodHF0c3FhZWliIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NTM5MjA4NzksImV4cCI6MjA2OTQ5Njg3OX0.cRrcfyExpagWHE5swsOXPFAKOBCghPPza68At7p9iBQ

# Clear any existing build cache and build fresh
RUN rm -rf .next
RUN npm run build

# Production image, copy all the files and run next
FROM base AS runner
WORKDIR /app

ENV NODE_ENV=production

RUN addgroup --system --gid 1001 nodejs
RUN adduser --system --uid 1001 nextjs

# Copy the entire built application and node_modules
COPY --from=deps /app/node_modules ./node_modules
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next ./.next
COPY --from=builder /app/package*.json ./

USER nextjs

EXPOSE 3000

ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

CMD ["npm", "start"]