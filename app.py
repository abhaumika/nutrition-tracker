from flask import Flask, request, jsonify, render_template
import anthropic
import gspread
import base64
import os
from google.oauth2.service_account import Credentials
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# Google Sheets setup
SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]

import json
google_creds = json.loads(os.environ.get('GOOGLE_CREDENTIALS', '{}'))
creds = Credentials.from_service_account_info(google_creds, scopes=SCOPES)

client = gspread.authorize(creds)
SHEET_ID = os.environ.get('SHEET_ID','1WKEHbXRNVnJnD5s6x1MMpVaChO4moty2wAFH5ZkTPPM')
spreadsheet = client.open_by_key(SHEET_ID)
food_worksheet = spreadsheet.worksheet('Food log')
pantry_worksheet = spreadsheet.worksheet('Pantry')
weight_worksheet = spreadsheet.worksheet('Weight Log')

# Claude setup
claude = anthropic.Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))

# Personal stats
HEIGHT_CM = 157
GENDER = 'female'
ACTIVITY_MULTIPLIER = 1.55
MIN_CALORIES = 1400
AGE = 25  # update this to your actual age

def get_pantry():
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

def get_todays_calories():
    records = food_worksheet.get_all_records()
    today = datetime.now().strftime('%Y-%m-%d')
    total = sum(float(r['Calories'] or 0) for r in records
                if r['Date'][:10] == today)
    return round(total)

def get_todays_macros():
    records = food_worksheet.get_all_records()
    today = datetime.now().strftime('%Y-%m-%d')
    protein = 0
    carbs = 0
    fat = 0
    for r in records:
        if r['Date'][:10] == today:
            notes = r.get('Notes', '')
            try:
                if 'Protein:' in notes:
                    protein += float(notes.split('Protein:')[1].split('g')[0].strip())
                if 'Carbs:' in notes:
                    carbs += float(notes.split('Carbs:')[1].split('g')[0].strip())
                if 'Fat:' in notes:
                    fat += float(notes.split('Fat:')[1].split('g')[0].strip())
            except:
                continue
    return round(protein, 1), round(carbs, 1), round(fat, 1)

def get_calorie_target():
    records = weight_worksheet.get_all_records()
    if records:
        return float(records[-1]['Calorie Target'])
    return 1600

@app.route('/')
def index():
    today_calories = get_todays_calories()
    target = get_calorie_target()
    remaining = target - today_calories
    now = datetime.now().strftime('%A, %d %b')
    protein, carbs, fat = get_todays_macros()
    return render_template('index.html',
                           today_calories=today_calories,
                           target=target,
                           remaining=remaining,
                           now=now,
                           protein=protein,
                           carbs=carbs,
                           fat=fat)

@app.route('/analyze_meal', methods=['POST'])
def analyze_meal():
    if 'photo' not in request.files:
        return jsonify({'error': 'No photo uploaded'}), 400

    photo = request.files['photo']
    image_data = base64.standard_b64encode(photo.read()).decode('utf-8')
    media_type = photo.content_type or 'image/jpeg'

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=500,
        messages=[{
            'role': 'user',
            'content': [
                {
                    'type': 'image',
                    'source': {
                        'type': 'base64',
                        'media_type': media_type,
                        'data': image_data,
                    },
                },
                {
                    'type': 'text',
                    'text': '''You are a nutrition expert familiar with Indian and South Asian cuisine.
Analyse this food photo. Recognise Indian dishes like dal, sabzi, roti, 
thali, idli, dosa, poha, upma, biryani, curry, and regional variants.
Use katori and roti as portion references where relevant.
Account for cooking methods like tadka, tempering, and ghee usage.
Also estimate the quantity/portion of each ingredient you can see.

Respond in exactly this format:
Dish: [name]
Likely ingredients: [comma separated list]
Estimated portions: [ingredient: quantity, ingredient: quantity, ...]
Meal Type: [Breakfast/Lunch/Dinner/Snack]
Calories estimate: [number only]
Protein estimate: [number only, in grams]
Carbs estimate: [number only, in grams]
Fat estimate: [number only, in grams]''' 
                }
            ],
        }]
    )

    response_text = message.content[0].text
    lines = response_text.strip().split('\n')
    data = {}
    for line in lines:
        if ':' in line:
            key, value = line.split(':', 1)
            data[key.strip()] = value.strip()

    pantry = get_pantry()
    likely_ingredients = data.get('Likely ingredients', '')

    matched = []
    for ingredient in likely_ingredients.split(','):
        ingredient = ingredient.strip().lower()
        for item in pantry:
            if ingredient in item['ingredient'].lower() or \
               item['ingredient'].lower() in ingredient:
                matched.append(item)
                break

    return jsonify({
        'dish': data.get('Dish', 'Unknown'),
        'meal_type': data.get('Meal Type', 'Meal'),
        'likely_ingredients': likely_ingredients,
        'estimated_portions': data.get('Estimated portions', ''),
        'calories_estimate': data.get('Calories estimate', '0'),
        'protein_estimate': data.get('Protein estimate', '0'),
        'carbs_estimate': data.get('Carbs estimate', '0'),
        'fat_estimate': data.get('Fat estimate', '0'),
        'pantry_matches': matched,
        'image_data': image_data,
        'media_type': media_type
    })
    

