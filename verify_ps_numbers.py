import pandas as pd

def verify_ps_numbers(file_path):
    """Verify that polling station numbers are properly assigned"""
    df = pd.read_excel(file_path)
    
    print(f"Checking polling station numbers in {file_path}")
    print("=" * 60)
    
    # Check if A6. Polling station number column exists
    ps_number_col = 'A6. Polling station number'
    ps_name_col = 'A6. Name of polling station & part no.'
    
    if ps_number_col not in df.columns:
        print(f"ERROR: Column '{ps_number_col}' not found!")
        print(f"Available columns: {[col for col in df.columns if 'polling' in col.lower() or 'A6' in col]}")
        return
    
    # Count rows with polling station numbers
    total_rows = len(df)
    rows_with_ps_numbers = df[ps_number_col].notna().sum()
    rows_with_ps_names = df[ps_name_col].notna().sum() if ps_name_col in df.columns else 0
    
    print(f"Total rows: {total_rows}")
    print(f"Rows with polling station numbers: {rows_with_ps_numbers}")
    print(f"Rows with polling station names: {rows_with_ps_names}")
    print(f"Percentage with PS numbers: {(rows_with_ps_numbers/total_rows)*100:.1f}%")
    
    # Show first 10 rows with their PS numbers
    print("\nFirst 10 rows with polling station data:")
    print("-" * 60)
    
    for idx, row in df.head(10).iterrows():
        ps_number = row.get(ps_number_col, 'N/A')
        ps_name = row.get(ps_name_col, 'N/A') if ps_name_col in df.columns else 'N/A'
        ac_name = row.get('A5. AC name', 'N/A')
        
        print(f"Row {idx}: AC={ac_name}, PS#={ps_number}, PS Name={ps_name}")
    
    # Check for any missing PS numbers where we have PS names
    if ps_name_col in df.columns:
        missing_ps_numbers = df[(df[ps_name_col].notna()) & (df[ps_number_col].isna())]
        if len(missing_ps_numbers) > 0:
            print(f"\nWARNING: {len(missing_ps_numbers)} rows have PS names but missing PS numbers!")
            for idx, row in missing_ps_numbers.head(5).iterrows():
                print(f"  Row {idx}: PS Name='{row[ps_name_col]}' but no PS number")

if __name__ == "__main__":
    verify_ps_numbers("output_fixed_cleaned.xlsx") 