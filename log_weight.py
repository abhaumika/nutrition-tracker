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
weight_worksheet = spreadsheet.worksheet('Weight Log')
food_worksheet = spreadsheet.worksheet('Food log')

# Your personal stats - hardcoded so you never enter again
HEIGHT_CM = 157
GENDER = 'female'
ACTIVITY_MULTIPLIER = 1.55  # moderately active
MIN_CALORIES = 1400
AGE = 25  # update this to your actual age

def calculate_bmr(weight_kg):
    """Mifflin-St Jeor equation - most accurate BMR formula"""
    if GENDER == 'female':
        return (10 * weight_kg) + (6.25 * HEIGHT_CM) - (5 * AGE) - 161
    else:
        return (10 * weight_kg) + (6.25 * HEIGHT_CM) - (5 * AGE) + 5

def calculate_tdee(weight_kg):
    """Total Daily Energy Expenditure"""
    return calculate_bmr(weight_kg) * ACTIVITY_MULTIPLIER

def calculate_timeline(current_weight, goal_weight, daily_deficit):
    """Calculate realistic timeline to reach goal"""
    weight_to_lose = current_weight - goal_weight
    if weight_to_lose <= 0:
        return 0, 0
    # 7700 calories = 1kg of fat
    days_needed = (weight_to_lose * 7700) / daily_deficit
    weeks_needed = round(days_needed / 7)
    months_needed = round(days_needed / 30, 1)
    return weeks_needed, months_needed

def get_weekly_avg_calories():
    """Calculate average calories from last 7 days"""
    records = food_worksheet.get_all_records()
    if not records:
        return 0
    today = datetime.now()
    weekly_calories = []
    for record in records:
        try:
            date = datetime.strptime(record['Date'][:10], '%Y-%m-%d')
            days_ago = (today - date).days
            if days_ago <= 7:
                weekly_calories.append(float(record['Calories'] or 0))
        except:
            continue
    return round(sum(weekly_calories) / len(weekly_calories)) if weekly_calories else 0

def get_last_weeks_weight():
    """Get weight logged 7 days ago"""
    records = weight_worksheet.get_all_records()
    if len(records) < 2:
        return None
    # Find entry closest to 7 days ago
    today = datetime.now()
    for record in reversed(records[:-1]):
        try:
            date = datetime.strptime(record['Date'], '%Y-%m-%d')
            days_ago = (today - date).days
            if days_ago >= 6:
                return float(record['Weight (kg)'])
        except:
            continue
    return None

def calculate_target(current_weight, goal_weight, avg_calories):
    """Calculate safe calorie target based on progress"""
    tdee = calculate_tdee(current_weight)
    last_weight = get_last_weeks_weight()

    if last_weight is None:
        # First entry - set initial target
        target = tdee - 500
        target = max(target, MIN_CALORIES)
        status = "initial"
        actual_deficit = tdee - target
    else:
        weight_change = current_weight - last_weight
        actual_deficit = tdee - avg_calories

        if weight_change < -0.7:
            # Losing too fast - dangerous
            target = avg_calories + 200
            target = min(target, tdee)
            status = "losing too fast"
        elif weight_change > -0.1 and current_weight > goal_weight:
            # Not losing - reduce slightly
            target = avg_calories - 200
            target = max(target, MIN_CALORIES)
            status = "not losing enough"
        elif -0.7 <= weight_change <= -0.1:
            # On track
            target = avg_calories
            status = "on track"
        else:
            target = tdee - 500
            target = max(target, MIN_CALORIES)
            status = "recalculating"

        actual_deficit = tdee - target

    return round(target), round(tdee), round(actual_deficit), status

def log_weight():
    print("⚖️  Weekly Weight Log")
    print("---------------------")

    # Check if already logged this week
    records = weight_worksheet.get_all_records()
    if records:
        last_date = datetime.strptime(records[-1]['Date'], '%Y-%m-%d')
        days_since = (datetime.now() - last_date).days
        if days_since < 6:
            print(f"⚠️  You already logged your weight {days_since} days ago.")
            proceed = input("Log again anyway? (y/n): ").strip().lower()
            if proceed != 'y':
                return

    current_weight = float(input("Your weight today (kg): ").strip())
    goal_weight = float(input("Your goal weight (kg): ").strip())

    if current_weight <= goal_weight:
        print("\n🎉 You've already reached your goal weight!")
        return

    # Get data
    avg_calories = get_weekly_avg_calories()
    target, tdee, deficit, status = calculate_target(current_weight, goal_weight, avg_calories)

    # Calculate timeline
    weeks, months = calculate_timeline(current_weight, goal_weight, deficit)

    # Status label
    status_labels = {
        "initial": "🆕 First entry",
        "on track": "✅ On track",
        "losing too fast": "⚠️ Losing too fast",
        "not losing enough": "⚠️ Not losing enough",
        "recalculating": "🔄 Recalculating"
    }

    # Log to sheets
    row = [
        datetime.now().strftime('%Y-%m-%d'),
        current_weight,
        target,
        avg_calories,
        status_labels.get(status, status)
    ]
    weight_worksheet.append_row(row)

    # Show summary
    print(f"\n📊 Your Weekly Summary")
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"   Current weight:      {current_weight}kg")
    print(f"   Goal weight:         {goal_weight}kg")
    print(f"   To lose:             {round(current_weight - goal_weight, 1)}kg")
    print(f"\n   Your TDEE:           {tdee} cal/day")
    print(f"   Avg eaten this week: {avg_calories} cal/day")
    print(f"   Daily deficit:       {deficit} cal")
    print(f"\n🎯 Calorie target:      {target} cal/day")
    print(f"⏱️  Estimated timeline:  {weeks} weeks ({months} months)")
    print(f"📅 Status:              {status_labels.get(status, status)}")
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    if status == "initial":
        print("\n   Starting target set! Log weekly to refine this.")
    elif status == "on track":
        print("\n   Great work! Keep doing what you're doing.")
    elif status == "losing too fast":
        print("\n   Slow down — losing too fast isn't sustainable or healthy.")
    elif status == "not losing enough":
        print("\n   Try tightening up your calories slightly this week.")

    print(f"\n⚠️  Never eat below {MIN_CALORIES} calories — your target respects this.")

try:
    log_weight()
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()