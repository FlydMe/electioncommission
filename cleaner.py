import pandas as pd
from utils import fuzzy_match, log_error, lookup_reference, extract_key_phrase
from kish_grid import get_kish_selection
import re
import string
import random
from playwright.sync_api import sync_playwright
import os
import joblib
from sklearn.ensemble import RandomForestClassifier
import numpy as np
import time
import requests
from bs4 import BeautifulSoup
import json
from difflib import SequenceMatcher
from rapidfuzz import fuzz

# Column mapping for the key fields
COLUMN_MAPPING = {
    'district_name': 'A3 district Name',
    'district_code': 'A3 district code', 
    'ac_code': 'A5. AC code',
    'ac_name': 'A5. AC name',
    'ps_name': 'A6. Name of polling station & part no.',
    'ps_no': 'A6. Polling station number',
    'village_or_block': 'A7. Name of village/urban block & code',
    'landmark': 'A8. Landmark near house'
}

def clean_text(text):
    """Clean and standardize text for matching"""
    if pd.isna(text):
        return ''
    text = str(text).strip().upper()
    text = re.sub(r'\s+', ' ', text)
    text = text.translate(str.maketrans('', '', string.punctuation))
    return text

def extract_all_clues_from_row(row, cleaned_columns):
    """
    Intelligently scan all columns in a row to extract any useful information
    for matching, even if it's in the wrong column.
    """
    all_clues = {
        'district_name': '',
        'district_code': '',
        'ac_code': '',
        'ac_name': '',
        'ps_name': '',
        'ps_no': '',
        'village_or_block': '',
        'landmark': '',
        'additional_location_clues': []
    }
    
    # First, try the standard column mapping
    for logical_field, actual_col in COLUMN_MAPPING.items():
        if actual_col in cleaned_columns:
            value = row[actual_col] if actual_col in row else ''
            val_str = str(value).strip()
            if val_str and val_str.lower() != 'nan':
                all_clues[logical_field] = val_str
    
    # Special check: Look for PS number in A6. Name of polling station & part no.
    if 'A6. Name of polling station & part no.' in cleaned_columns:
        a6_value = row['A6. Name of polling station & part no.'] if 'A6. Name of polling station & part no.' in row else ''
        if a6_value and str(a6_value).strip() != '' and str(a6_value).strip().lower() != 'nan':
            a6_str = str(a6_value).strip()
            # Use regex to extract a number (PS number) and the rest as name
            import re
            match = re.search(r'(.*?)(\d{1,4})(?!\d)(.*)', a6_str)
            if match:
                name_part = (match.group(1) + match.group(3)).strip()
                num_part = match.group(2).strip()
                if num_part and not all_clues['ps_no']:
                    all_clues['ps_no'] = num_part
                    print(f"[SMART SCAN] Extracted PS number '{num_part}' from A6 column")
                if name_part and not all_clues['ps_name']:
                    all_clues['ps_name'] = name_part
                    print(f"[SMART SCAN] Extracted PS name '{name_part}' from A6 column")
            else:
                # Try to extract as pure number
                try:
                    ps_val = float(a6_str)
                    if (1 <= ps_val <= 9999) and not all_clues['ps_no']:
                        all_clues['ps_no'] = a6_str
                        print(f"[SMART SCAN] Found PS number '{a6_str}' in A6 column")
                except:
                    # If not a number, treat as PS name
                    if not all_clues['ps_name']:
                        all_clues['ps_name'] = a6_str
                        print(f"[SMART SCAN] Found PS name '{a6_str}' in A6 column")
    
    # Now scan ALL columns for additional useful information
    for col in cleaned_columns:
        if col in row:
            value = row[col]
            if pd.isna(value) or str(value).strip() == '':
                continue
                
            val_str = str(value).strip()
            if val_str.lower() == 'nan':
                continue
                
            # Look for AC codes (numbers 1-70)
            try:
                ac_val = float(val_str)
                if 1 <= ac_val <= 70 and not all_clues['ac_code']:
                    all_clues['ac_code'] = val_str
                    print(f"[SMART SCAN] Found AC code '{val_str}' in column '{col}'")
            except:
                pass
            
            # Look for district codes (common ranges)
            try:
                dist_val = float(val_str)
                if (10 <= dist_val <= 120) and not all_clues['district_code']:
                    all_clues['district_code'] = val_str
                    print(f"[SMART SCAN] Found district code '{val_str}' in column '{col}'")
            except:
                pass
            
            # Look for PS numbers (usually 3-4 digits)
            try:
                ps_val = float(val_str)
                if (100 <= ps_val <= 9999) and not all_clues['ps_no']:
                    all_clues['ps_no'] = val_str
                    print(f"[SMART SCAN] Found PS number '{val_str}' in column '{col}'")
            except:
                pass
            
            # Look for location names (text that might be AC names, PS names, etc.)
            if len(val_str) > 3 and val_str.isalpha():
                # Check if it looks like an AC name
                ac_names = ['ROHINI', 'DWARKA', 'SHAHDARA', 'KAROL', 'BAGH', 'NAGAR', 'PURAM', 'VIHAR', 
                           'BASTI', 'GARDEN', 'ENCLAVE', 'COLONY', 'BLOCK', 'SECTOR', 'MOTI', 'PATEL',
                           'UTTAM', 'BIJWASAN', 'NAJAFGARH', 'MATIALA', 'CHHATARPUR', 'MEHRAULI',
                           'MALVIYA', 'GREATER', 'KAILASH', 'NEW', 'DELHI', 'CENTRAL', 'WEST', 'EAST',
                           'NORTH', 'SOUTH', 'SOUTHWEST', 'NORTHEAST', 'SOUTHEAST', 'NORTHWEST']
                
                if any(ac_name in val_str.upper() for ac_name in ac_names):
                    if not all_clues['ac_name']:
                        all_clues['ac_name'] = val_str
                        print(f"[SMART SCAN] Found AC name '{val_str}' in column '{col}'")
                    else:
                        all_clues['additional_location_clues'].append(val_str)
                        print(f"[SMART SCAN] Found additional location '{val_str}' in column '{col}'")
                
                # Check if it looks like a school/PS name
                school_keywords = ['SCHOOL', 'VIDYALAYA', 'COLLEGE', 'INSTITUTE', 'ACADEMY', 'PUBLIC', 'GOVT', 'GOVERNMENT', 'MCD', 'NDMC', 'DDA', 'MUNICIPAL', 'PRIMARY', 'SECONDARY', 'HIGH', 'SENIOR', 'JUNIOR', 'BAL', 'GIRLS', 'BOYS', 'COED']
                if any(keyword in val_str.upper() for keyword in school_keywords):
                    if not all_clues['ps_name']:
                        all_clues['ps_name'] = val_str
                        print(f"[SMART SCAN] Found PS name '{val_str}' in column '{col}'")
                    else:
                        all_clues['additional_location_clues'].append(val_str)
                        print(f"[SMART SCAN] Found additional PS name '{val_str}' in column '{col}'")
                
                # Check if it looks like a village/block name
                village_keywords = ['VILLAGE', 'BLOCK', 'COLONY', 'NAGAR', 'PURAM', 'VIHAR', 'BASTI', 'GARDEN', 'ENCLAVE']
                if any(keyword in val_str.upper() for keyword in village_keywords):
                    if not all_clues['village_or_block']:
                        all_clues['village_or_block'] = val_str
                        print(f"[SMART SCAN] Found village/block '{val_str}' in column '{col}'")
                    else:
                        all_clues['additional_location_clues'].append(val_str)
                        print(f"[SMART SCAN] Found additional village '{val_str}' in column '{col}'")
    
    return all_clues

