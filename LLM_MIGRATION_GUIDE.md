# Migration Guide: Claude API → Your Own LLM

## Overview
You're transitioning from Claude API to your own LLM model for categorization and field extraction.

---

## Step 1: Choose Your LLM Model

### Option A: Open Source Models (Recommended for flexibility)
```
✓ Llama 2 (7B, 13B, 70B variants)
✓ Mistral 7B
✓ Phi-2
✓ Open-source fine-tuned models
```

**Pros:** Free, customizable, can fine-tune for infrastructure images
**Cons:** Need GPU/inference infrastructure

### Option B: Custom Fine-Tuned Model
```
Your own model trained on infrastructure dataset
```

**Pros:** Best accuracy for your specific use case
**Cons:** Requires training data and expertise

### Option C: Third-party On-Prem LLM Solutions
```
Ollama, LM Studio, Hugging Face Inference API (private)
```

---

## Step 2: Architecture Decision

### Current Setup (Claude API)
```
Your App → HTTP → Claude API → Response
         (External, Cloud)
```

### New Setup Options

#### Option A: Local Development
```
Your App → Local LLM Server → Model Inference → Response
         (Same Machine)
```

#### Option B: On-Premise Intranet
```
User Interface → LLM Service (Internal Network) → Model
              → Database (Internal)
         (Private Network, No external calls)
```

#### Option C: Hybrid (Development + Production)
```
Development: Local Model
Production: On-Prem Server or Cloud Instance
```

---

## Step 3: Implementation Code Structure

### Current Implementation (Claude API)
```python
from anthropic import Anthropic

client = Anthropic()

def categorize_image(image_description):
    response = client.messages.create(
        model="claude-opus-4-6",
        messages=[{
            "role": "user",
            "content": f"Categorize: {image_description}"
        }]
    )
    return response.content[0].text
```

### New Implementation Pattern (Your Own LLM)

#### Option 1: Using Ollama (Easiest)
```python
import requests
import json

class LocalLLMProvider:
    def __init__(self, model_name="mistral", server_url="http://localhost:11434"):
        self.model = model_name
        self.server_url = server_url
    
    def categorize_image(self, image_description):
        payload = {
            "model": self.model,
            "prompt": f"Categorize infrastructure feature: {image_description}",
            "stream": False
        }
        
        response = requests.post(
            f"{self.server_url}/api/generate",
            json=payload
        )
        
        return response.json()["response"]
    
    def extract_fields(self, feature_data):
        payload = {
            "model": self.model,
            "prompt": f"Extract fields: {feature_data}",
            "stream": False
        }
        
        response = requests.post(
            f"{self.server_url}/api/generate",
            json=payload
        )
        
        return response.json()["response"]

# Usage
llm = LocalLLMProvider()
category = llm.categorize_image("Red octagonal sign with STOP")
fields = llm.extract_fields(category)
```

#### Option 2: Using Hugging Face Transformers
```python
from transformers import pipeline

class HFLLMProvider:
    def __init__(self, model_id="mistralai/Mistral-7B-Instruct-v0.1"):
        self.pipeline = pipeline(
            "text-generation",
            model=model_id,
            device=0  # GPU device
        )
    
    def categorize_image(self, image_description):
        prompt = f"Categorize: {image_description}"
        result = self.pipeline(prompt, max_length=500)
        return result[0]["generated_text"]
    
    def extract_fields(self, feature_data):
        prompt = f"Extract fields: {feature_data}"
        result = self.pipeline(prompt, max_length=500)
        return result[0]["generated_text"]
```

#### Option 3: Using LM Studio (GUI + API)
```python
class LMStudioProvider:
    def __init__(self, server_url="http://localhost:1234"):
        self.server_url = server_url
    
    def categorize_image(self, image_description):
        payload = {
            "messages": [
                {"role": "user", "content": f"Categorize: {image_description}"}
            ],
            "temperature": 0.7,
            "max_tokens": 500
        }
        
        response = requests.post(
            f"{self.server_url}/v1/chat/completions",
            json=payload,
            headers={"Content-Type": "application/json"}
        )
        
        return response.json()["choices"][0]["message"]["content"]
```

---

## Step 4: Deployment Options

### For Intranet (On-Premise)

#### Option 1: Ollama on Internal Server
```bash
# On internal server
docker pull ollama/ollama
docker run -d -p 11434:11434 --name ollama ollama/ollama

# Pull model (Mistral, Llama, etc.)
docker exec ollama ollama pull mistral

# Internal URL for your app:
# http://internal-server:11434/api/generate
```

#### Option 2: Hugging Face Text Generation Service (Self-Hosted)
```bash
# Using text-generation-webui on internal server
git clone https://github.com/oobabooga/text-generation-webui
cd text-generation-webui
python start_server.py

# Access on intranet: http://internal-server:7860
```

#### Option 3: LM Studio Server Mode
```bash
# Download LM Studio
# Load model in UI
# Go to Settings → LM Studio Server
# Start server on port 1234 (accessible internally)
```

---

## Step 5: Update Your Application

### Create Abstraction Layer