@app.route('/log_meal', methods=['POST'])
def log_meal():
    data = request.json
    dish = data.get('dish')
    meal_type = data.get('meal_type')
    selected_ingredients = data.get('selected_ingredients', [])

    total_calories = 0
    total_protein = 0
    total_carbs = 0
    total_fat = 0
    ingredients_str = ''

    if selected_ingredients:
        for item in selected_ingredients:
            amount = float(item['amount'])
            cal = (amount / 100) * float(item['calories'])
            pro = (amount / 100) * float(item['protein'])
            carb = (amount / 100) * float(item['carbs'])
            fat = (amount / 100) * float(item['fat'])
            total_calories += cal
            total_protein += pro
            total_carbs += carb
            total_fat += fat
        ingredients_str = ', '.join([f"{i['ingredient']} ({i['amount']})"
                                      for i in selected_ingredients])
        cooked_ordered = 'Cooked'
    else:
        total_calories = float(data.get('calories_estimate', 0))
        total_protein = float(data.get('protein_estimate', 0))
        total_carbs = float(data.get('carbs_estimate', 0))
        total_fat = float(data.get('fat_estimate', 0))
        ingredients_str = data.get('likely_ingredients', '')
        cooked_ordered = 'Ordered'

    row = [
        datetime.now().strftime('%Y-%m-%d %H:%M'),
        meal_type,
        dish,
        ingredients_str,
        round(total_calories),
        cooked_ordered,
        f"Protein: {round(total_protein, 1)}g | Carbs: {round(total_carbs, 1)}g | Fat: {round(total_fat, 1)}g"
    ]

    food_worksheet.append_row(row)

    return jsonify({
        'success': True,
        'calories': round(total_calories),
        'protein': round(total_protein, 1),
        'carbs': round(total_carbs, 1),
        'fat': round(total_fat, 1),
        'message': f"✅ Logged {dish} - {round(total_calories)} calories"
    })

@app.route('/log_weight', methods=['POST'])
def log_weight():
    data = request.json
    current_weight = float(data.get('weight'))
    goal_weight = float(data.get('goal_weight'))

    bmr = (10 * current_weight) + (6.25 * HEIGHT_CM) - (5 * AGE) - 161
    tdee = bmr * ACTIVITY_MULTIPLIER
    target = max(round(tdee - 500), MIN_CALORIES)

    records = weight_worksheet.get_all_records()
    weight_change = 0
    if records:
        last_weight = float(records[-1]['Weight(kg)'])
        weight_change = round(current_weight - last_weight, 1)
        if weight_change < -0.7:
            target = min(round(target + 200), round(tdee))
        elif weight_change > -0.1 and current_weight > goal_weight:
            target = max(round(target - 200), MIN_CALORIES)

    weight_to_lose = current_weight - goal_weight
    deficit = tdee - target
    weeks = round((weight_to_lose * 7700) / deficit) if deficit > 0 else 0

    row = [
        datetime.now().strftime('%Y-%m-%d'),
        current_weight,
        target,
        0,
        '🆕 Logged'
    ]
    weight_worksheet.append_row(row)

    return jsonify({
        'success': True,
        'target': target,
        'weeks': weeks,
        'weight_change': weight_change,
        'message': f"✅ Weight logged! Target: {target} cal/day. Goal in ~{weeks} weeks."
    })

