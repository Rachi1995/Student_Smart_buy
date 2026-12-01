# Student SmartBuy 🎓🛒

**A Unified Student Discount Aggregation, Smart Price Comparison, and AI Recommendation Platform.**

Student SmartBuy eliminates the hassle of searching across multiple retail websites, repeatedly verifying student status, and missing out on hidden educational discounts. Verify once, compare across merchants in real time, and get AI-tailored product recommendations suited to your budget and academic needs.

---

## 📌 The Problem
* **Fragmented Discounts:** Student offers are scattered across dozens of platforms, causing students to miss deals and pay full retail price.
* **Repetitive Verification:** Every individual store requires separate account creation, logins, and tedious student ID verification.
* **Inefficient Price Comparison:** Calculating final effective prices across different platforms—factoring in student discounts, cashback, and delivery charges—is time-consuming.

---

## ✨ Key Features
* **Single-Step Student Verification:** Verify your academic status once using your college email or Student ID card to unlock verified access across partner offers.
* **Real-Time Multi-Merchant Search:** Powered by Search API integration to pull live pricing, availability, and specifications across major e-commerce stores.
* **Smart Price Comparison & Selective Compare:** 
  * Automatically ranks results based on effective student pricing (`Base Price - Student Discount - Cashback + Delivery Charges`).
  * Select up to **4 specific products** via checkboxes to launch a dedicated, side-by-side specification and price comparison view.
* **AI-Powered Personalized Recommendations:** Input your budget, academic field, purpose, and performance requirements—Gemini AI analyzes your criteria and recommends the best products with clear explanations and hardware trade-offs.
* **Price Drop & Deal Alerts:** Track target products and get notified when prices drop or new student discounts go live.

---

## 🛠️ Tech Stack
* **Backend:** Python, FastAPI (or Flask)
* **AI & Search Integration:** Google Gemini API, Search API (Google Shopping / E-commerce Aggregator)
* **Data Processing & Matching:** Pandas, RapidFuzz
* **Database:** SQLite
* **Frontend:** HTML5, Tailwind CSS, Jinja2, Vanilla JavaScript

---

## ⚙️ System Architecture & Workflow
1. **Onboarding & Verification:** Students register with basic and academic details (College, Course, Year) and upload their Student ID for one-time verification.
2. **Search & Normalization:** When a student searches (e.g., *"Laptop under ₹70,000"*), the backend queries the Search API, normalizes product titles using fuzzy string matching (`RapidFuzz`), and computes net student pricing.
3. **Interactive Selection & Comparison:** Users can browse ranked results, select up to 4 items using the floating comparison bar, and view a side-by-side matrix of specs, discounts, and final costs.
4. **AI Advisory:** Users can query the AI assistant with custom constraints (budget, coursework, software needs) to receive tailored product recommendations and trade-off breakdowns.

---

## 🚀 Getting Started

### Prerequisites
* Python 3.10+
* API Keys for **Gemini API** and **Search API**

### Installation

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/yourusername/student-smartbuy.git](https://github.com/yourusername/student-smartbuy.git)
   cd student-smartbuy
