
import gspread
from google.oauth2.service_account import Credentials
import json
import os
from .config import GOOGLE_SHEETS_ID, GOOGLE_CREDENTIALS_JSON

def get_sheets_client():
    if not GOOGLE_CREDENTIALS_JSON or not os.path.exists(GOOGLE_CREDENTIALS_JSON):
        return None
    
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    try:
        creds = Credentials.from_service_account_file(GOOGLE_CREDENTIALS_JSON, scopes=scopes)
        client = gspread.authorize(creds)
        return client
    except Exception as e:
        print(f"Error authorizing Google Sheets: {e}")
        return None

def export_to_sheets(results_data):
    """
    results_data: list of dicts with keys matching header
    """
    client = get_sheets_client()
    if not client or not GOOGLE_SHEETS_ID:
        print("Google Sheets integration skipped (missing credentials or ID)")
        return False

    try:
        sheet = client.open_by_key(GOOGLE_SHEETS_ID).get_worksheet(0)
        
        # Define header
        header = [
            "Date", "Name", "Phone", "Target", "Overall Band", 
            "Grammar", "Writing", "Speaking", 
            "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8", "Q9", "Q10",
            "Writing Text", "Authenticity", "Suspicious", "Manager"
        ]
        
        # Check if header exists, if not, create it
        existing_header = sheet.row_values(1)
        if not existing_header:
            sheet.insert_row(header, 1)
            # Format header: blue background, white text, frozen
            sheet.format("A1:V1", {
                "backgroundColor": {"red": 0.0, "green": 0.0, "blue": 1.0},
                "horizontalAlignment": "CENTER",
                "textFormat": {"foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0}, "bold": True}
            })
            sheet.freeze(rows=1)

        # Append data
        for row in results_data:
            # Map dict to list based on header
            row_list = [
                row.get("Date", ""),
                row.get("Name", ""),
                row.get("Phone", ""),
                row.get("Target", ""),
                row.get("Overall Band", ""),
                row.get("Grammar", ""),
                row.get("Writing", ""),
                row.get("Speaking", ""),
                row.get("Q1", ""), row.get("Q2", ""), row.get("Q3", ""), 
                row.get("Q4", ""), row.get("Q5", ""), row.get("Q6", ""), 
                row.get("Q7", ""), row.get("Q8", ""), row.get("Q9", ""), 
                row.get("Q10", ""),
                row.get("Writing Text", ""),
                row.get("Authenticity", ""),
                row.get("Suspicious", ""),
                row.get("Manager", "")
            ]
            sheet.append_row(row_list)
            
            # Apply conditional formatting for the last row
            last_row_idx = len(sheet.get_all_values())
            
            # Band score colors: <5.5 red, 5.5-6.5 yellow, >6.5 green
            # (Note: Complex conditional formatting via API is harder, 
            # we'll stick to basic append for now or use sheet.format if needed)
            
        return True
    except Exception as e:
        print(f"Error exporting to Google Sheets: {e}")
        return False
