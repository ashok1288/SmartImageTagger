"""
Integration Example: Using Your Own LLM in Your Image Tagger App

This shows how to use the llm_providers.py module in your existing code.
"""

import os
import json
from dotenv import load_dotenv
from llm_providers import get_llm_provider

# Load environment variables from .env
load_dotenv()


# ============================================================================
# FLASK EXAMPLE (If using Flask)
# ============================================================================

def flask_example():
    """Example Flask integration"""
    from flask import Flask, request, jsonify

    app = Flask(__name__)

    # Initialize LLM provider once (reuse across requests)
    llm = get_llm_provider()

    @app.route("/api/categorize", methods=["POST"])
    def categorize():
        """Categorize an image"""
        data = request.json
        image_description = data.get("description")

        try:
            result = llm.categorize_image(image_description)
            return jsonify({"success": True, "data": result})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route("/api/extract-fields", methods=["POST"])
    def extract_fields():
        """Extract fields from categorized feature"""
        data = request.json
        feature_type = data.get("type")
        description = data.get("description")

        try:
            result = llm.extract_fields(feature_type, description)
            return jsonify({"success": True, "data": result})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    @app.route("/api/process-image", methods=["POST"])
    def process_image():
        """Complete processing: categorize + extract fields"""
        data = request.json
        image_description = data.get("description")

        try:
            # Step 1: Categorize
            category = llm.categorize_image(image_description)

            # Step 2: Extract fields
            fields = llm.extract_fields(
                feature_type=category.get("type"),
                description=category.get("description")
            )

            return jsonify({
                "success": True,
                "categorization": category,
                "extraction": fields
            })
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    return app


# ============================================================================
# FASTAPI EXAMPLE (Modern alternative to Flask)
# ============================================================================

def fastapi_example():
    """Example FastAPI integration"""
    from fastapi import FastAPI
    from pydantic import BaseModel
    from typing import Dict, Any

    app = FastAPI(title="Image Tagger API")

    # Initialize LLM provider
    llm = get_llm_provider()

    class ImageInput(BaseModel):
        description: str

    class ExtractInput(BaseModel):
        type: str
        description: str

    class ProcessInput(BaseModel):
        description: str

    @app.post("/api/categorize")
    async def categorize(input_data: ImageInput) -> Dict[str, Any]:
        """Categorize an image"""
        result = llm.categorize_image(input_data.description)
        return {"success": True, "data": result}

    @app.post("/api/extract-fields")
    async def extract_fields(input_data: ExtractInput) -> Dict[str, Any]:
        """Extract fields"""
        result = llm.extract_fields(input_data.type, input_data.description)
        return {"success": True, "data": result}

    @app.post("/api/process-image")
    async def process_image(input_data: ProcessInput) -> Dict[str, Any]:
        """Complete processing"""
        category = llm.categorize_image(input_data.description)
        fields = llm.extract_fields(
            category.get("type"),
            category.get("description")
        )
        return {
            "success": True,
            "categorization": category,
            "extraction": fields
        }

    return app


# ============================================================================
# DJANGO EXAMPLE (If using Django)
# ============================================================================

def django_example():
    """Example Django view integration"""

    # In your views.py:
    from django.http import JsonResponse
    from django.views.decorators.http import require_http_methods
    from django.views.decorators.csrf import csrf_exempt
    import json
    from llm_providers import get_llm_provider

    llm = get_llm_provider()

    @csrf_exempt
    @require_http_methods(["POST"])
    def categorize_view(request):
        """Categorize an image"""
        try:
            data = json.loads(request.body)
            image_description = data.get("description")

            result = llm.categorize_image(image_description)

            return JsonResponse({"success": True, "data": result})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)

    @csrf_exempt
    @require_http_methods(["POST"])
    def extract_fields_view(request):
        """Extract fields"""
        try:
            data = json.loads(request.body)
            feature_type = data.get("type")
            description = data.get("description")

            result = llm.extract_fields(feature_type, description)

            return JsonResponse({"success": True, "data": result})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)

    @csrf_exempt
    @require_http_methods(["POST"])
    def process_image_view(request):
        """Complete processing"""
        try:
            data = json.loads(request.body)
            image_description = data.get("description")

            category = llm.categorize_image(image_description)
            fields = llm.extract_fields(
                category.get("type"),
                category.get("description")
            )

            return JsonResponse({
                "success": True,
                "categorization": category,
                "extraction": fields
            })
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)

    # urls.py
    # from django.urls import path
    # from . import views
    #
    # urlpatterns = [
    #     path('api/categorize/', views.categorize_view),
    #     path('api/extract-fields/', views.extract_fields_view),
    #     path('api/process-image/', views.process_image_view),
    # ]


