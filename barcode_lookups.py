import requests
import gspread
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

def lookup_barcode(barcode):
    """Look up product nutrition from Open Food Facts"""
    print(f"Looking up barcode: {barcode}...")
    url = f"https://world.openfoodfacts.org/api/v0/product/{barcode}.json"
    
    try:
        headers = {
            'User-Agent': 'CookingTracker/1.0'
        }
        response = requests.get(url, timeout=15, headers=headers)
        print(f"Status code: {response.status_code}")
        print(f"Response preview: {response.text[:200]}")
        
        data = response.json()
    except requests.exceptions.Timeout:
        print("❌ Request timed out")
        return None
    except requests.exceptions.ConnectionError:
        print("❌ Connection error - check internet")
        return None
    except Exception as e:
        print(f"❌ Error: {e}")
        return None
    
    if data['status'] == 1:
        product = data['product']
        nutriments = product.get('nutriments', {})
        
        if nutriments.get('energy-kcal_100ml'):
            unit = '100ml'
            calories = nutriments.get('energy-kcal_100ml', 0)
            protein = nutriments.get('proteins_100ml', 0)
            carbs = nutriments.get('carbohydrates_100ml', 0)
            fat = nutriments.get('fat_100ml', 0)
        else:
            unit = '100g'
            calories = nutriments.get('energy-kcal_100g', 0)
            protein = nutriments.get('proteins_100g', 0)
            carbs = nutriments.get('carbohydrates_100g', 0)
            fat = nutriments.get('fat_100g', 0)
        
        return {
            'name': product.get('product_name', 'Unknown'),
            'brand': product.get('brands', 'Unknown'),
            'unit': unit,
            'calories': calories,
            'protein': protein,
            'carbs': carbs,
            'fat': fat,
        }
    else:
        return None

def manual_entry():
    """Manually enter nutrition info if barcode not found"""
    print("\n📝 Enter nutrition info manually:")
    name = input("Ingredient name: ").strip()
    brand = input("Brand (or press enter to skip): ").strip()
    
    unit_choice = input("Is this a liquid or solid? (l/s): ").strip().lower()
    unit = '100ml' if unit_choice == 'l' else '100g'
    
    calories = input(f"Calories per {unit}: ").strip()
    protein = input(f"Protein per {unit} (g): ").strip()
    carbs = input(f"Carbs per {unit} (g): ").strip()
    fat = input(f"Fat per {unit} (g): ").strip()
    
    return {
        'name': name,
        'brand': brand,
        'unit': unit,
        'calories': calories,
        'protein': protein,
        'carbs': carbs,
        'fat': fat,
    }

def check_already_in_pantry(product_name):
    """Check if product already exists in pantry"""
    records = pantry_worksheet.get_all_records()
    for record in records:
        if record['Ingredient'].lower() == product_name.lower():
            return True
    return False

def add_to_pantry(product, quantity):
    """Add product to pantry sheet"""
    # Check if already exists
    if check_already_in_pantry(product['name']):
        print(f"\n⚠️  {product['name']} is already in your pantry!")
        overwrite = input("Update it anyway? (y/n): ").strip().lower()
        if overwrite != 'y':
            print("Skipped.")
            return

    row = [
        datetime.now().strftime('%Y-%m-%d'),
        product['name'],
        product['brand'],
        quantity,
        product['unit'],
        product['calories'],
        product['protein'],
        product['carbs'],
        product['fat'],
    ]
    
    pantry_worksheet.append_row(row)
    print(f"\n✅ {product['name']} added to pantry!")
    print(f"   {product['calories']} calories per {product['unit']}")
    print(f"   Protein: {product['protein']}g | Carbs: {product['carbs']}g | Fat: {product['fat']}g")

def main():
    print("🛒 Pantry Barcode Scanner")
    print("------------------------")
    
    while True:
        print("\nOptions:")
        print("1. Scan barcode")
        print("2. Add manually")
        print("3. Exit")
        
        choice = input("\nChoice (1/2/3): ").strip()
        
        if choice == '1':
            barcode = input("Enter barcode number: ").strip()
            product = lookup_barcode(barcode)
            
            if product:
                print(f"\n✅ Found: {product['name']} by {product['brand']}")
                print(f"   Unit: per {product['unit']}")
                print(f"   Calories: {product['calories']}")
                print(f"   Protein: {product['protein']}g")
                print(f"   Carbs: {product['carbs']}g")
                print(f"   Fat: {product['fat']}g")
                
                confirm = input("\nAdd to pantry? (y/n): ").strip().lower()
                if confirm == 'y':
                    quantity = input("How much did you buy? (e.g. 400g, 1L, 6 pack): ").strip()
                    add_to_pantry(product, quantity)
            else:
                print("❌ Product not found in database")
                manual = input("Add manually instead? (y/n): ").strip().lower()
                if manual == 'y':
                    product = manual_entry()
                    quantity = input("How much did you buy? (e.g. 400g, 1L, 6 pack): ").strip()
                    add_to_pantry(product, quantity)
        
        elif choice == '2':
            product = manual_entry()
            quantity = input("How much did you buy? (e.g. 400g, 1L, 6 pack): ").strip()
            add_to_pantry(product, quantity)
        
        elif choice == '3':
            print("Goodbye! 👋")
            break
        
        else:
            print("Invalid choice, try again")

main()