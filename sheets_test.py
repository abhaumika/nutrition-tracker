import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime

# Define what permissions we need
SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]

# Load your credentials file
creds = Credentials.from_service_account_file('credentials.json', scopes=SCOPES)

# Connect to Google Sheets
client = gspread.authorize(creds)

# Open your specific sheet using the Sheet ID you copied
SHEET_ID = '1WKEHbXRNVnJnD5s6x1MMpVaChO4moty2wAFH5ZkTPPM'
spreadsheet = client.open_by_key(SHEET_ID)

# Select the Food Log tab
worksheet = spreadsheet.worksheet('Food log')

# Write a test row
test_row = [
    datetime.now().strftime('%Y-%m-%d %H:%M'),  # Date
    'Lunch',                                      # Meal Type
    'Test Dish',                                  # Dish
    'Test Ingredients',                           # Ingredients
    '300',                                        # Calories
    'Cooked',                                     # Cooked/Ordered
    'This is a test row'                          # Notes
]

worksheet.append_row(test_row)
print("✅ Row successfully written to Google Sheets!")