@app.route('/analyze_groceries', methods=['POST'])
def analyze_groceries():
    if 'photo' not in request.files:
        return jsonify({'error': 'No photo uploaded'}), 400

    photo = request.files['photo']
    image_data = base64.standard_b64encode(photo.read()).decode('utf-8')
    media_type = photo.content_type or 'image/jpeg'

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=500,
        messages=[{
            'role': 'user',
            'content': [
                {
                    'type': 'image',
                    'source': {
                        'type': 'base64',
                        'media_type': media_type,
                        'data': image_data,
                    },
                },
                {
                    'type': 'text',
                    'text': '''Analyze this grocery/ingredients photo.
For each ingredient respond in exactly this format:
INGREDIENT: [name] | QUANTITY: [amount with unit] | CATEGORY: [protein/vegetable/dairy/grain/fat/other]
List each on a new line.'''
                }
            ],
        }]
    )

    response_text = message.content[0].text
    lines = response_text.strip().split('\n')
    logged = []

    for line in lines:
        if 'INGREDIENT:' in line:
            parts = line.split('|')
            if len(parts) >= 2:
                ingredient = parts[0].replace('INGREDIENT:', '').strip()
                quantity = parts[1].replace('QUANTITY:', '').strip()
                row = [
                    datetime.now().strftime('%Y-%m-%d'),
                    ingredient,
                    '',
                    quantity,
                    '100g',
                    0, 0, 0, 0
                ]
                pantry_worksheet.append_row(row)
                logged.append(ingredient)

    return jsonify({
        'success': True,
        'message': f"✅ Added {len(logged)} items to pantry: {', '.join(logged)}"
    })

@app.route('/pantry_view')

def pantry_view():
    pantry = get_pantry()
    return jsonify(pantry)

@app.route('/recalculate', methods=['POST'])
def recalculate():
    data = request.json
    dish = data.get('dish')
    meal_type = data.get('meal_type', 'Meal')

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=300,
        messages=[{
            'role': 'user',
            'content': f'''You are a nutrition expert familiar with Indian and South Asian cuisine.
Estimate nutrition for this dish: {dish}
Account for typical Indian cooking methods including ghee, oil tadka, and spices.
Respond in exactly this format:
Calories: [number only]
Protein: [number only, in grams]
Carbs: [number only, in grams]
Fat: [number only, in grams]'''
        }]
    )


    response_text = message.content[0].text
    lines = response_text.strip().split('\n')
    data = {}
    for line in lines:
        if ':' in line:
            key, value = line.split(':', 1)
            data[key.strip()] = value.strip()

    return jsonify({
        'calories': data.get('Calories', '0'),
        'protein': data.get('Protein', '0'),
        'carbs': data.get('Carbs', '0'),
        'fat': data.get('Fat', '0'),
    })




@app.route('/adjust_for_cooking', methods=['POST'])
def adjust_for_cooking():
    data = request.json
    dish = data.get('dish')
    cooking_method = data.get('cooking_method')
    current_calories = data.get('current_calories')

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=300,
        messages=[{
            'role': 'user',
            'content': f'''You are a nutrition expert familiar with Indian and South Asian cuisine.
The dish is: {dish}
It was cooked using: {cooking_method}
Current calorie estimate: {current_calories}

Adjust the nutrition based on the cooking method.
For example:
- Air fryer uses minimal oil vs deep frying
- Steamed has no added fat
- Dry roasted has no oil
- Tadka with ghee adds calories
- Boiled removes some nutrients

Respond in exactly this format:
Calories: [number only]
Protein: [number only, in grams]
Carbs: [number only, in grams]
Fat: [number only, in grams]
Note: [one sentence explaining the adjustment]'''
        }]
    )

    response_text = message.content[0].text
    lines = response_text.strip().split('\n')
    result = {}
    for line in lines:
        if ':' in line:
            key, value = line.split(':', 1)
            result[key.strip()] = value.strip()

    return jsonify({
        'calories': result.get('Calories', current_calories),
        'protein': result.get('Protein', '0'),
        'carbs': result.get('Carbs', '0'),
        'fat': result.get('Fat', '0'),
        'note': result.get('Note', '')
    })



if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
