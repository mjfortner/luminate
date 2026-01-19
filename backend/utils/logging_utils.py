import os
import sys
import logging
from datetime import datetime
from contextlib import contextmanager
from io import StringIO

class NullCharFilterFormatter(logging.Formatter):
    """Custom formatter that removes NULL characters and other problematic characters"""
    
    def format(self, record):
        # Get the original formatted message
        formatted = super().format(record)
        # Remove NULL characters and other problematic binary characters
        cleaned = formatted.replace('\x00', '').replace('\r', '').replace('\b', '')
        
        # Remove any other control characters except \n and \t
        cleaned = ''.join(char for char in cleaned if ord(char) >= 32 or char in '\n\t')
        
        # Ensure the string is valid UTF-8
        try:
            cleaned = cleaned.encode('utf-8', errors='replace').decode('utf-8')
        except (UnicodeDecodeError, UnicodeEncodeError):
            cleaned = repr(cleaned)  # Fallback to repr if encoding fails
            
        return cleaned

def setup_logging():
    """Setup logging to both console and file"""
    # Create logs directory if it doesn't exist
    os.makedirs("logs", exist_ok=True)
    
    # Create a unique log file for this session
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = f"logs/course_generation_{timestamp}.log"
    
    # Initialize log file with clean UTF-8 header to prevent NULL character issues
    try:
        with open(log_filename, 'w', encoding='utf-8') as f:
            f.write("")  # Ensure clean file initialization
    except Exception as e:
        print(f"Warning: Could not initialize log file: {e}")
    
    # Create custom formatter that filters NULL characters
    null_filter_formatter = NullCharFilterFormatter('%(asctime)s - %(levelname)s - %(message)s')
    
    # Create file handler with NULL character filtering and explicit UTF-8 encoding
    file_handler = logging.FileHandler(log_filename, mode='a', encoding='utf-8')  # Use append mode after initialization
    file_handler.setFormatter(null_filter_formatter)
    
    # Create console handler with NULL character filtering  
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(null_filter_formatter)
    
    # Configure main logging (goes to both console and file)
    logging.basicConfig(
        level=logging.INFO,
        handlers=[file_handler, console_handler]
    )
    
    # Create a custom logger for LLM interactions (file only)
    llm_logger = logging.getLogger('llm_interactions')
    llm_logger.setLevel(logging.INFO)
    
    # Prevent LLM logger from propagating to console
    llm_logger.propagate = False
    
    # Create file handler for LLM interactions with explicit UTF-8 encoding
    llm_log_filename = f"logs/llm_calls_{timestamp}.log"
    
    # Initialize LLM log file cleanly
    try:
        with open(llm_log_filename, 'w', encoding='utf-8') as f:
            f.write("")  # Ensure clean file initialization
    except Exception as e:
        print(f"Warning: Could not initialize LLM log file: {e}")
        
    llm_file_handler = logging.FileHandler(llm_log_filename, mode='a', encoding='utf-8')  # Use append mode after initialization
    llm_file_handler.setLevel(logging.INFO)
    
    # Create formatter for LLM interactions with NULL character filtering
    llm_formatter = NullCharFilterFormatter('%(asctime)s - %(message)s')
    llm_file_handler.setFormatter(llm_formatter)
    
    # Add handler to LLM logger (file only, no console)
    llm_logger.addHandler(llm_file_handler)
    
    # Mute noisy third-party loggers to reduce log clutter
    # Azure SDK
    logging.getLogger('azure').setLevel(logging.WARNING)
    logging.getLogger('azure.core').setLevel(logging.WARNING)
    logging.getLogger('azure.identity').setLevel(logging.WARNING)
    logging.getLogger('azure.ai').setLevel(logging.WARNING)
    
    # HTTP requests
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    
    # Other potential noisy loggers
    logging.getLogger('mistralai').setLevel(logging.WARNING)
    logging.getLogger('openai').setLevel(logging.WARNING)
    
    logging.info(f"🔧 Logging initialized - Course generation log: {log_filename}")
    logging.info(f"🔧 LLM interactions log: {llm_log_filename}")
    logging.info(f"🔇 Muted noisy third-party API loggers")
    
    return llm_logger

class StdoutToLogger:
    """
    Capture stdout and redirect to logger
    """
    def __init__(self, logger, log_level=logging.INFO):
        self.logger = logger
        self.log_level = log_level
        self.linebuf = ''
        
    def write(self, buf):
        # Handle NULL characters and clean the buffer immediately
        if buf:
            # Remove NULL characters, carriage returns, and other problematic characters
            cleaned_buf = buf.replace('\x00', '').replace('\r', '').replace('\b', '')
            if cleaned_buf:
                # Buffer lines to avoid partial line logging
                self.linebuf += cleaned_buf
                while '\n' in self.linebuf:
                    line, self.linebuf = self.linebuf.split('\n', 1)
                    # Clean the line again and remove any remaining NULL characters
                    clean_line = line.replace('\x00', '').strip()
                    if clean_line:  # Only log non-empty lines
                        self.logger.log(self.log_level, clean_line)
                        
    def flush(self):
        # Log any remaining content in buffer with NULL character filtering
        if self.linebuf.strip():
            clean_line = self.linebuf.replace('\x00', '').strip()
            if clean_line:
                self.logger.log(self.log_level, clean_line)
            self.linebuf = ''

@contextmanager
def capture_stdout_to_logs():
    """
    Context manager to capture all stdout (print statements) and redirect to logging
    """
    # Get the main logger
    logger = logging.getLogger()
    
    # Create stdout capturer
    stdout_capturer = StdoutToLogger(logger, logging.INFO)
    
    # Save original stdout
    original_stdout = sys.stdout
    
    try:
        # Redirect stdout to our capturer
        sys.stdout = stdout_capturer
        yield stdout_capturer
    finally:
        # Restore original stdout
        sys.stdout = original_stdout
        # Flush any remaining content
        stdout_capturer.flush()

def get_llm_logger():
    """Get the existing LLM logger or None if not initialized
    
    This ensures all LLM calls log to the same file when a logger exists.
    If no logger exists, returns None and the LLM service will handle it.
    """
    logger_name = 'llm_interactions'
    
    # Check if the logger exists and has handlers (meaning it's properly initialized)
    if logger_name in logging.Logger.manager.loggerDict:
        logger = logging.getLogger(logger_name)
        if logger.handlers:  # Has handlers, so it's properly set up
            return logger
    
    # No logger exists or it's not properly initialized
    return None