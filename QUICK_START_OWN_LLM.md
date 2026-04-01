# Quick Start: Using Your Own LLM Instead of Claude API

## TL;DR - For Immediate Testing

### Step 1: Install & Run Ollama (Fastest Option)

```bash
# macOS
brew install ollama
ollama serve

# Linux
curl https://ollama.ai/install.sh | sh
ollama serve

# Windows
# Download from https://ollama.ai/download
```

In another terminal:
```bash
# Download a model (first time only)
ollama pull mistral  # ~4.1GB
# or
ollama pull llama2   # ~3.8GB
```

### Step 2: Update Your Code

Replace this:
```python
from anthropic import Anthropic

client = Anthropic(api_key="sk-...")
```

With this:
```python
from llm_providers import get_llm_provider

llm = get_llm_provider("ollama")
```

### Step 3: Use the Same Methods

```python
# Before (Claude)
response = client.messages.create(...)

# After (Your LLM)
result = llm.categorize_image(image_description)
```

---

## Quick Setup Options (Choose One)

### Option A: Local Testing (5 minutes)

**Install Ollama:**
```bash
brew install ollama  # macOS
# or download from ollama.ai
```

**Start Ollama:**
```bash
ollama serve
# Ollama running on http://localhost:11434
```

**Update .env:**
```
LLM_TYPE=ollama
OLLAMA_SERVER=http://localhost:11434
OLLAMA_MODEL=mistral
```

**Test:**
```python
from llm_providers import get_llm_provider

llm = get_llm_provider()
result = llm.categorize_image("Red octagonal STOP sign")
print(result)
```

---

### Option B: Intranet Deployment (30 minutes)

**On Internal Server:**

```bash
# Install Docker
sudo apt-get install docker.io

# Pull Ollama
docker pull ollama/ollama

# Run on port 11434 (accessible internally)
docker run -d \
  -p 11434:11434 \
  --name smart-llm \
  --restart always \
  ollama/ollama

# Pull model
docker exec smart-llm ollama pull mistral
```

**On Your App Server:**

Update .env:
```
LLM_TYPE=ollama
OLLAMA_SERVER=http://llm-server.internal:11434
OLLAMA_MODEL=mistral
```

That's it! No external API calls. Everything stays on your network.

---

### Option C: Docker Compose (Entire Stack)

Create `docker-compose.yml`:

```yaml
version: '3.8'

services:
  # LLM Service
  llm:
    image: ollama/ollama:latest
    ports:
      - "11434:11434"
    volumes:
      - llm_data:/root/.ollama
    restart: always
    environment:
      - OLLAMA_HOST=0.0.0.0:11434

  # Your Application
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - LLM_TYPE=ollama
      - OLLAMA_SERVER=http://llm:11434
      - OLLAMA_MODEL=mistral
    depends_on:
      - llm
    restart: always

volumes:
  llm_data:
```

**Start:**
```bash
docker-compose up -d
```

---

## Model Selection Guide

### For Infrastructure Images (Your Use Case)

| Model | Size | Speed | Quality | Best For |
|-------|------|-------|---------|----------|
| **Mistral 7B** | 4.1GB | Fast | Good | ✓ Recommended |
| **Llama 2** | 3.8GB | Fast | Good | Also good |
| **Neural Chat** | 1.9GB | Very Fast | OK | Mobile/Low RAM |
| **Llama 2 70B** | 39GB | Slow | Excellent | High accuracy needed |

```bash
# Download Mistral (recommended)
ollama pull mistral

# Or try Llama 2
ollama pull llama2

# Or Neural Chat (smaller)
ollama pull neural-chat
```

---

## Implementation in Your App

### Current Code (Claude)

```python
# original_code.py
from anthropic import Anthropic

def process_image(image_description):
    client = Anthropic()
    
    response = client.messages.create(
        model="claude-opus-4-6",
        messages=[
            {"role": "user", "content": f"Categorize: {image_description}"}
        ]
    )
    
    return response.content[0].text
```

### Updated Code (Your LLM)

```python
# updated_code.py
from llm_providers import get_llm_provider

def process_image(image_description):
    llm = get_llm_provider()  # Reads LLM_TYPE from env
    
    result = llm.categorize_image(image_description)
    
    return result
```

