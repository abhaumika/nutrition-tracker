import anthropic
import gspread
import base64
import os
from google.oauth2.service_account import Credentials
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# Google Sheets setup
SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]
creds = Credentials.from_service_account_file('credentials.json', scopes=SCOPES)
client = gspread.authorize(creds)
SHEET_ID = '1WKEHbXRNVnJnD5s6x1MMpVaChO4moty2wAFH5ZkTPPM'
spreadsheet = client.open_by_key(SHEET_ID)
food_worksheet = spreadsheet.worksheet('Food log')
pantry_worksheet = spreadsheet.worksheet('Pantry')

# Claude setup
claude = anthropic.Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))

def get_pantry():
    """Fetch current pantry from Google Sheets"""
    records = pantry_worksheet.get_all_records()
    pantry = []
    for i, record in enumerate(records):
        pantry.append({
            'row_index': i + 2,
            'ingredient': record['Ingredient'],
            'brand': record['Brand'],
            'quantity': record['Quantity'],
            'unit': record['Unit'],
            'calories': float(record['Calories per unit'] or 0),
            'protein': float(record['Protein per unit'] or 0),
            'carbs': float(record['Carbs per unit'] or 0),
            'fat': float(record['Fat per unit'] or 0),
        })
    return pantry

def identify_dish(image_path):
    """First pass - just identify what dish this is"""
    with open(image_path, 'rb') as f:
        image_data = base64.standard_b64encode(f.read()).decode('utf-8')

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=500,
        messages=[
            {
                'role': 'user',
                'content': [
                    {
                        'type': 'image',
                        'source': {
                            'type': 'base64',
                            'media_type': 'image/jpeg',
                            'data': image_data,
                        },
                    },
                    {
                        'type': 'text',
                        'text': '''What dish is this? List the likely ingredients you can see.
Respond in exactly this format:
Dish: [name]
Likely ingredients: [comma separated list]
Meal Type: [Breakfast/Lunch/Dinner/Snack]
Calories estimate: [number only]
Protein estimate: [number only, in grams]
Carbs estimate: [number only, in grams]
Fat estimate: [number only, in grams]'''
                    }
                ],
            }
        ],
    )
    return message.content[0].text

    
def match_with_pantry(likely_ingredients, pantry):
    """Match identified ingredients with pantry items"""
    matched = []
    unmatched = []
    
    ingredients_list = [i.strip().lower() for i in likely_ingredients.split(',')]
    
    for ingredient in ingredients_list:
        found = False
        for pantry_item in pantry:
            if ingredient in pantry_item['ingredient'].lower() or \
               pantry_item['ingredient'].lower() in ingredient:
                matched.append(pantry_item)
                found = True
                break
        if not found:
            unmatched.append(ingredient)
    
    return matched, unmatched

def get_amounts(matched_ingredients, unmatched_ingredients):
    """Ask user how much of each ingredient they used"""
    used = []
    
    if matched_ingredients:
        print("\n✅ Found in your pantry:")
        for item in matched_ingredients:
            print(f"   - {item['ingredient']} ({item['brand']}) - {item['calories']} cal per {item['unit']}")
        
        confirm = input("\nAre these the right ingredients? (y/n): ").strip().lower()
        
        if confirm == 'y':
            for item in matched_ingredients:
                unit_label = item['unit'].replace('100', '')  # shows 'g' or 'ml'
                amount = input(f"How much {item['ingredient']} did you use? (in {unit_label}): ").strip()
                used.append({
                    'ingredient': item['ingredient'],
                    'brand': item['brand'],
                    'amount': float(amount),
                    'unit': item['unit'],
                    'calories': item['calories'],
                    'protein': item['protein'],
                    'carbs': item['carbs'],
                    'fat': item['fat'],
                    'row_index': item['row_index'],
                    'from_pantry': True
                })
    
    if unmatched_ingredients:
        print(f"\n⚠️  Not in pantry (Claude will estimate):")
        for ingredient in unmatched_ingredients:
            print(f"   - {ingredient}")
    
    return used

