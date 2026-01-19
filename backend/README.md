# Byndr Backend - Multi-Provider LLM Support

This backend now supports multiple LLM providers for course generation.

## Supported Providers

### OpenAI
- Models: `gpt-4o`, `gpt-4o-mini`, `gpt-3.5-turbo`, `o3`, `o4-mini`
- Environment variable: `OPENAI_API_KEY`

### Anthropic
- Models: `claude-4-opus-20250514`, `claude-4-sonnet-20250514`, `claude-3-5-sonnet-20241022`, `claude-3-5-opus-20240229`, `claude-3-5-haiku-20240307`
- Environment variable: `ANTHROPIC_API_KEY`

## Configuration

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Set Environment Variables
Create a `.env` file in the backend directory:
```env
OPENAI_API_KEY=your_openai_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here
```

### 3. Model Configuration
The models used for different tasks are configured in `app.py`:

```python
MODEL_CONFIG = {
    "structure_generation": "claude-4-opus-20250514",  # Anthropic for structure
    "content_generation": "gpt-4o",                    # OpenAI for content
    "quiz_generation": "gpt-4o-mini",                  # OpenAI for quizzes
    "emergency_fallback": "gpt-3.5-turbo",             # OpenAI fallback
}
```

## Testing

### Test LLM Providers
Visit `http://localhost:8000/api/test-llm` to test if both providers are working correctly.

### Health Check
Visit `http://localhost:8000/api/health` for basic health check.

## Usage

The system automatically detects which provider to use based on the model name. You can switch between providers by changing the model names in `MODEL_CONFIG`.

### Example Model Switches

**Use OpenAI for everything:**
```python
MODEL_CONFIG = {
    "structure_generation": "o3",
    "content_generation": "gpt-4o",
    "quiz_generation": "gpt-4o-mini",
    "emergency_fallback": "gpt-3.5-turbo",
}
```

**Use Anthropic for everything:**
```python
MODEL_CONFIG = {
    "structure_generation": "claude-4-opus-20250514",
    "content_generation": "claude-4-sonnet-20250514",
    "quiz_generation": "claude-3-5-haiku-20240307",
    "emergency_fallback": "claude-3-5-haiku-20240307",
}
```

## Error Handling

- Missing API keys will result in clear error messages
- Rate limiting is handled automatically
- Fallback models are used if primary models fail
- All LLM calls are logged for debugging

## Cost Optimization

- Structure generation uses Claude 4 Opus (high quality, called once per course)
- Content generation uses GPT-4o (high quality, called multiple times)
- Quiz generation uses GPT-4o-mini (efficient for structured tasks)
- Emergency fallback uses GPT-3.5-turbo (cheapest option) 