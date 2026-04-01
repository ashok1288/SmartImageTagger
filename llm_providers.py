"""
LLM Provider Classes - Abstraction for different LLM backends
Switch between Claude API and your own model by changing configuration
"""

import os
import json
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional

# ============================================================================
# BASE PROVIDER INTERFACE
# ============================================================================

class BaseLLMProvider(ABC):
    """Abstract base class for all LLM providers"""

    @abstractmethod
    def categorize_image(self, image_description: str) -> Dict[str, Any]:
        """Categorize an image feature"""
        pass

    @abstractmethod
    def extract_fields(self, feature_type: str, description: str) -> Dict[str, Any]:
        """Extract specific fields from a feature"""
        pass


# ============================================================================
# CLAUDE API PROVIDER (Current Implementation)
# ============================================================================

class ClaudeProvider(BaseLLMProvider):
    """Use Claude API (existing implementation)"""

    def __init__(self, api_key: Optional[str] = None):
        from anthropic import Anthropic
        self.client = Anthropic(api_key=api_key or os.getenv("ANTHROPIC_API_KEY"))
        self.model = "claude-opus-4-6"

    def categorize_image(self, image_description: str) -> Dict[str, Any]:
        """Use Claude to categorize image"""
        prompt = f"""Analyze this street infrastructure image and categorize it.

Image Description: {image_description}

Respond in JSON format:
{{
    "type": "feature type here",
    "relevant": true/false,
    "description": "detailed description",
    "confidence": 0.0-1.0
}}
"""
        response = self.client.messages.create(
            model=self.model,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )

        return self._parse_response(response.content[0].text)

    def extract_fields(self, feature_type: str, description: str) -> Dict[str, Any]:
        """Use Claude to extract fields"""
        prompt = f"""Extract specific fields for this infrastructure feature.

Feature Type: {feature_type}
Description: {description}

Respond in JSON format:
{{
    "sign_text": "text if applicable",
    "condition": "good/fair/poor",
    "width": "measurement or null",
    "height": "measurement or null",
    "text_color": "color if applicable",
    "background_color": "color if applicable",
    "support_type": "pole/post/embedded/other",
    "support_material": "metal/wood/concrete/other",
    "support_condition": "good/fair/poor"
}}
"""
        response = self.client.messages.create(
            model=self.model,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )

        return self._parse_response(response.content[0].text)

    def _parse_response(self, response_text: str) -> Dict[str, Any]:
        """Extract JSON from response"""
        try:
            # Find JSON in response
            start = response_text.find("{")
            end = response_text.rfind("}") + 1
            if start >= 0 and end > start:
                json_str = response_text[start:end]
                return json.loads(json_str)
        except:
            pass
        return {"raw": response_text}


# ============================================================================
# OLLAMA PROVIDER (Your Own Model - Easiest to Set Up)
# ============================================================================

class OllamaProvider(BaseLLMProvider):
    """Use Ollama for local or intranet model serving"""

    def __init__(self, server_url: str = "http://localhost:11434", model: str = "mistral"):
        import requests
        self.requests = requests
        self.server_url = server_url
        self.model = model
        self._test_connection()

    def _test_connection(self):
        """Test if Ollama server is running"""
        try:
            response = self.requests.get(f"{self.server_url}/api/tags", timeout=5)
            if response.status_code != 200:
                raise ConnectionError(f"Ollama server not responding: {self.server_url}")
            print(f"✓ Connected to Ollama at {self.server_url}")
        except Exception as e:
            print(f"✗ Cannot connect to Ollama: {e}")
            print(f"  Start Ollama with: ollama serve")

    def categorize_image(self, image_description: str) -> Dict[str, Any]:
        """Use local model to categorize image"""
        prompt = f"""Analyze this street infrastructure image and categorize it.

Image Description: {image_description}

Respond in JSON format only:
{{
    "type": "feature type here",
    "relevant": true,
    "description": "detailed description",
    "confidence": 0.9
}}"""

        result = self._query_model(prompt)
        return self._parse_json(result)

    def extract_fields(self, feature_type: str, description: str) -> Dict[str, Any]:
        """Use local model to extract fields"""
        prompt = f"""Extract specific fields for this infrastructure feature.

Feature Type: {feature_type}
Description: {description}

Respond in JSON format only:
{{
    "sign_text": "text or null",
    "condition": "good",
    "width": null,
    "height": null,
    "text_color": "black",
    "background_color": "white",
    "support_type": "pole",
    "support_material": "metal",
    "support_condition": "good"
}}"""

        result = self._query_model(prompt)
        return self._parse_json(result)

    def _query_model(self, prompt: str) -> str:
        """Query the Ollama model"""
        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "temperature": 0.3  # Lower temp for more consistent output
            }

            response = self.requests.post(
                f"{self.server_url}/api/generate",
                json=payload,
                timeout=60
            )

            if response.status_code == 200:
                return response.json()["response"]
            else:
                raise Exception(f"Model error: {response.text}")
        except Exception as e:
            print(f"Error querying model: {e}")
            return '{"error": "Model unavailable"}'

    def _parse_json(self, response_text: str) -> Dict[str, Any]:
        """Extract JSON from model response"""
        try:
            start = response_text.find("{")
            end = response_text.rfind("}") + 1
            if start >= 0 and end > start:
                json_str = response_text[start:end]
                return json.loads(json_str)
        except:
            pass
        return {"raw": response_text}


