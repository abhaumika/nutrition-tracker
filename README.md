# Nutrition Tracker

An AI-powered personal nutrition tracking system built with Claude Vision API.

## What it does
- 📸 Photograph meals → Claude Vision identifies dish, ingredients, and estimates calories
- 🛒 Barcode scanning → pulls exact nutrition data from Open Food Facts
- 🥫 Personal pantry system → tracks your actual ingredients and quantities
- ⚖️ Weekly weight logging → auto-adjusts calorie targets based on real progress
- 🍳 Cooking method modifier → adjusts calories for air fryer, deep fry, steamed etc
- 🌍 Indian food support → recognises dal, sabzi, roti, thali and regional dishes
- 📊 Weekly report → saved to Google Sheets with insights
- 📱 Web app → accessible from phone

## Built with
- Python + Flask
- Claude API (Anthropic)
- Google Sheets API
- Open Food Facts API

## Setup
1. Clone the repo
2. Install dependencies: pip install -r requirements.txt
3. Add your API keys to .env file
4. Run: python3 app.py
