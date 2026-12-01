import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

router = APIRouter(prefix="/api/compare", tags=["Product Comparison"])


class ProductInput(BaseModel):
    title: str = "Unknown product"
    price: Any = None
    extracted_price: Any = None
    rating: Any = None
    reviews: Any = None
    source: str = "Unknown"
    link: str = ""


class CompareRequest(BaseModel):
    products: List[ProductInput] = Field(min_length=2, max_length=4)


def number(value: Any):
    if value is None:
        return None
    try:
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).replace(",", "")
        match = re.search(r"\d+(?:\.\d+)?", text)
        return float(match.group()) if match else None
    except Exception:
        return None


def extract_features(title: str) -> Dict[str, Any]:
    text = title.lower()
    ram = None
    storage = None
    processor = None

    m = re.search(r"(\d+)\s*gb\s*(?:ram|memory)", text)
    if m:
        ram = int(m.group(1))
    else:
        m = re.search(r"(?:^|[\s/()\-])(\d+)\s*gb\b", text)
        if m:
            ram = int(m.group(1))

    m = re.search(r"(\d+)\s*(gb|tb)\s*(?:ssd|storage|hdd)", text)
    if m:
        storage = f"{m.group(1)} {m.group(2).upper()}"
    else:
        m = re.search(r"(\d+)\s*(gb|tb)\b", text)
        if m:
            storage = f"{m.group(1)} {m.group(2).upper()}"

    cpu_patterns = [
        r"intel core (?:ultra\s*)?[3579][^,;/]*",
        r"ryzen\s*[3579][^,;/]*",
        r"apple m[123456][^,;/]*",
        r"snapdragon[^,;/]*",
        r"core i[3579][^,;/]*",
    ]
    for pattern in cpu_patterns:
        m = re.search(pattern, text)
        if m:
            processor = m.group(0).strip().title()
            break

    return {"ram": ram, "storage": storage, "processor": processor}


def fallback_compare(products: List[ProductInput]):
    scored = []
    for index, product in enumerate(products):
        price = number(product.extracted_price if product.extracted_price is not None else product.price)
        rating = number(product.rating) or 0
        reviews = number(product.reviews) or 0

        # This is a transparent baseline, not an ML model.
        price_score = 0 if price is None else max(0, 100 - min(price / 2000, 100))
        rating_score = min(rating / 5 * 100, 100)
        review_score = min((reviews ** 0.5) * 5, 100)
        total = price_score * 0.45 + rating_score * 0.45 + review_score * 0.10
        scored.append((total, index, price, rating, reviews))

    scored.sort(reverse=True)
    best_index = scored[0][1]
    best = products[best_index]

    return {
        "winner_index": best_index,
        "conclusion": f"Based on the available price, rating, and review-count data, {best.title} is the strongest overall match among the selected products. Verify the detailed specifications and seller terms before purchase.",
        "criteria": [
            {"name": "Price", "description": "Lower listed price receives a stronger score."},
            {"name": "Rating", "description": "Higher customer rating receives a stronger score."},
            {"name": "Review volume", "description": "A larger review count adds confidence, but does not prove product quality."},
        ],
        "product_scores": [
            {
                "index": i,
                "score": round(next(x[0] for x in scored if x[1] == i), 1),
                "reason": "Baseline comparison using available price, rating, and review data.",
            }
            for i in range(len(products))
        ],
    }


@router.post("")
def compare_products(request: CompareRequest):
    products = request.products
    payload = []

    for i, product in enumerate(products):
        payload.append({
            "index": i,
            "title": product.title,
            "price": product.price,
            "rating": product.rating,
            "reviews": product.reviews,
            "source": product.source,
            "features_detected_from_title": extract_features(product.title),
        })

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        return {"success": True, **fallback_compare(products), "ai_used": False}

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        prompt = f"""
You are the product comparison engine for a student shopping decision-support system.

Compare ONLY the products supplied below. Do not invent specifications, discounts, warranty terms,
availability, or prices. If a specification is not present, say it is unavailable.

Evaluate:
1. Price/value
2. Rating and review evidence
3. Processor/performance evidence from the title if available
4. RAM evidence if available
5. Storage evidence if available
6. Likely suitability for a student, based only on supplied evidence
7. Seller/source information

Return ONLY valid JSON in this exact structure:
{{
  "winner_index": 0,
  "conclusion": "...",
  "criteria": [
    {{"name":"Price/value","description":"..."}},
    {{"name":"Performance","description":"..."}},
    {{"name":"Reviews","description":"..."}},
    {{"name":"Student suitability","description":"..."}}
  ],
  "product_scores": [
    {{"index":0,"score":0,"reason":"..."}}
  ]
}}

The winner_index is NOT a claim of absolute quality. It is the product that best matches the supplied evidence for a general student value comparison.

Products:
{json.dumps(payload, ensure_ascii=False)}
"""

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )

        text = response.text.strip()
        text = re.sub(r"^```json\s*", "", text, flags=re.I)
        text = re.sub(r"^```\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        result = json.loads(text)

        winner = int(result.get("winner_index", 0))
        if winner < 0 or winner >= len(products):
            raise ValueError("Invalid winner index")

        return {
            "success": True,
            "ai_used": True,
            "winner_index": winner,
            "conclusion": result.get("conclusion", "Comparison completed."),
            "criteria": result.get("criteria", []),
            "product_scores": result.get("product_scores", []),
        }

    except Exception as exc:
        print("AI comparison failed:", exc)
        return {"success": True, **fallback_compare(products), "ai_used": False}