# ============================================================================
# HUGGING FACE PROVIDER (For Fine-tuned Models)
# ============================================================================

class HuggingFaceProvider(BaseLLMProvider):
    """Use Hugging Face models (local inference)"""

    def __init__(self, model_id: str = "mistralai/Mistral-7B-Instruct-v0.1"):
        from transformers import pipeline
        self.pipeline = pipeline(
            "text-generation",
            model=model_id,
            device=0  # Change to -1 for CPU
        )

    def categorize_image(self, image_description: str) -> Dict[str, Any]:
        """Use HF model to categorize"""
        prompt = f"Categorize infrastructure feature: {image_description}"
        result = self.pipeline(prompt, max_new_tokens=200)
        return self._parse_json(result[0]["generated_text"])

    def extract_fields(self, feature_type: str, description: str) -> Dict[str, Any]:
        """Use HF model to extract fields"""
        prompt = f"Extract fields for {feature_type}: {description}"
        result = self.pipeline(prompt, max_new_tokens=300)
        return self._parse_json(result[0]["generated_text"])

    def _parse_json(self, response_text: str) -> Dict[str, Any]:
        """Extract JSON from response"""
        try:
            start = response_text.find("{")
            end = response_text.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(response_text[start:end])
        except:
            pass
        return {"raw": response_text}


# ============================================================================
# LM STUDIO PROVIDER (For GUI + API)
# ============================================================================

class LMStudioProvider(BaseLLMProvider):
    """Use LM Studio server"""

    def __init__(self, server_url: str = "http://localhost:1234"):
        import requests
        self.requests = requests
        self.server_url = server_url

    def categorize_image(self, image_description: str) -> Dict[str, Any]:
        """Use LM Studio to categorize"""
        prompt = f"Categorize: {image_description}"
        result = self._query_model(prompt)
        return self._parse_json(result)

    def extract_fields(self, feature_type: str, description: str) -> Dict[str, Any]:
        """Use LM Studio to extract fields"""
        prompt = f"Extract fields for {feature_type}: {description}"
        result = self._query_model(prompt)
        return self._parse_json(result)

    def _query_model(self, prompt: str) -> str:
        """Query LM Studio API"""
        try:
            payload = {
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
                "max_tokens": 500
            }

            response = self.requests.post(
                f"{self.server_url}/v1/chat/completions",
                json=payload,
                timeout=60
            )

            if response.status_code == 200:
                return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"Error: {e}")
        return '{"error": "LM Studio unavailable"}'

    def _parse_json(self, response_text: str) -> Dict[str, Any]:
        """Extract JSON"""
        try:
            start = response_text.find("{")
            end = response_text.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(response_text[start:end])
        except:
            pass
        return {"raw": response_text}


# ============================================================================
# PROVIDER FACTORY
# ============================================================================

def get_llm_provider(provider_type: Optional[str] = None) -> BaseLLMProvider:
    """Factory function to get the appropriate LLM provider"""

    provider_type = provider_type or os.getenv("LLM_TYPE", "claude").lower()

    if provider_type == "claude":
        return ClaudeProvider()

    elif provider_type == "ollama":
        server_url = os.getenv("OLLAMA_SERVER", "http://localhost:11434")
        model = os.getenv("OLLAMA_MODEL", "mistral")
        return OllamaProvider(server_url=server_url, model=model)

    elif provider_type == "huggingface":
        model_id = os.getenv("HF_MODEL_ID", "mistralai/Mistral-7B-Instruct-v0.1")
        return HuggingFaceProvider(model_id=model_id)

    elif provider_type == "lm-studio":
        server_url = os.getenv("LMS_SERVER", "http://localhost:1234")
        return LMStudioProvider(server_url=server_url)

    else:
        raise ValueError(f"Unknown provider type: {provider_type}")


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    # Example: Switch between providers by changing environment variable
    # export LLM_TYPE=ollama  # or claude, huggingface, lm-studio

    llm = get_llm_provider()

    # Test categorization
    test_image = "Red octagonal sign with white text saying STOP"
    print("Categorizing image...")
    category = llm.categorize_image(test_image)
    print(f"Result: {json.dumps(category, indent=2)}")

    # Test field extraction
    print("\nExtracting fields...")
    fields = llm.extract_fields(
        feature_type=category.get("type", "Traffic Sign"),
        description=category.get("description", test_image)
    )
    print(f"Result: {json.dumps(fields, indent=2)}")
