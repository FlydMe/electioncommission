from rapidfuzz import process, fuzz
import pandas as pd

def fuzzy_match(value, choices, threshold=70):
    """Fuzzy match value to choices using RapidFuzz, case-insensitive."""
    if not value or not choices:
        return None, 0
    value = str(value).lower()
    choices_lower = [str(c).lower() for c in choices]
    match, score, _ = process.extractOne(value, choices_lower, scorer=fuzz.token_sort_ratio)
    if score >= threshold:
        # Return the original (not lowercased) match if possible
        orig_match = next((c for c in choices if str(c).lower() == match), match)
        return orig_match, score
    return None, score

def log_error(log, row_idx, field, original, new, reason):
    """Append an error/correction to the log."""
    log.append({
        'row': row_idx,
        'field': field,
        'original': original,
        'new': new,
        'reason': reason
    })

def lookup_reference(field, value, reference_df):
    """Lookup value in reference data for a given field."""
    if field not in reference_df.columns:
        return None
    matches = reference_df[reference_df[field].astype(str).str.lower() == str(value).lower()]
    if not matches.empty:
        return matches.iloc[0].to_dict()
    return None

def extract_key_phrase(text):
    """Helper: Extract key phrase from landmark/school description."""
    import re
    if not isinstance(text, str):
        return text
    m = re.search(r'(near|at|in)\s+([\w\s]+)', text, re.IGNORECASE)
    if m:
        return m.group(2).strip()
    return text 