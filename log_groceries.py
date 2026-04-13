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
pantry_worksheet = spreadsheet.worksheet('Pantry')

# Claude setup
claude = anthropic.Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))

def analyze_grocery_photo(image_path):
    with open(image_path, 'rb') as f:
        image_data = base64.standard_b64encode(f.read()).decode('utf-8')

    message = claude.messages.create(
        model='claude-opus-4-5',
        max_tokens=1024,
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
                        'text': '''Analyze this grocery/ingredients photo. 
For each ingredient you can see, respond in exactly this format:
INGREDIENT: [name] | QUANTITY: [amount with unit] | CATEGORY: [protein/vegetable/dairy/grain/fat/other]

List each ingredient on a new line. Be specific with quantities where visible.'''
                    }
                ],
            }
        ],
    )

    return message.content[0].text

def parse_and_log_groceries(analysis):
    lines = analysis.strip().split('\n')
    logged = []
    
    for line in lines:
        if 'INGREDIENT:' in line:
            parts = line.split('|')
            if len(parts) >= 2:
                ingredient = parts[0].replace('INGREDIENT:', '').strip()
                quantity = parts[1].replace('QUANTITY:', '').strip()
                category = parts[2].replace('CATEGORY:', '').strip() if len(parts) > 2 else ''
                
                row = [
                    datetime.now().strftime('%Y-%m-%d'),
                    ingredient,
                    quantity,
                    quantity,  # quantity used starts same as bought
                    '0',       # remaining starts at 0, will update as you cook
                ]
                
                pantry_worksheet.append_row(row)
                logged.append(f"{ingredient} - {quantity}")
                print(f"✅ Added to pantry: {ingredient} - {quantity}")
    
    return logged

# Run it
image_path = 'test_grocery.jpg'
print("Analyzing grocery photo...")
analysis = analyze_grocery_photo(image_path)
print("\nClaude's analysis:")
print(analysis)
print("\nLogging to pantry...")
parse_and_log_groceries(analysis)
print("\n✅ Pantry updated!")