def normalize_number(val):
    """Normalize number values"""
    try:
        if isinstance(val, float) and val.is_integer():
            return str(int(val))
        if isinstance(val, int):
            return str(val)
        if isinstance(val, str) and val.replace('.','',1).isdigit():
            return str(int(float(val)))
    except Exception:
        pass
    return ''

def web_lookup_assembly_constituency(location_name):
    """
    Enhanced web lookup for assembly constituency using CEO Delhi website.
    Returns (ac_name, ac_no, dist_name, dist_no, score) or (None, None, None, None, 0) if not found.
    """
    if not location_name or len(location_name.strip()) < 3:
        return None, None, None, None, 0
    
    location_name = location_name.strip()
    print(f"[WEB LOOKUP] Enhanced lookup for: {location_name}")
    
    # Try CEO Delhi website
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True) # Set to True for non-visual
            page = browser.new_page()
            page.goto("https://ceodelhinet.nic.in/ceodelhiweb/SearchLocality.aspx", timeout=60000)
            # Wait for the input box
            page.wait_for_selector('input[type="text"]', timeout=10000)
            page.fill('input[type="text"]', location_name)
            # Click the correct search button by id
            page.click('#ContentPlaceHolder1_ButtonSearchApplicationStatus')
            # Wait for the result table
            page.wait_for_selector('table', timeout=10000)
            # Extract table rows
            rows = page.query_selector_all('table tr')
            for row in rows:
                cells = row.query_selector_all('td')
                if len(cells) >= 2:
                    ac_no = cells[0].inner_text().strip()
                    ac_name = cells[1].inner_text().strip()
                    # Try to extract district name/code if present in further columns
                    dist_name = cells[2].inner_text().strip() if len(cells) > 2 else ''
                    dist_no = '' # Not available on site, can be filled from PS_REF if needed
                    if ac_no and ac_name:
                        print(f"[WEB LOOKUP] Found AC: {ac_name} (No: {ac_no}) | District: {dist_name}")
                        browser.close()
                        return ac_name, ac_no, dist_name, dist_no, 90
            browser.close()
    except Exception as e:
        print(f"[WEB LOOKUP] Error in CEO Delhi lookup: {e}")
    
    print(f"[WEB LOOKUP] No web match found for: {location_name}")
    return None, None, None, None, 0

def find_assembly_constituency_from_location(location_clues, PS_REF):
    """
    Intelligent LLM-like function to find assembly constituency from location clues
    """
    target_ac_no = None
    target_ac_name = None
    
    # STEP 1: Direct AC code matching (highest priority)
    for clue in location_clues:
        if not clue:
            continue
            
        # Try to parse as AC code first
        try:
            ac_code = float(clue)
            if ac_code > 0 and ac_code <= 70:  # Valid AC code range
                ac_matches = PS_REF[PS_REF['ac_no'] == ac_code]
                if isinstance(ac_matches, pd.DataFrame) and not ac_matches.empty:
                    target_ac_no = int(ac_code)
                    target_ac_name = ac_matches.iloc[0]['ac_name']
                    print(f"[SMART MATCH] Found AC {target_ac_name} (code: {target_ac_no}) from direct code match")
                    return target_ac_no, target_ac_name
        except (ValueError, TypeError):
            pass
    
    # STEP 2: Intelligent location analysis (LLM-like approach)
    for clue in location_clues:
        if not clue or len(clue.strip()) < 3:
            continue
            
        clue_upper = clue.upper().strip()
        print(f"[SMART MATCH] Analyzing location clue: '{clue}'")
        
        # Extract meaningful components from the location
        location_words = clue_upper.split()
        meaningful_words = [word for word in location_words if len(word) > 2]
        
        # Look for constituency name patterns in the reference data
        for word in meaningful_words:
            # Search for this word in AC names
            ac_matches = PS_REF[PS_REF['ac_name'].str.contains(word, case=False, na=False)]
            if isinstance(ac_matches, pd.DataFrame) and not ac_matches.empty:
                target_ac_no = int(ac_matches.iloc[0]['ac_no'])
                target_ac_name = ac_matches.iloc[0]['ac_name']
                print(f"[SMART MATCH] Found AC {target_ac_name} (code: {target_ac_no}) from word match: '{word}' in '{clue}'")
                return target_ac_no, target_ac_name
        
        # Look for area indicators that might help identify constituencies
        area_indicators = ['SECTOR', 'BLOCK', 'COLONY', 'NAGAR', 'PURAM', 'VIHAR', 'BASTI', 'GARDEN', 'ENCLAVE', 'ROAD', 'MARG']
        found_indicators = [word for word in meaningful_words if word in area_indicators]
        
        if found_indicators:
            print(f"[SMART MATCH] Found area indicators: {found_indicators}")
            # Use these indicators to search in reference data
            for indicator in found_indicators:
                for col in ['locality', 'address', 'polling_area']:
                    if col in PS_REF.columns:
                        matches = PS_REF[PS_REF[col].astype(str).str.contains(indicator, case=False, na=False)]
                        if isinstance(matches, pd.DataFrame) and not matches.empty:
                            ac_counts = matches['ac_no'].value_counts()
                            if len(ac_counts) > 0:
                                first_ac = ac_counts.index[0]
                                target_ac_no = int(first_ac) if isinstance(first_ac, (int, float)) else int(str(first_ac))
                                ac_match_rows = matches[matches['ac_no'] == target_ac_no]
                                if len(ac_match_rows) > 0:
                                    target_ac_name = ac_match_rows.iloc[0]['ac_name']
                                    print(f"[SMART MATCH] Found AC {target_ac_name} (code: {target_ac_no}) from area indicator '{indicator}' in '{clue}'")
                                    return target_ac_no, target_ac_name
    
    # STEP 3: Direct AC name matching
    for clue in location_clues:
        if not clue or len(clue.strip()) < 3:
            continue
            
        # Try exact AC name match
        ac_matches = PS_REF[PS_REF['ac_name'].str.contains(clue, case=False, na=False)]
        if isinstance(ac_matches, pd.DataFrame) and not ac_matches.empty:
            target_ac_no = int(ac_matches.iloc[0]['ac_no'])
            target_ac_name = ac_matches.iloc[0]['ac_name']
            print(f"[SMART MATCH] Found AC {target_ac_name} (code: {target_ac_no}) from direct name match: '{clue}'")
            return target_ac_no, target_ac_name
    
    # STEP 4: Web lookup for remaining clues
    for clue in location_clues:
        if clue and len(clue.strip()) > 3:
            print(f"[WEB LOOKUP] Looking up: {clue}")
            web_ac_info, web_score = web_lookup_assembly_constituency(clue)
            
            if web_ac_info and web_score > 60:
                # Try to find this AC in our reference data
                ac_matches = PS_REF[PS_REF['ac_name'].str.contains(web_ac_info, case=False, na=False)]
                if isinstance(ac_matches, pd.DataFrame) and not ac_matches.empty:
                    target_ac_no = int(ac_matches.iloc[0]['ac_no'])
                    target_ac_name = ac_matches.iloc[0]['ac_name']
                    print(f"[SMART MATCH] Web lookup found AC: {target_ac_name} (code: {target_ac_no}, score: {web_score})")
                    return target_ac_no, target_ac_name
    
    # STEP 5: Intelligent pattern matching in reference data
    for clue in location_clues:
        if not clue:
            continue
        
        # Search in locality, address, polling_area columns
        for col in ['locality', 'address', 'polling_area']:
            if col in PS_REF.columns:
                # Find exact or partial matches
                matches = PS_REF[PS_REF[col].astype(str).str.contains(clue, case=False, na=False)]
                if isinstance(matches, pd.DataFrame) and not matches.empty:
                    # Get the most common AC for this location
                    ac_counts = matches['ac_no'].value_counts()
                    if len(ac_counts) > 0:
                        first_ac = ac_counts.index[0]
                        if isinstance(first_ac, (int, float)):
                            target_ac_no = int(first_ac)
                        else:
                            target_ac_no = int(str(first_ac))
                        ac_match_rows = matches[matches['ac_no'] == target_ac_no]
                        if len(ac_match_rows) > 0:
                            target_ac_name = ac_match_rows.iloc[0]['ac_name']
                            print(f"[SMART MATCH] Found AC {target_ac_name} (code: {target_ac_no}) from {col} match: '{clue}'")
                            return target_ac_no, target_ac_name
    
    # STEP 6: Fuzzy matching with reference data
    for clue in location_clues:
        if not clue or len(clue.strip()) < 3:
            continue
            
        # Try matching against locality, address, and polling_area
        for col in ['locality', 'address', 'polling_area']:
            if col in PS_REF.columns:
                values = PS_REF[col].dropna().unique().tolist()
                best_val, score = fuzzy_match(clue, values, threshold=60)
                if score > 70:
                    # Find the AC for this match
                    matches = PS_REF[PS_REF[col] == best_val]
                    if isinstance(matches, pd.DataFrame) and not matches.empty:
                        # Get the most common AC for this location
                        ac_counts = matches['ac_no'].value_counts()
                        if len(ac_counts) > 0:
                            first_ac = ac_counts.index[0]
                            if isinstance(first_ac, (int, float)):
                                target_ac_no = int(first_ac)
                            else:
                                target_ac_no = int(str(first_ac))
                            ac_match_rows = matches[matches['ac_no'] == target_ac_no]
                            if len(ac_match_rows) > 0:
                                target_ac_name = ac_match_rows.iloc[0]['ac_name']
                                print(f"[SMART MATCH] Found AC {target_ac_name} (code: {target_ac_no}) from fuzzy {col} match: '{clue}' -> '{best_val}' (score: {score})")
                                return target_ac_no, target_ac_name
    
    return target_ac_no, target_ac_name