# ============================================================================
# STANDALONE COMMAND-LINE EXAMPLE
# ============================================================================

def cli_example():
    """Example for command-line usage"""
    from llm_providers import get_llm_provider

    llm = get_llm_provider()

    # Test images
    test_cases = [
        "Red octagonal sign with white STOP text",
        "Yellow dashed lane markings on asphalt",
        "Black right-turn arrow on white background"
    ]

    print("=" * 60)
    print("Image Tagger - Your Own LLM")
    print("=" * 60)
    print(f"Using: {os.getenv('LLM_TYPE', 'claude')}\n")

    for i, description in enumerate(test_cases, 1):
        print(f"\n[Test {i}] {description}")
        print("-" * 60)

        # Categorization
        print("Categorizing...")
        category = llm.categorize_image(description)
        print(f"Category: {json.dumps(category, indent=2)}")

        # Field Extraction
        print("\nExtracting fields...")
        fields = llm.extract_fields(
            feature_type=category.get("type", "Unknown"),
            description=category.get("description", description)
        )
        print(f"Fields: {json.dumps(fields, indent=2)}")


# ============================================================================
# BATCH PROCESSING EXAMPLE (For multiple images)
# ============================================================================

def batch_processing_example():
    """Process multiple images at once"""
    from llm_providers import get_llm_provider
    import csv

    llm = get_llm_provider()

    # Example: Process images from CSV file
    def process_images_from_file(csv_file):
        results = []

        with open(csv_file, 'r') as f:
            reader = csv.DictReader(f)

            for row in reader:
                image_id = row['id']
                description = row['description']

                print(f"Processing {image_id}...")

                try:
                    # Categorize
                    category = llm.categorize_image(description)

                    # Extract fields
                    fields = llm.extract_fields(
                        category.get("type"),
                        category.get("description")
                    )

                    results.append({
                        "id": image_id,
                        "status": "success",
                        "categorization": category,
                        "extraction": fields
                    })

                except Exception as e:
                    results.append({
                        "id": image_id,
                        "status": "error",
                        "error": str(e)
                    })

        return results

    # Save results
    def save_results(results, output_file):
        with open(output_file, 'w') as f:
            json.dump(results, f, indent=2)

    # Usage
    results = process_images_from_file("images.csv")
    save_results(results, "results.json")


# ============================================================================
# COMPARISON EXAMPLE (Claude vs Your Model)
# ============================================================================

def comparison_example():
    """Compare Claude API with your local model"""
    from llm_providers import ClaudeProvider, OllamaProvider
    import time

    test_image = "Red octagonal sign with white STOP text"

    print("Comparing Claude API vs Ollama...\n")

    # Test with Claude
    print("1. Testing Claude API...")
    try:
        claude = ClaudeProvider()
        start = time.time()
        result_claude = claude.categorize_image(test_image)
        time_claude = time.time() - start
        print(f"   ✓ Result: {result_claude}")
        print(f"   ⏱ Time: {time_claude:.2f}s")
    except Exception as e:
        print(f"   ✗ Error: {e}")

    # Test with Ollama
    print("\n2. Testing Ollama (Local)...")
    try:
        ollama = OllamaProvider()
        start = time.time()
        result_ollama = ollama.categorize_image(test_image)
        time_ollama = time.time() - start
        print(f"   ✓ Result: {result_ollama}")
        print(f"   ⏱ Time: {time_ollama:.2f}s")
    except Exception as e:
        print(f"   ✗ Error: {e}")

    # Compare
    print("\n3. Comparison:")
    try:
        print(f"   Claude speed: {time_claude:.2f}s")
        print(f"   Ollama speed: {time_ollama:.2f}s")
        print(f"   Speedup: {time_claude / time_ollama:.1f}x")
    except:
        pass


# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        command = sys.argv[1]
    else:
        command = "cli"

    print("\n" + "=" * 60)
    print("Image Tagger - Integration Examples")
    print("=" * 60 + "\n")

    if command == "cli":
        print("Running CLI Example...")
        cli_example()

    elif command == "compare":
        print("Running Comparison Example...")
        comparison_example()

    elif command == "flask":
        print("Running Flask Example...")
        app = flask_example()
        app.run(debug=True, port=5000)

    elif command == "batch":
        print("Running Batch Processing Example...")
        batch_processing_example()

    else:
        print(f"Unknown command: {command}")
        print("\nAvailable commands:")
        print("  python integration_example.py cli       - Command line example")
        print("  python integration_example.py compare   - Compare Claude vs Ollama")
        print("  python integration_example.py flask     - Run Flask server")
        print("  python integration_example.py batch     - Batch process images")
