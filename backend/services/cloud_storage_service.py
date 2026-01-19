"""
Cloud Storage Service for Google Cloud Storage
Handles persistent storage of courses, user progress, and uploaded files
"""

import os
import json
import logging
from typing import Dict, Any, Optional, List
from google.cloud import storage
from google.cloud.exceptions import NotFound, GoogleCloudError

logger = logging.getLogger(__name__)

class CloudStorageService:
    def __init__(self, bucket_name: str = None):
        """Initialize Cloud Storage service"""
        self.bucket_name = bucket_name or os.getenv('GCS_BUCKET_NAME', 'luminate-app-storage')
        self.client = None
        self.bucket = None
        
        # Only initialize if running in Cloud Run
        if os.getenv('K_SERVICE'):  # Cloud Run environment variable
            try:
                self.client = storage.Client()
                self.bucket = self.client.bucket(self.bucket_name)
                logger.info(f"✅ Cloud Storage initialized with bucket: {self.bucket_name}")
            except Exception as e:
                logger.error(f"❌ Failed to initialize Cloud Storage: {e}")
        else:
            logger.info("🏠 Running locally - using file system storage")
    
    def is_available(self) -> bool:
        """Check if Cloud Storage is available"""
        return self.client is not None and self.bucket is not None
    
    def save_json(self, file_path: str, data: Dict[str, Any]) -> bool:
        """Save JSON data to Cloud Storage or local file"""
        try:
            json_content = json.dumps(data, indent=2, ensure_ascii=False)
            
            if self.is_available():
                # Save to Cloud Storage
                blob = self.bucket.blob(file_path)
                blob.upload_from_string(json_content, content_type='application/json')
                logger.info(f"📁 Saved {file_path} to Cloud Storage")
                return True
            else:
                # Save locally
                os.makedirs(os.path.dirname(file_path) if os.path.dirname(file_path) else '.', exist_ok=True)
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(json_content)
                logger.info(f"📁 Saved {file_path} locally")
                return True
                
        except Exception as e:
            logger.error(f"❌ Failed to save {file_path}: {e}")
            return False
    
    def load_json(self, file_path: str, default: Dict[str, Any] = None) -> Dict[str, Any]:
        """Load JSON data from Cloud Storage or local file"""
        try:
            if self.is_available():
                # Load from Cloud Storage
                try:
                    blob = self.bucket.blob(file_path)
                    json_content = blob.download_as_text()
                    data = json.loads(json_content)
                    logger.info(f"📂 Loaded {file_path} from Cloud Storage")
                    return data
                except NotFound:
                    logger.info(f"📂 File {file_path} not found in Cloud Storage, using default")
                    return default or {}
            else:
                # Load locally
                if os.path.exists(file_path):
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    logger.info(f"📂 Loaded {file_path} locally")
                    return data
                else:
                    logger.info(f"📂 File {file_path} not found locally, using default")
                    return default or {}
                    
        except Exception as e:
            logger.error(f"❌ Failed to load {file_path}: {e}")
            return default or {}
    
    def save_file(self, file_path: str, content: bytes, content_type: str = 'application/octet-stream') -> bool:
        """Save binary file to Cloud Storage or local file"""
        try:
            if self.is_available():
                # Save to Cloud Storage
                blob = self.bucket.blob(file_path)
                blob.upload_from_string(content, content_type=content_type)
                logger.info(f"📁 Saved binary file {file_path} to Cloud Storage")
                return True
            else:
                # Save locally
                os.makedirs(os.path.dirname(file_path) if os.path.dirname(file_path) else '.', exist_ok=True)
                with open(file_path, 'wb') as f:
                    f.write(content)
                logger.info(f"📁 Saved binary file {file_path} locally")
                return True
                
        except Exception as e:
            logger.error(f"❌ Failed to save binary file {file_path}: {e}")
            return False
    
    def load_file(self, file_path: str) -> Optional[bytes]:
        """Load binary file from Cloud Storage or local file"""
        try:
            if self.is_available():
                # Load from Cloud Storage
                try:
                    blob = self.bucket.blob(file_path)
                    content = blob.download_as_bytes()
                    logger.info(f"📂 Loaded binary file {file_path} from Cloud Storage")
                    return content
                except NotFound:
                    logger.info(f"📂 Binary file {file_path} not found in Cloud Storage")
                    return None
            else:
                # Load locally
                if os.path.exists(file_path):
                    with open(file_path, 'rb') as f:
                        content = f.read()
                    logger.info(f"📂 Loaded binary file {file_path} locally")
                    return content
                else:
                    logger.info(f"📂 Binary file {file_path} not found locally")
                    return None
                    
        except Exception as e:
            logger.error(f"❌ Failed to load binary file {file_path}: {e}")
            return None
    
    def delete_file(self, file_path: str) -> bool:
        """Delete file from Cloud Storage or local file system"""
        try:
            if self.is_available():
                # Delete from Cloud Storage
                blob = self.bucket.blob(file_path)
                blob.delete()
                logger.info(f"🗑️ Deleted {file_path} from Cloud Storage")
                return True
            else:
                # Delete locally
                if os.path.exists(file_path):
                    os.remove(file_path)
                    logger.info(f"🗑️ Deleted {file_path} locally")
                    return True
                else:
                    logger.info(f"🗑️ File {file_path} not found locally")
                    return False
                    
        except Exception as e:
            logger.error(f"❌ Failed to delete {file_path}: {e}")
            return False
    
    def list_files(self, prefix: str = "") -> List[str]:
        """List files with given prefix"""
        try:
            if self.is_available():
                # List from Cloud Storage
                blobs = self.bucket.list_blobs(prefix=prefix)
                files = [blob.name for blob in blobs]
                logger.info(f"📋 Listed {len(files)} files with prefix '{prefix}' from Cloud Storage")
                return files
            else:
                # List locally (simplified implementation)
                files = []
                if os.path.exists(prefix):
                    if os.path.isfile(prefix):
                        files = [prefix]
                    else:
                        for root, dirs, filenames in os.walk(prefix):
                            for filename in filenames:
                                files.append(os.path.join(root, filename))
                logger.info(f"📋 Listed {len(files)} files with prefix '{prefix}' locally")
                return files
                
        except Exception as e:
            logger.error(f"❌ Failed to list files with prefix '{prefix}': {e}")
            return []

# Global instance
cloud_storage = CloudStorageService()