### Even Better (Abstraction)

```python
# config.py
import os
from llm_providers import get_llm_provider

class Config:
    LLM = get_llm_provider(os.getenv("LLM_TYPE", "claude"))

# app.py
from config import Config

def process_image(description):
    return Config.LLM.categorize_image(description)
```

---

## Testing: Claude vs Your Model

```python
# test_both.py
from llm_providers import ClaudeProvider, OllamaProvider

# Test images
test_cases = [
    "Red octagonal sign with STOP",
    "Yellow cylindrical bollards around cabinet",
    "White dashed lane markings on asphalt",
    "Vertical traffic light with red on top"
]

print("Comparing Claude API vs Ollama...\n")

claude = ClaudeProvider()
ollama = OllamaProvider()

for test in test_cases:
    print(f"Test: {test}")
    print(f"  Claude: {claude.categorize_image(test)}")
    print(f"  Ollama: {ollama.categorize_image(test)}")
    print()
```

---

## Cost Comparison

| Provider | Cost | Infrastructure |
|----------|------|-----------------|
| Claude API | $$ per API call | None (external) |
| Ollama Local | FREE | Your GPU/CPU |
| Ollama Intranet | FREE | Internal server |
| HF Inference | $$ per call | Their servers |
| LM Studio | FREE | Your hardware |

---

## Migration Checklist

- [ ] Choose model (Mistral recommended)
- [ ] Install Ollama or setup provider
- [ ] Download model (`ollama pull mistral`)
- [ ] Create `.env` file with LLM_TYPE=ollama
- [ ] Update imports in your code
- [ ] Test with `llm_providers.py` example
- [ ] Compare results with Claude API
- [ ] Update prompts if needed
- [ ] Deploy to intranet
- [ ] Remove Claude API dependency

---

## Troubleshooting

### "Connection refused"
```
→ Ollama not running
→ Run: ollama serve (in another terminal)
→ Check: http://localhost:11434/api/tags
```

### "Model not found"
```
→ Download model first
→ Run: ollama pull mistral
→ Check: ollama list
```

### "Out of memory"
```
→ Use smaller model (Mistral 7B instead of Llama 70B)
→ Or enable CUDA: export CUDA_VISIBLE_DEVICES=0
```

### "Too slow"
```
→ Check GPU is being used: nvidia-smi
→ Use quantized models (GGUF format)
→ Increase inference parameters
```

### "Results worse than Claude"
```
→ Adjust prompts (few-shot examples help)
→ Try different model
→ Fine-tune on your data
→ Use Claude temporarily while improving
```

---

## Next Steps

1. **Immediate:** Try Ollama locally (5 min)
2. **Short-term:** Integrate into your app (1-2 hours)
3. **Medium-term:** Test on intranet server (1 day)
4. **Long-term:** Fine-tune model on your images (1-2 weeks)

---

## Support Resources

- **Ollama Docs:** https://ollama.ai/
- **Model Library:** https://ollama.ai/library
- **Hugging Face:** https://huggingface.co/models
- **LM Studio:** https://lmstudio.ai/

---

## Example: Full Integration

```python
# app.py
import os
from dotenv import load_dotenv
from llm_providers import get_llm_provider

# Load environment
load_dotenv()

# Get configured provider
llm = get_llm_provider()

def tag_image(image_description):
    """Complete flow using your own LLM"""
    
    # Step 1: Categorize
    category = llm.categorize_image(image_description)
    print(f"Category: {category}")
    
    # Step 2: Extract fields
    fields = llm.extract_fields(
        feature_type=category.get("type"),
        description=category.get("description")
    )
    print(f"Fields: {fields}")
    
    # Return combined result
    return {
        "categorization": category,
        "extraction": fields
    }

# Usage
if __name__ == "__main__":
    result = tag_image("Red octagonal sign with white STOP text")
    print("\nFinal Result:")
    print(result)
```

Run it:
```bash
# Terminal 1: Start Ollama
ollama serve

# Terminal 2: Run app
python app.py
```

That's it! You're now using your own LLM! 🎉
