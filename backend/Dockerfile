# Use Python 3.11 slim image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    cmake \
    pkg-config \
    libffi-dev \
    libssl-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /tmp/* \
    && rm -rf /var/tmp/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install CPU-only torch first (saves ~1.5GB vs default CUDA build).
# Downstream deps (docling, sentence-transformers) will reuse this.
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Make startup script executable
RUN chmod +x startup.sh

# Create necessary directories
RUN mkdir -p logs chroma_db courses figures

# NLTK data will be downloaded at runtime by the application

# Expose the port the app runs on
EXPOSE 8080

# Set environment variables
ENV PYTHONPATH=/app

# Run the application using startup script
CMD ["./startup.sh"]