def calculate_calories(used_ingredients):
    """Calculate exact calories from pantry ingredients"""
    total_calories = 0
    total_protein = 0
    total_carbs = 0
    total_fat = 0
    
    breakdown = []
    
    for item in used_ingredients:
        # calories per unit is per 100g or 100ml
        # so we divide amount by 100 and multiply by calories
        cal = (item['amount'] / 100) * item['calories']
        pro = (item['amount'] / 100) * item['protein']
        carb = (item['amount'] / 100) * item['carbs']
        fat = (item['amount'] / 100) * item['fat']
        
        total_calories += cal
        total_protein += pro
        total_carbs += carb
        total_fat += fat
        
        unit_label = item['unit'].replace('100', '')
        breakdown.append(f"{item['ingredient']}: {item['amount']}{unit_label} = {cal:.0f} cal")
    
    return {
        'total_calories': round(total_calories),
        'total_protein': round(total_protein, 1),
        'total_carbs': round(total_carbs, 1),
        'total_fat': round(total_fat, 1),
        'breakdown': breakdown
    }

def estimate_remaining(image_path, dish_name, unmatched, known_calories):
    """Ask Claude to estimate calories only for unmatched ingredients"""
    if not unmatched:
        return 0
    
    with open(image_path, 'rb') as f:
        image_data = base64.standard_b64encode(f.read()).decode('utf-8')

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=300,
        messages=[
            {
                'role': 'user',
                'content': [
                    {
                        'type': 'image',
                        'source': {
                            'type': 'base64',
                            'media_type': 'image/jpeg',
                            'data': image_data,
                        },
                    },
                    {
                        'type': 'text',
                        'text': f'''This is {dish_name}.
I have already calculated {known_calories} calories from these ingredients: {", ".join([i for i in unmatched])}.
These ingredients are NOT yet counted: {", ".join(unmatched)}

Estimate ONLY the calories from the uncounted ingredients.
Respond with just a number.'''
                    }
                ],
            }
        ],
    )
    
    try:
        return int(message.content[0].text.strip())
    except:
        return 0

def log_to_sheets(dish, meal_type, used_ingredients, total_nutrition, estimated_extra, dish_data=None):
    """Log final meal to Food Log sheet"""
    ingredients_str = ', '.join([f"{i['ingredient']} ({i['amount']}{i['unit'].replace('100','')})" 
                                  for i in used_ingredients])
    
    total_cal = total_nutrition['total_calories'] + estimated_extra
    
    # Use dish_data estimates if no pantry ingredients
    protein = total_nutrition['total_protein']
    carbs = total_nutrition['total_carbs']
    fat = total_nutrition['total_fat']
    
    row = [
        datetime.now().strftime('%Y-%m-%d %H:%M'),
        meal_type,
        dish,
        ingredients_str,
        total_cal,
        'Cooked' if used_ingredients else 'Ordered',
        f"Protein: {protein}g | Carbs: {carbs}g | Fat: {fat}g"
    ]
    
    food_worksheet.append_row(row)
    print(f"\n✅ Logged: {dish} - {total_cal} calories")
    print(f"   Protein: {protein}g | Carbs: {carbs}g | Fat: {fat}g")
    
    if estimated_extra > 0:
        print(f"   (includes ~{estimated_extra} estimated calories from untracked ingredients)")

def main():
    image_path = 'test_food.jpg'
    
    print("🔍 Analyzing your meal photo...")
    identification = identify_dish(image_path)
    print(f"\n{identification}")
    
    lines = identification.strip().split('\n')
    data = {}
    for line in lines:
        if ':' in line:
            key, value = line.split(':', 1)
            data[key.strip()] = value.strip()
    
    dish = data.get('Dish', 'Unknown dish')
    likely_ingredients = data.get('Likely ingredients', '')
    meal_type = data.get('Meal Type', 'Meal')
    
    pantry = get_pantry()
    matched, unmatched = match_with_pantry(likely_ingredients, pantry)
    used = get_amounts(matched, unmatched)
    nutrition = calculate_calories(used)
    
    print(f"\n📊 Calorie breakdown:")
    for item in nutrition['breakdown']:
        print(f"   {item}")
    
    estimated = estimate_remaining(image_path, dish, unmatched, nutrition['total_calories'])
    if estimated > 0:
        print(f"   Estimated from other ingredients: ~{estimated} cal")
    
    log_to_sheets(dish, meal_type, used, nutrition, estimated, data)

main()