```python
# llm_provider.py

class LLMProvider:
    """Abstract base class for LLM implementations"""
    
    def categorize_image(self, image_description: str) -> dict:
        raise NotImplementedError
    
    def extract_fields(self, feature_type: str, description: str) -> dict:
        raise NotImplementedError

# Use in your app:
from llm_provider import LLMProvider

def process_image(image_path, llm_provider: LLMProvider):
    description = analyze_image(image_path)
    
    # Step 1: Categorization
    category = llm_provider.categorize_image(description)
    
    # Step 2: Field Extraction
    fields = llm_provider.extract_fields(
        category["type"],
        category["description"]
    )
    
    return {
        "category": category,
        "fields": fields
    }
```

### Configuration (Environment-Based)

```python
# config.py

import os

LLM_TYPE = os.getenv("LLM_TYPE", "ollama")  # ollama, huggingface, lm-studio, claude

if LLM_TYPE == "ollama":
    from providers.ollama_provider import OllamaProvider
    llm = OllamaProvider(
        server_url=os.getenv("LLM_SERVER", "http://localhost:11434"),
        model=os.getenv("LLM_MODEL", "mistral")
    )

elif LLM_TYPE == "huggingface":
    from providers.hf_provider import HFLLMProvider
    llm = HFLLMProvider(model_id=os.getenv("HF_MODEL_ID"))

elif LLM_TYPE == "lm-studio":
    from providers.lm_studio_provider import LMStudioProvider
    llm = LMStudioProvider(server_url=os.getenv("LMS_URL", "http://localhost:1234"))

elif LLM_TYPE == "claude":
    from providers.claude_provider import ClaudeProvider
    llm = ClaudeProvider(api_key=os.getenv("ANTHROPIC_API_KEY"))
```

### Environment Variables

```bash
# .env (Local/Development)
LLM_TYPE=ollama
LLM_SERVER=http://localhost:11434
LLM_MODEL=mistral

# OR for cloud

# .env.production (Intranet)
LLM_TYPE=ollama
LLM_SERVER=http://llm-server.internal:11434
LLM_MODEL=mistral

# OR for HF

# .env.hf
LLM_TYPE=huggingface
HF_MODEL_ID=mistralai/Mistral-7B-Instruct-v0.1
```

---

## Step 6: For Intranet Deployment

### Setup Checklist

- [ ] Choose model (Mistral 7B recommended for balance)
- [ ] Set up internal server with Docker/VM
- [ ] Configure firewall to allow internal access only
- [ ] No external API calls
- [ ] Test on internal network
- [ ] Create documentation for team

### Internal Network Setup Example

```
┌─────────────────────────────────────────────┐
│           INTRANET (Private Network)        │
│                                             │
│  User Computer                              │
│   └─ Your App (React/Django/etc)           │
│       └─ API Call                           │
│          ↓                                   │
│  Internal Server (LLM Service)              │
│   └─ Ollama/LM Studio/etc                  │
│       └─ Mistral/Llama Model               │
│                                             │
│  Database Server                            │
│   └─ Results Storage                        │
│                                             │
└─────────────────────────────────────────────┘
    ↕ Firewall (No external access)
    
[Internet] - BLOCKED
```

### Docker Setup for Intranet

```dockerfile
# Dockerfile for internal deployment
FROM ollama/ollama:latest

# Pre-load model
RUN ollama pull mistral

EXPOSE 11434

CMD ["ollama", "serve"]
```

```bash
# Run on internal server
docker build -t company-llm .
docker run -d -p 11434:11434 --restart always company-llm
```

---

## Step 7: Response Format (Keep Consistent)

### Ensure Output Format Matches Your App

```python
def format_response(raw_model_output: str) -> dict:
    """Convert raw LLM output to your standardized format"""
    return {
        "type": extract_type(raw_model_output),
        "sign_text": extract_text(raw_model_output),
        "condition": extract_condition(raw_model_output),
        "colors": extract_colors(raw_model_output),
        "support": extract_support(raw_model_output)
    }
```

---

## Quick Decision Matrix

| Scenario | Recommendation |
|----------|---|
| **Development** | Ollama (local) |
| **Intranet Only** | Ollama on internal server |
| **Mixed (Dev + Prod)** | Ollama locally, Ollama Docker on-prem |
| **High Performance Needed** | LM Studio + better GPU |
| **Custom Fine-tuning** | HF Transformers + training |
| **Still Testing** | Keep Claude API, run both in parallel |

---

## Migration Steps (Execution)

1. **Keep Claude API running** (no immediate changes)
2. **Set up local Ollama** on development machine
3. **Create abstraction layer** in your code
4. **Update config** to use new provider
5. **Test with local model** (categorization + fields)
6. **Compare outputs** with Claude API results
7. **Adjust prompts** if needed
8. **Deploy to intranet** when confident
9. **Phase out Claude API**

---

## Testing & Validation

```python
# test_llm_migration.py

def test_categorization():
    # Test with both Claude and your model
    test_images = [
        "Red octagonal sign saying STOP",
        "Yellow dashed lane markings",
        "Black right-turn arrow on white background"
    ]
    
    for description in test_images:
        claude_result = claude_provider.categorize_image(description)
        your_result = your_llm_provider.categorize_image(description)
        
        # Compare accuracy
        assert are_similar(claude_result, your_result)

def test_field_extraction():
    # Similar testing for fields
    pass
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Model too slow | Use smaller model (7B instead of 70B) |
| Out of memory | Use quantized models (GGUF format) |
| Intranet access denied | Check firewall, configure internal IPs |
| Quality mismatch | Adjust prompts, consider fine-tuning |
| No GPU available | Use CPU (slower) or get hardware |

