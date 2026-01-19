#!/usr/bin/env python3
"""
Setup script for NLP dependencies
This script helps install and configure NLTK dependencies
"""

import subprocess
import sys
import os
import ssl

def run_command(command, description):
    """Run a command and handle errors gracefully"""
    print(f"🔄 {description}...")
    try:
        result = subprocess.run(command, shell=True, check=True, 
                              capture_output=True, text=True)
        print(f"✅ {description} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ {description} failed: {e}")
        if e.stdout:
            print(f"stdout: {e.stdout}")
        if e.stderr:
            print(f"stderr: {e.stderr}")
        return False

def setup_nltk():
    """Setup NLTK with SSL workaround"""
    print("🔧 Setting up NLTK...")
    
    # Disable SSL verification for NLTK downloads (common in corporate environments)
    try:
        _create_unverified_https_context = ssl._create_unverified_context
    except AttributeError:
        pass
    else:
        ssl._create_default_https_context = _create_unverified_https_context
    
    # Import and download NLTK data
    try:
        import nltk
        
        # Download required NLTK data
        nltk_data = ['punkt', 'stopwords', 'wordnet', 'averaged_perceptron_tagger']
        for data in nltk_data:
            try:
                print(f"📥 Downloading NLTK {data}...")
                nltk.download(data, quiet=True)
                print(f"✅ Downloaded {data}")
            except Exception as e:
                print(f"⚠️  Warning: Could not download {data}: {e}")
        
        print("✅ NLTK setup completed")
        return True
    except ImportError:
        print("❌ NLTK not installed. Please install it first: pip install nltk")
        return False


def main():
    """Main setup function"""
    print("🚀 Setting up NLP dependencies for Luminate...")
    print("=" * 50)
    
    # Setup NLTK
    nltk_success = setup_nltk()
    print()
    
    # Summary
    print("=" * 50)
    print("📋 Setup Summary:")
    print(f"   NLTK: {'✅ Ready' if nltk_success else '❌ Issues'}")
    
    if nltk_success:
        print("\n🎉 NLTK is ready!")
        print("You can now run the FastAPI server.")
    else:
        print("\n⚠️  NLTK setup has issues.")
        print("The application may work with limited functionality.")
        print("Check the error messages above for troubleshooting.")

if __name__ == "__main__":
    main() 