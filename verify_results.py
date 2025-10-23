import pandas as pd

def verify_results():
    """Verify that the cleaning process worked correctly"""
    
    # Load the cleaned data
    cleaned_df = pd.read_excel("output_fixed_cleaned_final.xlsx")
    
    print("=== VERIFICATION RESULTS ===")
    print(f"Total rows: {len(cleaned_df)}")
    
    # Check key fields
    key_fields = [
        'A3 district code',
        'A3 district Name', 
        'A5. AC code',
        'A5 AC Name',
        'A6. Name of polling station & part no.',
        'A6. Polling station number',
        'A7. Name of village/urban block & code',
        'A8. Landmark near house'
    ]
    
    print("\n=== KEY FIELDS FILLING STATUS ===")
    for field in key_fields:
        if field in cleaned_df.columns:
            filled_count = cleaned_df[field].notna().sum()
            total_count = len(cleaned_df)
            print(f"{field}: {filled_count}/{total_count} filled ({filled_count/total_count*100:.1f}%)")
        else:
            print(f"{field}: Column not found")
    
    # Check kish grid verification
    print("\n=== KISH GRID VERIFICATION ===")
    if 'kish_verification_flag' in cleaned_df.columns:
        kish_stats = cleaned_df['kish_verification_flag'].value_counts()
        print("Kish grid verification flags:")
        for flag, count in kish_stats.items():
            print(f"  {flag}: {count}")
    else:
        print("Kish verification flag column not found")
    
    # Check match quality
    print("\n=== MATCH QUALITY ===")
    if 'match_quality' in cleaned_df.columns:
        match_stats = cleaned_df['match_quality'].value_counts().sort_index()
        print("Match quality distribution:")
        for quality, count in match_stats.items():
            print(f"  {quality}: {count}")
    else:
        print("Match quality column not found")
    
    # Check match types
    print("\n=== MATCH TYPES ===")
    if 'match_type' in cleaned_df.columns:
        type_stats = cleaned_df['match_type'].value_counts()
        print("Match type distribution:")
        for match_type, count in type_stats.items():
            print(f"  {match_type}: {count}")
    else:
        print("Match type column not found")
    
    # Show sample of filled rows
    print("\n=== SAMPLE FILLED ROWS ===")
    filled_rows = cleaned_df[cleaned_df['A3 district code'].notna()].head(3)
    for idx, row in filled_rows.iterrows():
        print(f"\nRow {idx}:")
        print(f"  District: {row.get('A3 district Name', 'N/A')} ({row.get('A3 district code', 'N/A')})")
        print(f"  AC: {row.get('A5. AC name', 'N/A')} ({row.get('A5. AC code', 'N/A')})")
        print(f"  PS: {row.get('A6. Name of polling station & part no.', 'N/A')}")
        print(f"  Village: {row.get('A7. Name of village/urban block & code', 'N/A')}")
        print(f"  Match quality: {row.get('match_quality', 'N/A')}")
        print(f"  Match type: {row.get('match_type', 'N/A')}")

if __name__ == "__main__":
    verify_results() 