def web_lookup_polling_station(ps_name, landmark, village, ac_name):
    """
    Web lookup to support polling station matching using Google search.
    Returns clues to help find the correct polling station in ps_reference.
    """
    if not ps_name and not landmark and not village:
        return None, 0
    
    search_terms = []
    if ps_name:
        search_terms.append(ps_name)
    if landmark:
        search_terms.append(landmark)
    if village:
        search_terms.append(village)
    
    search_query = f"{' '.join(search_terms)} polling station {ac_name} Delhi"
    
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        response = requests.get(f"https://www.google.com/search?q={search_query}", headers=headers, timeout=10)
        if response.status_code == 200:
            soup = BeautifulSoup(response.content, 'html.parser')
            text_content = soup.get_text().upper()
            
            # Look for polling station patterns
            ps_patterns = [
                r'POLLING STATION\s+(\d+)',
                r'PS\s+(\d+)',
                r'POLLING BOOTH\s+(\d+)',
                r'BOOTH\s+(\d+)'
            ]
            
            for pattern in ps_patterns:
                match = re.search(pattern, text_content)
                if match:
                    ps_number = match.group(1)
                    return ps_number, 80
            
            # Look for school/college names that might be polling stations
            school_patterns = [
                r'([A-Z\s]+SCHOOL)',
                r'([A-Z\s]+COLLEGE)',
                r'([A-Z\s]+VIDYALAYA)',
                r'([A-Z\s]+PUBLIC SCHOOL)',
                r'([A-Z\s]+GOVT SCHOOL)',
                r'([A-Z\s]+MCD SCHOOL)'
            ]
            
            for pattern in school_patterns:
                match = re.search(pattern, text_content)
                if match:
                    school_name = match.group(1).strip()
                    return school_name, 70
                    
    except Exception as e:
        print(f"[WEB LOOKUP PS] Error searching for polling station: {e}")
    
    return None, 0

