import anthropic
import gspread
import os
from google.oauth2.service_account import Credentials
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]
creds = Credentials.from_service_account_file('credentials.json', scopes=SCOPES)
client = gspread.authorize(creds)
SHEET_ID = '1WKEHbXRNVnJnD5s6x1MMpVaChO4moty2wAFH5ZkTPPM'
spreadsheet = client.open_by_key(SHEET_ID)
food_worksheet = spreadsheet.worksheet('Food log')
weight_worksheet = spreadsheet.worksheet('Weight Log')
pantry_worksheet = spreadsheet.worksheet('Pantry')
report_worksheet = spreadsheet.worksheet('Weekly Reports')

claude = anthropic.Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))

def get_last_7_days_meals():
    records = food_worksheet.get_all_records()
    today = datetime.now()
    weekly_meals = []
    for record in records:
        try:
            date = datetime.strptime(record['Date'][:10], '%Y-%m-%d')
            days_ago = (today - date).days
            if days_ago <= 7:
                weekly_meals.append(record)
        except:
            continue
    return weekly_meals

def get_weight_data():
    records = weight_worksheet.get_all_records()
    if not records:
        return None, None, None
    latest = records[-1]
    previous = records[-2] if len(records) >= 2 else None
    current_weight = float(latest['Weight (kg)'])
    target = float(latest['Calorie Target'])
    weight_change = round(current_weight - float(previous['Weight (kg)']), 1) if previous else 0
    return current_weight, weight_change, target

def get_pantry_status():
    return pantry_worksheet.get_all_records()

def calculate_weekly_stats(meals):
    if not meals:
        return None
    total_calories = sum(float(m['Calories'] or 0) for m in meals)
    days = len(set(m['Date'][:10] for m in meals))
    cooked = sum(1 for m in meals if 'Cooked' in str(m.get('Cooked/Ordered', '')))
    ordered = len(meals) - cooked
    return {
        'total_meals': len(meals),
        'days_tracked': days,
        'avg_daily_calories': round(total_calories / days) if days > 0 else 0,
        'cooked_meals': cooked,
        'ordered_meals': ordered,
    }

def generate_highlights(stats, weight, weight_change, target, pantry):
    pantry_summary = "\n".join([
        f"  {p['Ingredient']} ({p['Brand']}): {p['Quantity']}"
        for p in pantry[:10]
    ])

    prompt = f"""You are a personal nutrition coach. Based on this week's data write exactly 2 things:
1. One sentence highlight (something positive and specific)
2. One sentence focus for next week (specific and actionable)

DATA:
- Avg daily calories: {stats['avg_daily_calories']} (target: {target})
- Meals cooked at home: {stats['cooked_meals']}
- Meals ordered: {stats['ordered_meals']}
- Current weight: {weight}kg
- Weight change this week: {weight_change}kg
- Pantry: {pantry_summary}

Respond in exactly this format:
Highlight: [one sentence]
Focus: [one sentence]"""

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=200,
        messages=[{'role': 'user', 'content': prompt}]
    )

    return message.content[0].text

def parse_highlights(text):
    highlight = ''
    focus = ''
    for line in text.strip().split('\n'):
        if line.startswith('Highlight:'):
            highlight = line.replace('Highlight:', '').strip()
        elif line.startswith('Focus:'):
            focus = line.replace('Focus:', '').strip()
    return highlight, focus

def log_to_reports(stats, weight, weight_change, target, highlights):
    highlight, focus = parse_highlights(highlights)
    row = [
        datetime.now().strftime('%Y-%m-%d'),
        stats['avg_daily_calories'],
        target,
        weight,
        weight_change,
        stats['cooked_meals'],
        stats['ordered_meals'],
        f"{highlight} | Next week: {focus}"
    ]
    # Get all values to find last row
    all_values = report_worksheet.get_all_values()
    next_row = len(all_values) + 1
    report_worksheet.insert_row(row, next_row)
    return highlight, focus

def main():
    print("📊 Generating weekly report...")

    meals = get_last_7_days_meals()
    if not meals:
        print("No meals logged this week!")
        return

    stats = calculate_weekly_stats(meals)
    weight, weight_change, target = get_weight_data()
    pantry = get_pantry_status()

    print("🤖 Claude is analyzing your week...")
    highlights = generate_highlights(stats, weight, weight_change, target, pantry)
    highlight, focus = parse_highlights(highlights)

    log_to_reports(stats, weight, weight_change, target, highlights)

    # Print summary
    print("\n" + "="*50)
    print(f"📅 WEEK OF {datetime.now().strftime('%d %b %Y')}")
    print("="*50)
    print(f"🍽️  Avg daily calories:  {stats['avg_daily_calories']} (target: {target})")
    print(f"⚖️  Weight:              {weight}kg ({'+' if weight_change > 0 else ''}{weight_change}kg)")
    print(f"👩‍🍳 Cooked:              {stats['cooked_meals']} meals")
    print(f"🛵 Ordered:             {stats['ordered_meals']} meals")
    print(f"\n✨ Highlight:           {highlight}")
    print(f"🎯 Focus next week:     {focus}")
    print("="*50)
    print("\n✅ Report saved to your Google Sheet!")
    print("Check the Weekly Reports tab for your full history.")

try:
    main()
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()