# Election Commission Data Cleaner

A professional Python tool to clean, validate, and QA voter survey/booth data using official Election Commission reference data (Delhi CEO website).

## Features
- Automated reference data scraping (AC codes, polling stations, districts)
- Fuzzy matching and correction of AC names/codes, polling stations, and localities
- Kish grid logic for respondent selection validation
- Enumerator-wise error logging and reporting
- Outputs cleaned Excel file and error log
- Optional Streamlit GUI for easy use

## Usage
1. Install requirements:
   ```bash
   pip install -r requirements.txt
   playwright install
   ```
2. Run the tool:
   ```bash
   python main.py --input your_data.xlsx --output cleaned_data.xlsx
   ```
3. (Optional) Use the Streamlit GUI:
   ```bash
   export PATH=$PATH:/Users/pranaygupta/Library/Python/3.9/bin && streamlit run main.py
   ```

## Project Structure
- `main.py`: Entry point (CLI/GUI)
- `scraper.py`: Reference data scraping
- `kish_grid.py`: Kish grid logic
- `cleaner.py`: Data cleaning/QA logic
- `utils.py`: Helper functions 