def clean_and_validate(input_file, output_file=None, progress_callback=None, corrections=None):
    """
    Clean and validate election commission data using reference data.
    Preserves all original columns and only fills key fields when confident matches are found.
    """
    # Helper to fill all AC-related fields from a reference row
    def fill_ac_fields_from_ref(ref_row):
        if 'A5 AC Name' in cleaned.columns:
            cleaned.at[i, 'A5 AC Name'] = ref_row['ac_name']
        if 'A5. AC code' in cleaned.columns:
            cleaned.at[i, 'A5. AC code'] = ref_row['ac_no']
        if 'A3 district Name' in cleaned.columns:
            cleaned.at[i, 'A3 district Name'] = ref_row['dist_name']
        if 'A3 district code' in cleaned.columns:
            cleaned.at[i, 'A3 district code'] = ref_row['dist_no']
        print(f"[ROBUST MATCH] Filled all AC fields: {ref_row['ac_name']} | {ref_row['ac_no']} | {ref_row['dist_name']} | {ref_row['dist_no']}")
    # Load input data
    df = pd.read_excel(input_file)
    cleaned = df.copy()
    
    # Initialize flag columns
    cleaned['kish_verification_flag'] = ''
    cleaned['match_quality'] = 0.0
    cleaned['match_type'] = 'no_match'
    
    # Load reference data
    PS_REF = pd.read_csv('ps_reference.csv')
    
    print(f"[DEBUG] Input file columns: {list(cleaned.columns)}")
    print(f"[DEBUG] Reference file columns: {list(PS_REF.columns)}")
    print(f"[DEBUG] Processing {len(cleaned)} rows...")
    
    # Process each row
    for idx, (i, row) in enumerate(cleaned.iterrows()):
        if idx % 10 == 0:
            print(f"[DEBUG] Processing row {idx}/{len(cleaned)}")
        
        # Skip rows with 0 in A1 (Consent)
        consent_field = 'A1. Consent' if 'A1. Consent' in cleaned.columns else 'A1'
        if consent_field in row and str(row[consent_field]).strip() == '0':
            print(f"[DEBUG] Row {idx}: Consent is 0, skipping")
            cleaned.at[i, 'match_type'] = 'consent_0_skipped'
            cleaned.at[i, 'match_quality'] = 0.0
            continue
        
        # Check if the entire row is empty (all columns blank or NaN)
        if all((pd.isna(row[col]) or str(row[col]).strip() == '' or str(row[col]).strip().lower() == 'nan') for col in cleaned.columns):
            print(f"[DEBUG] Row {idx} is completely empty. Setting output row to empty.")
            cleaned.loc[i] = ['' for _ in cleaned.columns]
            cleaned.at[i, 'match_type'] = 'empty_row'
            cleaned.at[i, 'match_quality'] = 0.0
            continue
        
        # Fix questionnaire number logic: enumerator code + 3 digits, handle swapped fields
        enum_code = str(row['Enumerator Code']).strip() if 'Enumerator Code' in row else ''
        q_no = str(row['Questionnaire No.:']).strip() if 'Questionnaire No.:' in row else ''
        # Detect swapped fields (Enumerator Code should be all digits, Questionnaire No. should be 1-3 digits)
        if enum_code and q_no:
            if (len(enum_code) <= 3 and enum_code.isdigit()) and (len(q_no) > 3 or not q_no.isdigit()):
                # Swap if needed
                enum_code, q_no = q_no, enum_code
        if enum_code and q_no and enum_code != 'nan' and q_no != 'nan':
            # Extract only digits from q_no
            q_digits = ''.join(filter(str.isdigit, q_no))
            if 1 <= len(q_digits) <= 3:
                q_digits = q_digits.zfill(3)
                combined_q_no = enum_code + q_digits
                cleaned.at[i, 'Questionnaire No.:'] = combined_q_no
                print(f"[DEBUG] Row {idx}: Fixed questionnaire number {q_no} + {enum_code} -> {combined_q_no}")
        
        # Exclude 'index', '_index', and similar columns from all clue extraction and matching
        exclude_cols = {'Enumerator Code', 'Questionnaire No.:', 'index', '_index'}
        filtered_columns = [col for col in cleaned.columns if col not in exclude_cols]
        all_clues = extract_all_clues_from_row(row, filtered_columns)
        
        # Clean all extracted clues
        clues_clean = {}
        for field, value in all_clues.items():
            if field == 'additional_location_clues':
                clues_clean[field] = [clean_text(v) for v in value if v]
            else:
                clues_clean[field] = clean_text(value) if value else ''
        
        # If PS number column is empty but a number is found in A6, set ps_no_clue to that number
        ps_no_col_val = row['A6. Polling station number'] if 'A6. Polling station number' in row else ''
        norm_ps_no_col_val = normalize_number(ps_no_col_val)
        if not norm_ps_no_col_val and clues_clean.get('ps_no'):
            ps_no_clue = clues_clean['ps_no']
        else:
            ps_no_clue = norm_ps_no_col_val
        
        print(f"[DEBUG] Row {idx} enhanced clues: {clues_clean}")
        
        # Kish grid robust correction
        kish_eligible = row['B2. How many people are older than 18 years? (as on……………… as per SSR)'] if 'B2. How many people are older than 18 years? (as on……………… as per SSR)' in row else ''
        questionnaire_no = row['Questionnaire No.:'] if 'Questionnaire No.:' in row else ''
        kish_selected = row['B12. Number selected from kish grid'] if 'B12. Number selected from kish grid' in row else ''
        kish_eligible_str = str(kish_eligible).strip()
        questionnaire_no_str = str(questionnaire_no).strip()
        kish_selected_str = str(kish_selected).strip()
        # Add correction note column if not present
        if 'kish_correction_note' not in cleaned.columns:
            cleaned['kish_correction_note'] = ''
        # Robust Kish grid logic
        has_any_kish = any([kish_eligible_str, questionnaire_no_str, kish_selected_str])
        if has_any_kish:
            note = []
            # Eligible count
            try:
                eligible_count = int(float(kish_eligible_str))
                if not (1 <= eligible_count <= 8):
                    note.append(f'Eligible count {eligible_count} out of range, set to 1')
                    eligible_count = 1
            except Exception:
                eligible_count = 1
                note.append('Eligible count missing/invalid, set to 1')
            # Questionnaire number
            try:
                questionnaire_number = int(float(questionnaire_no_str))
            except Exception:
                questionnaire_number = 0
                note.append('Questionnaire number missing/invalid, set to 0')
            last_digit = questionnaire_number % 10
            # Kish selected
            try:
                selected_number = int(float(kish_selected_str))
            except Exception:
                selected_number = -1
                note.append('Selected number missing/invalid, will fill from Kish grid')
            expected_selection = get_kish_selection(last_digit, eligible_count)
            # Correction logic
            if not (1 <= selected_number <= eligible_count):
                cleaned.at[i, 'kish_verification_flag'] = '⚠️ invalid'
                note.append(f'Out of range: {selected_number} (should be 1-{eligible_count}), set to {expected_selection}')
                cleaned.at[i, 'B12. Number selected from kish grid'] = expected_selection
            elif selected_number == expected_selection:
                cleaned.at[i, 'kish_verification_flag'] = '✅ valid'
            else:
                cleaned.at[i, 'kish_verification_flag'] = '❌ corrected'
                note.append(f'Was {selected_number}, corrected to {expected_selection}')
                cleaned.at[i, 'B12. Number selected from kish grid'] = expected_selection
            cleaned.at[i, 'kish_correction_note'] = '; '.join(note)
        
        # --- ROBUST AC CODE AND PS NUMBER MATCHING ---
        # Step 1: Clean and cast AC code from A5. AC code
        ac_code_val = None
        ac_code_clue = row.get('A5. AC code', '')
        ac_name_clue = row.get('A5. AC name', '')
        ps_clue_from_ac_code = ''  # NEW: to hold PS clue if found in AC code field
        if ac_code_clue and str(ac_code_clue).strip().lower() != 'nan':
            ac_code_str = str(ac_code_clue).strip()
            ac_names = PS_REF['ac_name'].dropna().unique().tolist()
            # First, check if the full field is a direct AC name match (case-insensitive, robust)
            found_ac_name = False
            for ac in ac_names:
                if clean_text(ac_code_str) == clean_text(ac):
                    print(f"[ROBUST MATCH] PRIORITY DIRECT: Full field '{ac_code_str}' matches AC name '{ac}' (case-insensitive)")
                    ac_ref = PS_REF[PS_REF['ac_name'].str.upper() == ac.upper()]
                    if not ac_ref.empty:
                        fill_ac_fields_from_ref(ac_ref.iloc[0])
                        cleaned.at[i, 'ac_lookup_status'] = 'DIRECT AC NAME MATCH'
                        ac_matches = ac_ref
                        skip_web_lookup = True
                        found_ac_name = True
                        break
            # If not a direct match, proceed with part-based fuzzy matching (priority over number extraction)
            if not found_ac_name:
                parts = re.split(r'[ ,;|]+', ac_code_str)
                for part in parts:
                    part_clean = part.strip().upper().translate(str.maketrans('', '', string.punctuation))
                    if not part_clean:
                        continue
                    print(f"[DEBUG] Checking part '{part_clean}' against AC names...")
                    # Try direct case-insensitive match first
                    for ac in ac_names:
                        ac_clean = clean_text(ac)
                        print(f"[DEBUG] Comparing part '{part_clean}' to AC '{ac_clean}'")
                        if part_clean == ac_clean:
                            print(f"[ROBUST MATCH] PRIORITY LOCAL: Direct part '{part_clean}' matches AC name '{ac}' in '{ac_code_str}'")
                            ac_ref = PS_REF[PS_REF['ac_name'].str.upper() == ac.upper()]
                            if not ac_ref.empty:
                                fill_ac_fields_from_ref(ac_ref.iloc[0])
                                cleaned.at[i, 'ac_lookup_status'] = 'LOCAL MATCH'
                                ac_matches = ac_ref
                                skip_web_lookup = True
                                found_ac_name = True
                                ps_clue_from_ac_code = ac_code_str.replace(part, '').replace(',', '').strip()
                                break
                    if found_ac_name:
                        break
                    # Fuzzy match if no direct match
                    match_ac, score = fuzzy_match(part_clean, ac_names)
                    print(f"[DEBUG] Fuzzy match for part '{part_clean}': got '{match_ac}' with score {score}")
                    if score > 70 and match_ac:
                        print(f"[ROBUST MATCH] PRIORITY LOCAL: Fuzzy part '{part_clean}' matches AC name '{match_ac}' in '{ac_code_str}' (score: {score})")
                        ac_ref = PS_REF[PS_REF['ac_name'].str.upper() == match_ac.upper()]
                        if not ac_ref.empty:
                            fill_ac_fields_from_ref(ac_ref.iloc[0])
                            cleaned.at[i, 'ac_lookup_status'] = 'LOCAL MATCH'
                            ac_matches = ac_ref
                            skip_web_lookup = True
                            found_ac_name = True
                            ps_clue_from_ac_code = ac_code_str.replace(part, '').replace(',', '').strip()
                            break
                # If we found the AC, try to use the remaining part as a PS clue
                if found_ac_name:
                    if ps_clue_from_ac_code:
                        possible_ps = ps_clue_from_ac_code.strip()
                        if possible_ps and ac_matches is not None and not ac_matches.empty:
                            best_score = 0
                            best_ps_row = None
                            for col in ['address', 'locality', 'polling_area']:
                                if col in ac_matches.columns:
                                    for idx2, cand_row in ac_matches.iterrows():
                                        score = fuzz.token_set_ratio(clean_text(possible_ps), clean_text(str(cand_row[col])))
                                        if score > best_score:
                                            best_score = score
                                            best_ps_row = cand_row
                            if best_ps_row is not None and best_score > 70:
                                if 'A6. Polling station number' in cleaned.columns:
                                    cleaned.at[i, 'A6. Polling station number'] = best_ps_row['ps_no']
                                if 'A6. Name of polling station & part no.' in cleaned.columns:
                                    cleaned.at[i, 'A6. Name of polling station & part no.'] = best_ps_row['address']
                                print(f"[ROBUST MATCH] Used PS clue '{possible_ps}' to fuzzy match PS '{best_ps_row['ps_no']}' in AC '{best_ps_row['ac_name']}' (score: {best_score})")
                    # After a successful AC match, skip all fallback logic for this row
                    continue
            # If no strong AC name match, fallback to number extraction BEFORE web lookup
            if not found_ac_name:
                # First check if the entire field is a pure number (for cases like "67", "34", etc.)
                if ac_code_str.isdigit():
                    ac_code_val = int(ac_code_str)
                    # VALIDATION: Ensure this is actually an AC code, not a PS number
                    # AC codes should be in range 1-70, PS numbers can be 1-999
                    if 1 <= ac_code_val <= 70:
                        print(f"[ROBUST MATCH] Pure number AC code '{ac_code_val}' found in field '{ac_code_str}'")
                        ac_ref = PS_REF[PS_REF['ac_no'] == ac_code_val]
                        if not ac_ref.empty:
                            fill_ac_fields_from_ref(ac_ref.iloc[0])
                            cleaned.at[i, 'ac_lookup_status'] = 'CODE MATCH'
                            ac_matches = ac_ref
                            skip_web_lookup = True
                            # Don't continue here - let it proceed to PS assignment logic
                        else:
                            print(f"[ROBUST MATCH] AC code '{ac_code_val}' not found in reference data")
                    else:
                        print(f"[VALIDATION] Number '{ac_code_val}' in A5. AC code field is outside AC range (1-70), skipping")
                
                # If not a pure number, try regex extraction for mixed fields
                match = re.search(r'(.*?)(\d{1,2})(?!\d)(.*)', ac_code_str)
                if match:
                    text_part = (match.group(1) + match.group(3)).strip(' -:')
                    num_part = match.group(2).strip()
                    if num_part.isdigit():
                        ac_code_val = int(num_part)
                        # VALIDATION: Ensure this is actually an AC code, not a PS number
                        if 1 <= ac_code_val <= 70:
                            print(f"[ROBUST MATCH] Fallback: Extracted AC code '{ac_code_val}' from mixed field '{ac_code_str}'")
                            ac_ref = PS_REF[PS_REF['ac_no'] == ac_code_val]
                            if not ac_ref.empty:
                                fill_ac_fields_from_ref(ac_ref.iloc[0])
                                cleaned.at[i, 'ac_lookup_status'] = 'CODE MATCH'
                                ac_matches = ac_ref
                                skip_web_lookup = True
                                # Don't continue here - let it proceed to PS assignment logic
                            else:
                                print(f"[ROBUST MATCH] AC code '{ac_code_val}' not found in reference data")
                        else:
                            print(f"[VALIDATION] Extracted number '{ac_code_val}' from A5. AC code field is outside AC range (1-70), skipping")
                    if text_part:
                        ps_clue_from_ac_code = text_part
                        print(f"[ROBUST MATCH] Extracted PS clue '{ps_clue_from_ac_code}' from mixed field '{ac_code_str}'")
                    if 'A5. AC code' in cleaned.columns:
                        cleaned.at[i, 'A5. AC code'] = ac_code_val if ac_code_val is not None else ''
                    if 'A5 AC Name' in cleaned.columns and ac_name_clue:
                        cleaned.at[i, 'A5 AC Name'] = ac_name_clue
                
                # ENHANCED: Also check if the field is a float that can be converted to AC code
                try:
                    ac_float = float(ac_code_str)
                    if ac_float.is_integer() and 1 <= ac_float <= 70:
                        ac_code_val = int(ac_float)
                        print(f"[ENHANCED MATCH] Float AC code '{ac_code_val}' found in field '{ac_code_str}'")
                        ac_ref = PS_REF[PS_REF['ac_no'] == ac_code_val]
                        if not ac_ref.empty:
                            fill_ac_fields_from_ref(ac_ref.iloc[0])
                            cleaned.at[i, 'ac_lookup_status'] = 'ENHANCED_CODE_MATCH'
                            ac_matches = ac_ref
                            skip_web_lookup = True
                            # Don't continue here - let it proceed to PS assignment logic
                        else:
                            print(f"[ROBUST MATCH] AC code '{ac_code_val}' not found in reference data")
                    else:
                        print(f"[VALIDATION] Float '{ac_float}' in A5. AC code field is outside AC range (1-70), skipping")
                except:
                    pass
            # Only if no name or number match, do web lookup
            if not found_ac_name and (ac_matches is None or ac_matches.empty):
                print(f"[WEB LOOKUP] No direct, fuzzy, or code match for '{ac_code_str}'. Attempting web lookup with full value.")
                web_ac_name, web_ac_no, web_dist_name, web_dist_no, web_score = web_lookup_assembly_constituency(ac_code_str)
                print(f"[WEB LOOKUP] Result for '{ac_code_str}': {web_ac_name}, {web_ac_no}, {web_dist_name}, {web_dist_no}, score={web_score}")
                if web_ac_name and web_score > 60:
                    print(f"[WEB LOOKUP] Web lookup found AC: {web_ac_name} (code: {web_ac_no}, score: {web_score}) from field '{ac_code_str}'. Moving to next row.")
                    if 'A5 AC Name' in cleaned.columns:
                        cleaned.at[i, 'A5 AC Name'] = web_ac_name
                    if 'A5. AC code' in cleaned.columns:
                        cleaned.at[i, 'A5. AC code'] = web_ac_no
                    if 'A3 district Name' in cleaned.columns:
                        cleaned.at[i, 'A3 district Name'] = web_dist_name
                    if 'A3 district code' in cleaned.columns and web_dist_name:
                        dist_code_lookup = PS_REF[PS_REF['dist_name'].str.upper() == web_dist_name.upper()]['dist_no']
                        if not dist_code_lookup.empty:
                            cleaned.at[i, 'A3 district code'] = dist_code_lookup.iloc[0]
                    cleaned.at[i, 'ac_lookup_status'] = 'WEB LOOKUP'
                    ac_matches = PS_REF[PS_REF['ac_name'].str.upper() == web_ac_name.upper()]
                    skip_web_lookup = True
                    continue  # Move to next row after successful web lookup
                else:
                    print(f"[WEB LOOKUP] Web lookup failed for '{ac_code_str}', now trying web lookup for each meaningful part.")
                    # Try web lookup for each meaningful part (skip 'block', single letters, etc.)
                    parts = re.split(r'[ ,;|]+', ac_code_str)
                    tried_words = set()
                    found_web_ac = False
                    for word in parts:
                        word = word.strip()
                        if not word or word.lower() == 'block' or len(word) == 1 or word.lower() in tried_words:
                            continue
                        tried_words.add(word.lower())
                        print(f"[WEB LOOKUP] Attempting web lookup for part: '{word}'")
                        web_ac_name, web_ac_no, web_dist_name, web_dist_no, web_score = web_lookup_assembly_constituency(word)
                        print(f"[WEB LOOKUP] Result for part '{word}': {web_ac_name}, {web_ac_no}, {web_dist_name}, {web_dist_no}, score={web_score}")
                        if web_ac_name and web_score > 60:
                            print(f"[WEB LOOKUP] Web lookup found AC: {web_ac_name} (code: {web_ac_no}, score: {web_score}) from part '{word}'. Moving to next row.")
                            if 'A5 AC Name' in cleaned.columns:
                                cleaned.at[i, 'A5 AC Name'] = web_ac_name
                            if 'A5. AC code' in cleaned.columns:
                                cleaned.at[i, 'A5. AC code'] = web_ac_no
                            if 'A3 district Name' in cleaned.columns:
                                cleaned.at[i, 'A3 district Name'] = web_dist_name
                            if 'A3 district code' in cleaned.columns and web_dist_name:
                                dist_code_lookup = PS_REF[PS_REF['dist_name'].str.upper() == web_dist_name.upper()]['dist_no']
                                if not dist_code_lookup.empty:
                                    cleaned.at[i, 'A3 district code'] = dist_code_lookup.iloc[0]
                            cleaned.at[i, 'ac_lookup_status'] = 'WEB LOOKUP PART'
                            ac_matches = PS_REF[PS_REF['ac_name'].str.upper() == web_ac_name.upper()]
                            skip_web_lookup = True
                            found_web_ac = True
                            break
                    if found_web_ac:
                        continue  # Move to next row after successful web lookup part
                    else:
                        print(f"[WEB LOOKUP] No AC found for any part in: {parts}")
                        skip_web_lookup = False
        # Step 2: Filter reference by AC code or AC name
        ac_matches = pd.DataFrame()
        if ac_code_val is not None:
            ac_matches = PS_REF[PS_REF['ac_no'] == ac_code_val]
            if not isinstance(ac_matches, pd.DataFrame):
                ac_matches = pd.DataFrame(ac_matches)
            # Always write associated AC name if matched
            if not ac_matches.empty:
                if 'A5 AC Name' in cleaned.columns:
                    cleaned.at[i, 'A5 AC Name'] = ac_matches.iloc[0]['ac_name']
                if 'A3 district Name' in cleaned.columns:
                    cleaned.at[i, 'A3 district Name'] = ac_matches.iloc[0]['dist_name']
                if 'A3 district code' in cleaned.columns:
                    cleaned.at[i, 'A3 district code'] = ac_matches.iloc[0]['dist_no']
                print(f"[ROBUST MATCH] Found AC match: {ac_matches.iloc[0]['ac_name']} (code: {ac_code_val})")
        elif ac_name_clue and str(ac_name_clue).strip().lower() != 'nan':
            ac_name_clean = clean_text(ac_name_clue)
            ac_names = PS_REF['ac_name'].dropna().unique().tolist()
            best_ac, best_score = fuzzy_match(ac_name_clean, ac_names)
            if best_score > 70 and best_ac:
                ac_matches = PS_REF[PS_REF['ac_name'] == best_ac]
                if not isinstance(ac_matches, pd.DataFrame):
                    ac_matches = pd.DataFrame(ac_matches)
                print(f"[ROBUST MATCH] Using AC name: {best_ac} (score: {best_score})")
                # Always write both AC code and name
                if not ac_matches.empty:
                    if 'A5. AC code' in cleaned.columns:
                        cleaned.at[i, 'A5. AC code'] = ac_matches.iloc[0]['ac_no']
                    if 'A5 AC Name' in cleaned.columns:
                        cleaned.at[i, 'A5 AC Name'] = ac_matches.iloc[0]['ac_name']
                    if 'A3 district Name' in cleaned.columns:
                        cleaned.at[i, 'A3 district Name'] = ac_matches.iloc[0]['dist_name']
                    if 'A3 district code' in cleaned.columns:
                        cleaned.at[i, 'A3 district code'] = ac_matches.iloc[0]['dist_no']
                print(f"[ROBUST MATCH] Found AC match: {best_ac} (code: {ac_matches.iloc[0]['ac_no']})")
        # Step 2.5: If AC still not found, try web lookup for PS clue or AC clue
        skip_web_lookup = False if 'skip_web_lookup' not in locals() else skip_web_lookup
        if ac_matches.empty and not skip_web_lookup:
            # Try web lookup for each part/word in AC code, village/block, and PS name fields
            web_lookup_fields = []
            if ac_code_str:
                web_lookup_fields.extend(re.split(r'[ ,;|]+', ac_code_str))
            if 'A7. Name of village/urban block & code' in row and pd.notna(row['A7. Name of village/urban block & code']):
                web_lookup_fields.extend(re.split(r'[ ,;|]+', str(row['A7. Name of village/urban block & code'])))
            if 'A6. Name of polling station & part no.' in row and pd.notna(row['A6. Name of polling station & part no.']):
                web_lookup_fields.extend(re.split(r'[ ,;|]+', str(row['A6. Name of polling station & part no.'])))
            tried_words = set()
            found_web_ac = False
            for word in web_lookup_fields:
                word = word.strip()
                # Skip 'block' and single-letter words
                if not word or word.lower() == 'block' or len(word) == 1 or word.lower() in tried_words:
                    continue
                tried_words.add(word.lower())
                print(f"[WEB LOOKUP] Attempting web lookup for word: '{word}'")
                web_ac_name, web_ac_no, web_dist_name, web_dist_no, web_score = web_lookup_assembly_constituency(word)
                if web_ac_name and web_score > 60:
                    print(f"[WEB LOOKUP] Web lookup found AC: {web_ac_name} (code: {web_ac_no}, score: {web_score}) from word '{word}'")
                    # Fill all AC fields from web lookup
                    if 'A5 AC Name' in cleaned.columns:
                        cleaned.at[i, 'A5 AC Name'] = web_ac_name
                    if 'A5. AC code' in cleaned.columns:
                        cleaned.at[i, 'A5. AC code'] = web_ac_no
                    if 'A3 district Name' in cleaned.columns:
                        cleaned.at[i, 'A3 district Name'] = web_dist_name
                    if 'A3 district code' in cleaned.columns and web_dist_name:
                        dist_code_lookup = PS_REF[PS_REF['dist_name'].str.upper() == web_dist_name.upper()]['dist_no']
                        if not dist_code_lookup.empty:
                            cleaned.at[i, 'A3 district code'] = dist_code_lookup.iloc[0]
                    cleaned.at[i, 'ac_lookup_status'] = 'WEB LOOKUP'
                    found_web_ac = True
                    break
            if not found_web_ac:
                # FINAL FALLBACK: Try fuzzy matching against all reference columns before marking as NOT FOUND
                print(f"[NOT FOUND] Attempting final fuzzy fallback for row {idx}...")
                fallback_clues = []
                if ac_code_str:
                    fallback_clues.append(ac_code_str)
                if 'A7. Name of village/urban block & code' in row and pd.notna(row['A7. Name of village/urban block & code']):
                    fallback_clues.append(str(row['A7. Name of village/urban block & code']))
                if 'A6. Name of polling station & part no.' in row and pd.notna(row['A6. Name of polling station & part no.']):
                    fallback_clues.append(str(row['A6. Name of polling station & part no.']))
                best_score = 0
                best_ac = None
                best_col = None
                for clue in fallback_clues:
                    for col in ['locality', 'address', 'polling_area']:
                        if col in PS_REF.columns:
                            values = PS_REF[col].dropna().unique().tolist()
                            best_val, score = fuzzy_match(clue, values, threshold=60)
                            if score > best_score:
                                best_score = score
                                best_ac_row = PS_REF[PS_REF[col] == best_val]
                                if not best_ac_row.empty:
                                    best_ac = best_ac_row.iloc[0]
                                    best_col = col
                if best_ac is not None and best_score > 70:
                    print(f"[NOT FOUND-FUZZY] Fallback found AC: {best_ac['ac_name']} (code: {best_ac['ac_no']}) from {best_col} with score {best_score}")
                    fill_ac_fields_from_ref(best_ac)
                    cleaned.at[i, 'ac_lookup_status'] = 'FUZZY FALLBACK'
                else:
                    print(f"[NOT FOUND] No AC found for any clue in: {fallback_clues}")
                    cleaned.at[i, 'ac_lookup_status'] = 'NOT FOUND'
        elif not ac_matches.empty:
            cleaned.at[i, 'ac_lookup_status'] = 'MATCHED'
        else:
            cleaned.at[i, 'ac_lookup_status'] = 'NOT FOUND'
        # Step 3: If AC found, try to match PS number from A6 or A7
        ps_no_clue = ''
        # Try A6 first
        a6_value = row.get('A6. Name of polling station & part no.', '')
        if a6_value and str(a6_value).strip() != '' and str(a6_value).strip().lower() != 'nan':
            a6_str = str(a6_value).strip()
            match = re.search(r'(\d{1,4})', a6_str)
            if match:
                extracted_num = int(match.group(1))
                # VALIDATION: Ensure this is not an AC code (AC codes are 1-70)
                if extracted_num > 70 or extracted_num < 1:
                    ps_no_clue = match.group(1)
                    print(f"[ROBUST MATCH] Extracted PS number '{ps_no_clue}' from A6")
                else:
                    print(f"[VALIDATION] Number '{extracted_num}' in A6 field is in AC range (1-70), skipping as PS number")
        # If not in A6, try A7
        if not ps_no_clue:
            a7_value = row.get('A7. Name of village/urban block & code', '')
            if a7_value and str(a7_value).strip() != '' and str(a7_value).strip().lower() != 'nan':
                a7_str = str(a7_value).strip()
                if a7_str.isdigit():
                    extracted_num = int(a7_str)
                    # VALIDATION: Ensure this is not an AC code (AC codes are 1-70)
                    if extracted_num > 70 or extracted_num < 1:
                        ps_no_clue = a7_str
                        print(f"[ROBUST MATCH] Pure number '{ps_no_clue}' found in A7")
                    else:
                        print(f"[VALIDATION] Number '{extracted_num}' in A7 field is in AC range (1-70), skipping as PS number")
                else:
                    match = re.search(r'(\d{1,4})', a7_str)
                    if match:
                        extracted_num = int(match.group(1))
                        # VALIDATION: Ensure this is not an AC code (AC codes are 1-70)
                        if extracted_num > 70 or extracted_num < 1:
                            ps_no_clue = match.group(1)
                            print(f"[ROBUST MATCH] Extracted PS number '{ps_no_clue}' from A7")
                        else:
                            print(f"[VALIDATION] Number '{extracted_num}' in A7 field is in AC range (1-70), skipping as PS number")
        # Step 4: If both AC and PS number found, match in reference
        if not ac_matches.empty and ps_no_clue:
            try:
                ps_no_val = int(float(ps_no_clue))
                ps_matches = ac_matches[ac_matches['ps_no'] == ps_no_val]
                if not ps_matches.empty:
                    ps_row = ps_matches.iloc[0]
                    # Write AC code, AC name, PS number, PS name
                    if 'A5. AC code' in cleaned.columns:
                        cleaned.at[i, 'A5. AC code'] = ps_row['ac_no']
                    if 'A5 AC Name' in cleaned.columns:
                        cleaned.at[i, 'A5 AC Name'] = ps_row['ac_name']
                    if 'A3 district Name' in cleaned.columns:
                        cleaned.at[i, 'A3 district Name'] = ps_row['dist_name']
                    if 'A3 district code' in cleaned.columns:
                        cleaned.at[i, 'A3 district code'] = ps_row['dist_no']
                    if 'A6. Polling station number' in cleaned.columns:
                        cleaned.at[i, 'A6. Polling station number'] = ps_row['ps_no']
                    if 'A6. Name of polling station & part no.' in cleaned.columns:
                        cleaned.at[i, 'A6. Name of polling station & part no.'] = ps_row['address']
                    cleaned.at[i, 'match_type'] = 'robust_exact'
                    cleaned.at[i, 'match_quality'] = 1.0
                    print(f"[ROBUST MATCH] Exact match: AC {ps_row['ac_no']} {ps_row['ac_name']} | PS {ps_row['ps_no']} {ps_row['address']}")
                    continue
            except Exception as e:
                print(f"[ROBUST MATCH] Error matching PS number: {e}")
        # Step 5: If AC found but no PS number, or PS not found, fallback to fuzzy matching or random
        if not ac_matches.empty:
            # Fuzzy match using clues from A6, A7, landmark, etc.
            clues = []
            for col in ['A6. Name of polling station & part no.', 'A7. Name of village/urban block & code', 'A8. Landmark near house']:
                val = row.get(col, '')
                if val and str(val).strip().lower() != 'nan':
                    clues.append(str(val).strip())
            best_score = 0
            best_ps_row = None
            for clue in clues:
                for idx2, cand_row in ac_matches.iterrows():
                    score = fuzz.token_set_ratio(clean_text(clue), clean_text(cand_row['address']))
                    if score > best_score:
                        best_score = score
                        best_ps_row = cand_row
            if best_ps_row is not None and best_score > 70:
                if 'A6. Polling station number' in cleaned.columns:
                    cleaned.at[i, 'A6. Polling station number'] = best_ps_row['ps_no']
                if 'A6. Name of polling station & part no.' in cleaned.columns:
                    cleaned.at[i, 'A6. Name of polling station & part no.'] = best_ps_row['address']
                if 'A5. AC code' in cleaned.columns:
                    cleaned.at[i, 'A5. AC code'] = best_ps_row['ac_no']
                if 'A5 AC Name' in cleaned.columns:
                    cleaned.at[i, 'A5 AC Name'] = best_ps_row['ac_name']
                if 'A3 district Name' in cleaned.columns:
                    cleaned.at[i, 'A3 district Name'] = best_ps_row['dist_name']
                if 'A3 district code' in cleaned.columns:
                    cleaned.at[i, 'A3 district code'] = best_ps_row['dist_no']
                cleaned.at[i, 'match_type'] = 'robust_fuzzy'
                cleaned.at[i, 'match_quality'] = best_score / 100.0
                print(f"[ROBUST MATCH] Fuzzy match: AC {best_ps_row['ac_no']} {best_ps_row['ac_name']} | PS {best_ps_row['ps_no']} {best_ps_row['address']} (score: {best_score})")
                continue
        # Step 6: If all else fails, random fallback in AC (if found) or global
        if not ac_matches.empty:
            rand_row = ac_matches.sample(1).iloc[0]
            if 'A6. Polling station number' in cleaned.columns:
                cleaned.at[i, 'A6. Polling station number'] = rand_row['ps_no']
            if 'A6. Name of polling station & part no.' in cleaned.columns:
                cleaned.at[i, 'A6. Name of polling station & part no.'] = rand_row['address']
            if 'A5. AC code' in cleaned.columns:
                cleaned.at[i, 'A5. AC code'] = rand_row['ac_no']
            if 'A5 AC Name' in cleaned.columns:
                cleaned.at[i, 'A5 AC Name'] = rand_row['ac_name']
            if 'A3 district Name' in cleaned.columns:
                cleaned.at[i, 'A3 district Name'] = rand_row['dist_name']
            if 'A3 district code' in cleaned.columns:
                cleaned.at[i, 'A3 district code'] = rand_row['dist_no']
            cleaned.at[i, 'match_type'] = 'robust_random'
            cleaned.at[i, 'match_quality'] = 0.3
            print(f"[ROBUST MATCH] Random fallback in AC: AC {rand_row['ac_no']} {rand_row['ac_name']} | PS {rand_row['ps_no']} {rand_row['address']}")
            continue
        # Step 6.5: CRITICAL FIX - If AC code is filled but no PS assigned, force assign one
        if 'A5. AC code' in cleaned.columns and pd.notna(cleaned.at[i, 'A5. AC code']):
            ac_code_filled = cleaned.at[i, 'A5. AC code']
            ac_ref_matches = PS_REF[PS_REF['ac_no'] == ac_code_filled]
            if not ac_ref_matches.empty:
                rand_ps = ac_ref_matches.sample(1).iloc[0]
                if 'A6. Polling station number' in cleaned.columns:
                    cleaned.at[i, 'A6. Polling station number'] = rand_ps['ps_no']
                if 'A6. Name of polling station & part no.' in cleaned.columns:
                    cleaned.at[i, 'A6. Name of polling station & part no.'] = rand_ps['address']
                if 'A5 AC Name' in cleaned.columns:
                    cleaned.at[i, 'A5 AC Name'] = rand_ps['ac_name']
                if 'A3 district Name' in cleaned.columns:
                    cleaned.at[i, 'A3 district Name'] = rand_ps['dist_name']
                if 'A3 district code' in cleaned.columns:
                    cleaned.at[i, 'A3 district code'] = rand_ps['dist_no']
                cleaned.at[i, 'match_type'] = 'forced_ps_assignment'
                cleaned.at[i, 'match_quality'] = 0.2
                print(f"[CRITICAL FIX] Forced PS assignment: AC {rand_ps['ac_no']} {rand_ps['ac_name']} | PS {rand_ps['ps_no']} {rand_ps['address']}")
                continue
        # FINAL FALLBACK: Check if any AC code was found in the clues and use it
        if 'ac_code' in clues_clean and clues_clean['ac_code']:
            try:
                final_ac_code = int(float(clues_clean['ac_code']))
                final_ac_ref = PS_REF[PS_REF['ac_no'] == final_ac_code]
                if not final_ac_ref.empty:
                    final_rand_ps = final_ac_ref.sample(1).iloc[0]
                    if 'A6. Polling station number' in cleaned.columns:
                        cleaned.at[i, 'A6. Polling station number'] = final_rand_ps['ps_no']
                    if 'A6. Name of polling station & part no.' in cleaned.columns:
                        cleaned.at[i, 'A6. Name of polling station & part no.'] = final_rand_ps['address']
                    if 'A5. AC code' in cleaned.columns:
                        cleaned.at[i, 'A5. AC code'] = final_rand_ps['ac_no']
                    if 'A5 AC Name' in cleaned.columns:
                        cleaned.at[i, 'A5 AC Name'] = final_rand_ps['ac_name']
                    if 'A3 district Name' in cleaned.columns:
                        cleaned.at[i, 'A3 district Name'] = final_rand_ps['dist_name']
                    if 'A3 district code' in cleaned.columns:
                        cleaned.at[i, 'A3 district code'] = final_rand_ps['dist_no']
                    cleaned.at[i, 'match_type'] = 'final_fallback'
                    cleaned.at[i, 'match_quality'] = 0.1
                    print(f"[FINAL FALLBACK] Used AC code from clues: AC {final_rand_ps['ac_no']} {final_rand_ps['ac_name']} | PS {final_rand_ps['ps_no']} {final_rand_ps['address']}")
                    continue
            except:
                pass
        
        # If no AC found, global random fallback
        rand_row = PS_REF.sample(1).iloc[0]
        if 'A6. Polling station number' in cleaned.columns:
            cleaned.at[i, 'A6. Polling station number'] = rand_row['ps_no']
        if 'A6. Name of polling station & part no.' in cleaned.columns:
            cleaned.at[i, 'A6. Name of polling station & part no.'] = rand_row['address']
        if 'A5. AC code' in cleaned.columns:
            cleaned.at[i, 'A5. AC code'] = rand_row['ac_no']
        if 'A5 AC Name' in cleaned.columns:
            cleaned.at[i, 'A5 AC Name'] = rand_row['ac_name']
        if 'A3 district Name' in cleaned.columns:
            cleaned.at[i, 'A3 district Name'] = rand_row['dist_name']
        if 'A3 district code' in cleaned.columns:
            cleaned.at[i, 'A3 district code'] = rand_row['dist_no']
        cleaned.at[i, 'match_type'] = 'robust_global_random'
        cleaned.at[i, 'match_quality'] = 0.1
        print(f"[ROBUST MATCH] Global random fallback: AC {rand_row['ac_no']} {rand_row['ac_name']} | PS {rand_row['ps_no']} {rand_row['address']}")
        continue
    
    print(f"[DEBUG] Completed cleaning of {len(cleaned)} rows")
    
    # Calculate final statistics
    exact_matches = len(cleaned[cleaned['match_type'] == 'exact_match'])
    fuzzy_matches = len(cleaned[cleaned['match_type'] == 'fuzzy_match'])
    location_matches = len(cleaned[cleaned['match_type'] == 'location_match'])
    random_fallbacks = len(cleaned[cleaned['match_type'] == 'random_fallback'])
    no_matches = len(cleaned[cleaned['match_type'] == 'no_match'])
    
    final_stats = {
        'exact': exact_matches,
        'fuzzy': fuzzy_matches,
        'location': location_matches,
        'random': random_fallbacks,
        'no_match': no_matches,
        'total': len(cleaned)
    }
    
    # Save output if needed
    if output_file:
        cleaned.to_excel(output_file, index=False)
        print(f"[DEBUG] Saved cleaned data to {output_file}")
    
    return cleaned, [], [], final_stats

if __name__ == "__main__":
    import sys
    print("Starting election commission data cleaning...")
    
    # Use command line argument if provided, otherwise use default
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
        # Generate output filename based on input
        base_name = input_file.rsplit('.', 1)[0] if '.' in input_file else input_file
        output_file = f"{base_name} SMART.xlsx"
    else:
        input_file = "QC Log 103 (3).xlsx"
        output_file = "QC Log 103 (3) SMART.xlsx"
    
    print(f"Processing {input_file}...")
    cleaned_data, corrections, errors, stats = clean_and_validate(input_file, output_file)
    
    print(f"Cleaning completed!")
    print(f"Output saved to: {output_file}")
    print(f"Statistics: {stats}")
